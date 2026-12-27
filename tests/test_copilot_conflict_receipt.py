"""The rollback decision has its own evidence, independently of the approved dry run."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import timedelta

from opspilot_x.auth import disable_user
from opspilot_x.copilot.canary import Observation
from opspilot_x.copilot.types import canonical, digest, utc_text
from opspilot_x.copilot.worker import _monitor, record_observation, worker_tick
from opspilot_x.evidence_store import initialize_evidence

from conftest import login
from copilot_fixtures import NOW, copilot_client
from test_copilot_policy_trace import BASE, rule
from test_copilot_receipts import retry_report
from test_copilot_review import CONDITIONS
from test_copilot_worker import (
    EXECUTIONS,
    Clock,
    advance_worker,
    approve_change,
    execution,
    start_change,
    target_state,
)


def at(seconds):
    return NOW + timedelta(seconds=seconds)


def activate(client, path, clock, threshold=0):
    conditions = dict(CONDITIONS, errorThresholdBps=None, conflictThreshold=threshold)
    request_id, approval = approve_change(client, conditions=conditions)
    execution_id = start_change(client, request_id, approval).json()["executionId"]
    advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
    return execution_id


def observe(path, clock, seconds, *new_rules):
    clock.value = at(seconds)
    if new_rules:
        initialize_evidence(path, list(new_rules))
    worker_tick(path, worker_id="eie-observer", clock=clock)


def receipt_url(final, kind="ROLLBACK"):
    receipt = next(item for item in final["receipts"] if item["kind"] == kind)
    return f"{EXECUTIONS}/{final['executionId']}/receipts/{receipt['id']}"


@contextmanager
def rewrite_trigger(path):
    with closing(sqlite3.connect(path)) as db, db:
        stored = db.execute(
            "SELECT payload_json FROM operation_receipts_v2 WHERE kind='ROLLBACK'"
        ).fetchone()[0]
        payload = json.loads(stored)
        yield payload["trigger"]
        db.execute(
            "UPDATE outbox_v2 SET trigger_json=? WHERE kind='ROLLBACK'",
            (canonical(payload["trigger"]),),
        )
        db.execute(
            "UPDATE operation_receipts_v2 SET payload_json=?,payload_digest=? WHERE kind='ROLLBACK'",
            (canonical(payload), digest(payload)),
        )


def test_first_closed_window_freezes_only_the_threshold_crossing_observation(tmp_path):
    path = tmp_path / "crossing.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock, threshold=1)
        # The system's compensation remains delegated after the approver signs out.
        login(client, "engineer-1")
        observe(path, clock, 1, rule("first", "manual_inspection", recorded_at=at(1)))
        observe(path, clock, 2)  # Unchanged evidence is the same event.
        observe(path, clock, 3, rule("crossing", "manual_inspection", recorded_at=at(3)))
        observe(path, clock, 4, rule("subsequent", "manual_inspection", recorded_at=at(4)))
        assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"
        observe(path, clock, 60)
        login(client, "approver-1")
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK"
        assert final["reason"] == "CONFIRMED_CONFLICT"
        assert final["observation"]["conflicts"] == 3
        proof = final["observation"]["conflictEvidence"]
        assert proof == {
            "version": 1,
            "windowEnd": utc_text(at(60)),
            "occurredAt": utc_text(at(3)),
            "recordedAt": utc_text(at(3)),
            "ordinal": 2,
            "reasonCode": "CONTRADICTORY_ACTIONS",
            "pins": proof["pins"],
        }
        assert {p["evidenceId"] for p in proof["pins"]} == {BASE, "first", "crossing"}
        url = receipt_url(final)
        response = client.get(url)
        payload = response.json()
        assert payload["trigger"] == final["observation"]
        assert (
            payload["evidenceRefs"]
            == client.get(receipt_url(final, "APPLY")).json()["evidenceRefs"]
        )
        assert "crossing" not in {p["evidenceId"] for p in payload["evidenceRefs"]}
        assert "subsequent" not in response.text
        pdf = retry_report(client, path, clock, execution_id, payload["receiptId"])
        assert b"crossing" in pdf.content and b"subsequent" not in pdf.content
        checksum = hashlib.sha256(response.content).hexdigest().encode()
        assert checksum[:56] in pdf.content and checksum[56:] in pdf.content

        # Even a later authoritative correction cannot replace the frozen reason.
        observe(path, clock, 70, rule("new", "manual_inspection", recorded_at=at(70)))
        assert client.get(url).content == response.content
        assert client.get(url + "/pdf").content == pdf.content
        assert target_state(path) == (3, {"minutes": 30})


def test_current_acl_covers_all_conflict_pins_and_cached_pdf_without_hiding_outcome(tmp_path):
    path = tmp_path / "revoked.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        late = rule("late-policy", "manual_inspection", recorded_at=at(1))
        observe(path, clock, 1, late)
        observe(path, clock, 60)
        final = execution(client, execution_id)
        url, apply = receipt_url(final), receipt_url(final, "APPLY")
        pins = {p["evidenceId"]: p for p in final["observation"]["conflictEvidence"]["pins"]}
        source = "/sources/" + pins["late-policy"]["pinId"]
        assert client.get(url + source).json() == {**pins["late-policy"], "text": late.text}
        assert client.get(apply + source).status_code == 404
        assert client.get(url + "/sources/missing").status_code == 404
        pdf = retry_report(client, path, clock, execution_id, url.rsplit("/", 1)[1])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "DELETE FROM evidence_acl WHERE evidence_id='late-policy' AND role='approver'"
            )
        for suffix in ("", "/pdf", source, "/sources/" + pins[BASE]["pinId"]):
            denied = client.get(url + suffix, headers={"If-None-Match": pdf.headers["etag"]})
            assert denied.status_code == 404 and "etag" not in denied.headers
            assert "late-policy" not in denied.text
        limited = execution(client, execution_id)
        assert limited["state"] == "ROLLED_BACK"
        assert limited["reason"] == "CONFIRMED_CONFLICT"
        assert "conflictEvidence" not in limited["observation"]
        assert [r["kind"] for r in limited["receipts"]] == ["APPLY"]
        assert client.get(apply).status_code == 200
        login(client, "other-tenant")
        assert client.get(url + source).status_code == 404


def test_rehashed_receipt_and_outbox_cannot_substitute_another_observation(tmp_path):
    path = tmp_path / "swapped.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        observe(path, clock, 1, rule("first", "manual_inspection", recorded_at=at(1)))
        observe(path, clock, 2, rule("second", "manual_inspection", recorded_at=at(2)))
        observe(path, clock, 60)
        url = receipt_url(execution(client, execution_id))
        with rewrite_trigger(path) as trigger:
            proof = trigger["conflictEvidence"]
            proof["occurredAt"] = proof["recordedAt"] = utc_text(at(2))
        for suffix in ("", "/pdf"):
            invalid = client.get(url + suffix)
            assert invalid.status_code == 409
            assert invalid.json()["detail"]["code"] == "RECEIPT_UNVERIFIED"
        assert execution(client, execution_id)["state"] == "ROLLBACK_UNKNOWN"


def test_rollback_requires_exact_json_type_even_for_numerically_equal_targets(tmp_path):
    path = tmp_path / "typed.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE v2_mock_nodes SET value_json=? WHERE ref='alert-interval' AND revision=2",
                (canonical({"minutes": 20.0}),),
            )
        observe(path, clock, 600)
        final = execution(client, execution_id)
        assert final["state"] == "NEEDS_REVIEW" and final["reason"] == "TARGET_DRIFT"
        assert target_state(path)[0] == 2


def test_cycle_evidence_cannot_be_downgraded_to_a_legacy_receipt_for_cached_pdf(tmp_path):
    path = tmp_path / "cycle.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        scope = {"recorded_at": at(1), "readable_roles": ["approver"]}
        observe(
            path,
            clock,
            1,
            rule("cycle-a", "manual_inspection", supersedes=["cycle-b"], **scope),
            rule("cycle-b", "manual_inspection", supersedes=["cycle-a"], **scope),
        )
        observe(path, clock, 60)
        final = execution(client, execution_id)
        assert final["observation"]["conflictEvidence"]["reasonCode"] == "PRECEDENCE_CYCLE"
        url = receipt_url(final)
        pdf = retry_report(client, path, clock, execution_id, url.rsplit("/", 1)[1])
        assert b"cycle-a" in pdf.content
        login(client, "engineer-1")
        assert client.get(url + "/pdf").status_code == 404
        with rewrite_trigger(path) as trigger:
            del trigger["conflictEvidence"]
        stale = client.get(url + "/pdf", headers={"If-None-Match": pdf.headers["etag"]})
        assert stale.status_code == 409 and "etag" not in stale.headers
        assert client.get(url).status_code == 409


def test_disabled_approver_cannot_collect_more_evidence_and_monitor_still_times_out(tmp_path):
    path = tmp_path / "disabled.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        login(client, "engineer-1")
        disable_user(path, "approver-1")
        observe(path, clock, 1, rule("later", "manual_inspection", recorded_at=at(1)))
        observe(path, clock, 180)
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK"
        assert final["reason"] == "OBSERVATION_TIMEOUT"
        assert not final["observation"]["conflictObserved"]
        with closing(sqlite3.connect(path)) as db:
            assert not db.execute("SELECT 1 FROM execution_events_v2 WHERE source='eie'").fetchone()


def test_preupgrade_conflict_event_does_not_acquire_invented_pins(tmp_path):
    path = tmp_path / "historical.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock)
        with closing(sqlite3.connect(path)) as db, db:
            old = Observation("eie", "legacy", "CONFLICT", at(1), at(1))
            assert record_observation(db, execution_id, old)
        observe(path, clock, 60)
        final = execution(client, execution_id)
        assert final["reason"] == "CONFIRMED_CONFLICT"
        assert "conflictEvidence" not in final["observation"]
        url = receipt_url(final)
        assert client.get(url).json()["trigger"] == final["observation"]
        pdf = retry_report(client, path, clock, execution_id, url.rsplit("/", 1)[1])
        assert b"CONFIRMED_CONFLICT" in pdf.content and b"Observed source" not in pdf.content


def pending_rollback(client, path, clock):
    execution_id = activate(client, path, clock)
    observe(path, clock, 1, rule("new-sop", "manual_inspection", recorded_at=at(1)))
    clock.value = at(60)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        _monitor(db, clock())
    assert execution(client, execution_id)["state"] == "ROLLBACK_PENDING"
    return execution_id


def test_pending_conflict_proof_must_match_before_any_rollback_write(tmp_path):
    path = tmp_path / "before-effect.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = pending_rollback(client, path, clock)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE outbox_v2 SET trigger_json=json_set(trigger_json,"
                "'$.conflictEvidence.ordinal',2) WHERE kind='ROLLBACK'"
            )
        worker_tick(path, worker_id="effect", clock=clock)
        assert target_state(path) == (2, {"minutes": 20})
        final = execution(client, execution_id)
        assert final["state"] == "NEEDS_REVIEW" and final["reason"] == "ACTION_BINDING_MISMATCH"
        assert [row["kind"] for row in final["receipts"]] == ["APPLY"]


def test_document_revoked_after_decision_does_not_cancel_delegated_compensation(tmp_path):
    path = tmp_path / "after-decision.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = pending_rollback(client, path, clock)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DELETE FROM evidence_acl WHERE evidence_id='new-sop' AND role='approver'")
        worker_tick(path, worker_id="effect", clock=clock)
        assert target_state(path) == (3, {"minutes": 30})
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK" and final["reason"] == "CONFIRMED_CONFLICT"
        assert "conflictEvidence" not in final["observation"]
