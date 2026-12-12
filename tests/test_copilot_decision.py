"""Operator-facing telemetry must refer to the same decision as the verified receipt."""

import hashlib
import sqlite3
from contextlib import closing
from datetime import timedelta

from conftest import login
from copilot_fixtures import copilot_client, recorded_rows
from test_copilot_receipts import retry_report
from test_copilot_review import CONDITIONS, detail
from test_copilot_worker import (
    EXECUTIONS,
    Clock,
    advance_worker,
    approve_change,
    execution,
    start_change,
)


def test_live_windows_are_read_only_and_rollback_freezes_the_same_evidence(tmp_path):
    from opspilot_x.copilot.canary import Observation
    from opspilot_x.copilot.worker import record_observation

    path = tmp_path / "operator.sqlite3"
    clock = Clock()
    conditions = dict(CONDITIONS, minimumSamples=2, conflictThreshold=None)
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client, conditions=conditions)
        request = detail(client, request_id)
        assert request["requesterRef"] == "engineer-1"
        assert request["approval"]["approverRef"] == "approver-1"
        queued = start_change(client, request_id, approval).json()
        execution_id = queued["executionId"]
        assert queued["observation"] is None
        advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        clock.value += timedelta(seconds=5)
        with closing(sqlite3.connect(path)) as db, db:
            for i, outcome in enumerate(("OK", "ERROR")):
                record_observation(
                    db,
                    execution_id,
                    Observation("fixture", f"private-{i}", outcome, clock(), clock()),
                )
        assert execution(client, execution_id)["observation"]["windows"] == []
        clock.value += timedelta(seconds=55)
        tables = ("execution_events_v2", "outbox_v2", "operation_receipts_v2", "executions_v2")
        original = recorded_rows(path, *tables)
        snapshot = execution(client, execution_id)
        assert snapshot["state"] == "CANARY_ACTIVE"
        live = snapshot["observation"]
        assert live["reason"] == "ERROR_THRESHOLD"
        assert live["conditions"] == conditions
        assert live["windows"][0]["samples"] == 2
        assert live["windows"][0]["errors"] == 1
        assert live["windows"][0]["errorExceeded"]
        assert "private-" not in str(snapshot)
        assert original == recorded_rows(path, *tables)
        finished = advance_worker(client, path, execution_id, clock, "ROLLED_BACK")
        receipt = next(row for row in finished["receipts"] if row["kind"] == "ROLLBACK")
        url = f"{EXECUTIONS}/{execution_id}/receipts/{receipt['id']}"
        public = client.get(url)
        pinned = public.json()["trigger"]
        assert pinned == live == finished["observation"]
        clock.value += timedelta(hours=1)
        assert execution(client, execution_id)["observation"] == pinned
        pdf = retry_report(client, path, clock, execution_id, receipt["id"])
        assert pdf.content.startswith(b"%PDF-")
        assert b"Errors 1/2" in pdf.content
        assert b"500 bp" in pdf.content
        assert pinned["windows"][0]["end"].encode() in pdf.content
        assert b"private-" not in pdf.content
        checksum = hashlib.sha256(public.content).hexdigest().encode()
        assert checksum[:56] in pdf.content and checksum[56:] in pdf.content
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE executions_v2 SET activated_at=NULL, reason='TTL_EXPIRED' WHERE id=?",
                (execution_id,),
            )
        restored = execution(client, execution_id)
        assert restored["reason"] == pinned["reason"] == "ERROR_THRESHOLD"
        assert restored["activatedAt"] == snapshot["activatedAt"]
        login(client, "other-tenant")
        assert client.get(f"/api/v2/change-requests/{request_id}").status_code == 404
        assert client.get(f"{EXECUTIONS}/{execution_id}").status_code == 404
        login(client, "approver-1")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE operation_receipts_v2 SET payload_digest='bad' WHERE kind='ROLLBACK'"
            )
        failed = execution(client, execution_id)
        assert failed["state"] == "ROLLBACK_UNKNOWN"
        assert failed["observation"] is None
        assert client.get(url + "/pdf").status_code == 409
