"""v2 receipt integrity, download ACL, and quarantined-restore contracts."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from opspilot_x.api import create_app
from opspilot_x.database_backup import restore_database

from conftest import login
from copilot_fixtures import copilot_client, change_spec
from test_copilot_review import add_reviewer
from test_copilot_worker import (
    EXECUTIONS,
    Clock,
    advance_worker,
    approve_change,
    execution,
    receipts_in_db,
    start_change,
    target_state,
)


def apply_receipt(client, path, clock, *, spec=None):
    request_id, approval = approve_change(client, spec=spec)
    started = start_change(client, request_id, approval)
    assert started.status_code == 202, started.text
    execution_id = started.json()["executionId"]
    active = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
    receipt = next(item for item in active["receipts"] if item["kind"] == "APPLY")
    return execution_id, receipt["id"]


def retry_report(client, path, clock, execution_id, receipt_id):
    from opspilot_x.copilot.worker import worker_tick

    url = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}/pdf"
    for _ in range(6):
        reply = client.get(url)
        if reply.status_code == 200:
            return reply
        assert reply.status_code == 409, reply.text
        worker_tick(path, worker_id="report-worker", clock=clock)
    pytest.fail("The verified PDF was not published")


def test_receipt_keys_digests_and_conditional_get(tmp_path):
    path = tmp_path / "audit-receipt.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        # An effect can be committed in the same recorded tick as the request.
        # The immutable approval pins must remain readable after its own effect.
        stamp = clock().isoformat()
        spec = change_spec(effectiveAt=stamp, knownAsOf=stamp)
        execution_id, receipt_id = apply_receipt(client, path, clock, spec=spec)
        url = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        response = client.get(url)
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["executionId"] == execution_id
        assert payload["receiptId"] == receipt_id
        assert payload["kind"] == "APPLY"
        assert payload["status"] == "SUCCEEDED"
        assert "before" not in payload and "after" not in payload

        pdf = retry_report(client, path, clock, execution_id, receipt_id)
        assert pdf.content.startswith(b"%PDF-")
        assert pdf.headers["etag"] == f'"{hashlib.sha256(pdf.content).hexdigest()}"'
        assert pdf.headers["cache-control"] == "no-store"
        repeat_pdf = client.get(url + "/pdf")
        assert repeat_pdf.content == pdf.content
        assert (
            client.get(url + "/pdf", headers={"If-None-Match": pdf.headers["etag"]}).status_code
            == 304
        )

        login(client, "other-tenant")
        assert client.get(url).status_code == 404
        assert (
            client.get(url + "/pdf", headers={"If-None-Match": pdf.headers["etag"]}).status_code
            == 404
        )
        login(client, "approver-1")
        pinned = payload["evidenceRefs"][0]["evidenceId"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DELETE FROM evidence_acl WHERE evidence_id=? AND role='approver'", (pinned,))
        revoked_pdf = client.get(url + "/pdf", headers={"If-None-Match": pdf.headers["etag"]})
        assert revoked_pdf.status_code == 404, revoked_pdf.text
        assert "etag" not in revoked_pdf.headers
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("INSERT INTO evidence_acl VALUES(?,'approver')", (pinned,))
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE receipt_reports_v2 SET pdf_bytes=? WHERE receipt_id=?",
                (pdf.content[:20], receipt_id),
            )
        broken_pdf = client.get(url + "/pdf", headers={"If-None-Match": pdf.headers["etag"]})
        assert broken_pdf.status_code == 409, broken_pdf.text
        from opspilot_x.copilot.types import canonical, digest

        with closing(sqlite3.connect(path)) as db, db:
            stored_json = db.execute(
                "SELECT payload_json FROM operation_receipts_v2 WHERE id=?", (receipt_id,)
            ).fetchone()[0]
            wrong_kind = {**json.loads(stored_json), "kind": "ROLLBACK"}
            db.execute(
                "UPDATE operation_receipts_v2 SET payload_json=?,payload_digest=? WHERE id=?",
                (canonical(wrong_kind), digest(wrong_kind), receipt_id),
            )
        assert client.get(url).status_code == 409
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE operation_receipts_v2 SET payload_json='{}' WHERE id=?",
                (receipt_id,),
            )
        broken_json = client.get(url)
        assert broken_json.status_code == 409, broken_json.text


def test_renderer_failure_never_replays_effect(tmp_path, monkeypatch):
    from opspilot_x.copilot import receipts
    from opspilot_x.copilot.worker import worker_tick

    path = tmp_path / "render-retry.sqlite3"
    clock = Clock()
    render = receipts.render_copilot_receipt

    def fail_pdf(_):
        raise RuntimeError("synthetic PDF renderer failure")

    monkeypatch.setattr(receipts, "render_copilot_receipt", fail_pdf)
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id, receipt_id = apply_receipt(client, path, clock)
        url = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        applied = target_state(path)
        original = receipts_in_db(path)
        assert len(original) == 1

        worker_tick(path, worker_id="report-worker", clock=clock)
        assert client.get(url).status_code == 200
        assert client.get(url + "/pdf").status_code == 409
        assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"
        assert target_state(path) == applied
        assert receipts_in_db(path) == original

        monkeypatch.setattr(receipts, "render_copilot_receipt", render)
        clock.value += timedelta(seconds=32)
        pdf = retry_report(client, path, clock, execution_id, receipt_id)
        assert pdf.content.startswith(b"%PDF-")
        assert target_state(path) == applied
        assert receipts_in_db(path) == original


def test_restore_fences_unconfirmed_copilot_work_without_changing_known_effect(tmp_path):
    from opspilot_x.copilot.worker import worker_tick

    source = tmp_path / "copilot-restore-source.sqlite3"
    destination = tmp_path / "copilot-restored.sqlite3"
    clock = Clock()

    def fail_after_apply(direction):
        assert direction == "APPLY"
        raise RuntimeError("synthetic process loss")

    with copilot_client(source, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]
        with pytest.raises(RuntimeError, match="process loss"):
            worker_tick(
                source, worker_id="before-restore", clock=clock, after_effect=fail_after_apply
            )
        state = target_state(source)
        assert state[1] == {"minutes": 20}
        original = receipts_in_db(source)
        assert len(original) == 1
        with closing(sqlite3.connect(source)) as db:
            epoch = db.execute("SELECT workspace_id FROM copilot_workspace_v2").fetchone()

        restore_database(source, destination)
        with closing(sqlite3.connect(destination)) as db:
            restored = db.execute(
                "SELECT state,epoch FROM executions_v2 WHERE id=?",
                (execution_id,),
            ).fetchone()
            assert restored[0] in {"APPLY_UNKNOWN", "NEEDS_REVIEW"}
            assert db.execute(
                "SELECT status FROM outbox_v2 WHERE execution_id=?",
                (execution_id,),
            ).fetchone() == ("BLOCKED",)
            assert db.execute("SELECT COUNT(*) FROM sessions").fetchone() == (0,)
            assert db.execute("SELECT workspace_id FROM copilot_workspace_v2").fetchone() != epoch
        assert state == target_state(destination)
        assert original == receipts_in_db(destination)
        clock.value += timedelta(seconds=32)
        worker_tick(destination, worker_id="restored-worker", clock=clock)
        assert state == target_state(destination)
        assert original == receipts_in_db(destination)

    add_reviewer(destination, "restored-reviewer")
    with TestClient(
        create_app(destination, copilot_phase=3, copilot_clock=clock)
    ) as restored_client:
        login(restored_client, "restored-reviewer")
        restored_view = execution(restored_client, execution_id)
        stored_apply = next(item for item in restored_view["receipts"] if item["kind"] == "APPLY")
        response = restored_client.get(f"{EXECUTIONS}/{execution_id}/receipts/{stored_apply['id']}")
        assert response.status_code == 200, response.text


def test_incomplete_v2_schema_is_not_published(tmp_path):
    source = tmp_path / "incomplete-v2.sqlite3"
    destination = tmp_path / "must-not-exist.sqlite3"
    with copilot_client(source, phase=3):
        with closing(sqlite3.connect(source)) as db, db:
            db.execute("DROP TABLE receipt_reports_v2")
        with pytest.raises(ValueError, match="(?i)(copilot|v2).*(schema|tables)"):
            restore_database(source, destination)
        assert not destination.exists()
