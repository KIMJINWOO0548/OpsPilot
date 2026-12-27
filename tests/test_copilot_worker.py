"""Local worker lifecycle checks with a deliberately controlled UTC clock."""

import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta

import pytest
from opspilot_x.auth import revoke_sessions

from conftest import login
from copilot_fixtures import NOW, copilot_client, dry_run, effect_rows, recorded_rows, register
from test_copilot_review import CONDITIONS, command, detail, requested_review, review_binding

EXECUTIONS = "/api/v2/executions"


class Clock:
    def __init__(self, now=NOW):
        self.value = now

    def __call__(self):
        return self.value


def approve_change(client, *, conditions=None, spec=None):
    if spec is None:
        request_id = requested_review(client)
    else:
        request_id = register(client, spec)["id"]
        dry_run(client, request_id)
    login(client, "approver-1")
    pending = detail(client, request_id)
    approval = command(
        client,
        request_id,
        "decision",
        review_binding(pending),
        action="APPROVE_WITH_CONDITIONS",
        conditions=conditions or CONDITIONS,
        reason="Independent synthetic canary review",
    )
    assert approval.status_code == 200, approval.text
    assert detail(client, request_id)["state"] == "APPROVED"
    return request_id, detail(client, request_id)["approval"]


def start_change(client, request_id, approval, *, key="start-local-canary"):
    return command(
        client,
        request_id,
        "executions",
        {
            "approvalId": approval["id"],
            "reviewVersion": approval["reviewVersion"],
            "approvalDigest": approval["approvalDigest"],
        },
        key=key,
    )


def execution(client, execution_id):
    response = client.get(f"{EXECUTIONS}/{execution_id}")
    assert response.status_code == 200, response.text
    return response.json()


def target_state(path):
    with closing(sqlite3.connect(path)) as db:
        revision, data = db.execute(
            """
            SELECT revision, value_json FROM v2_mock_nodes
            WHERE tenant='demo' AND team='team_a' AND ref='alert-interval'
            ORDER BY revision DESC LIMIT 1
            """
        ).fetchone()
    return revision, json.loads(data)


def receipts_in_db(path):
    return recorded_rows(path, "operation_receipts_v2")["operation_receipts_v2"]


def advance_worker(client, path, execution_id, clock, desired, *, worker_id="test-worker"):
    from opspilot_x.copilot.worker import worker_tick

    for _ in range(6):
        state = execution(client, execution_id)
        if state["state"] == desired:
            return state
        worker_tick(path, worker_id=worker_id, clock=clock)
    state = execution(client, execution_id)
    assert state["state"] == desired, state
    return state


def test_approved_request_starts_once_across_keys_and_rolls_back_at_ttl(tmp_path):
    path = tmp_path / "canary-ttl.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        before_rows = effect_rows(path)
        request_id, approval = approve_change(
            client, conditions={**CONDITIONS, "errorThresholdBps": None, "conflictThreshold": None}
        )
        assert effect_rows(path) == before_rows
        revision, before = target_state(path)
        assert before == {"minutes": 30}

        first = start_change(client, request_id, approval)
        assert first.status_code == 202, first.text
        execution_id = first.json()["executionId"]
        for key in ("start-local-canary", "new-client-start-key"):
            repeated = start_change(client, request_id, approval, key=key)
            assert repeated.status_code == 202, repeated.text
            assert repeated.json()["executionId"] == execution_id
        mixed = start_change(client, request_id, dict(approval, approvalDigest="0" * 64))
        assert mixed.status_code == 409, mixed.text
        assert len(recorded_rows(path, "executions_v2")["executions_v2"]) == 1
        assert len(recorded_rows(path, "outbox_v2")["outbox_v2"]) == 1
        assert effect_rows(path) == before_rows

        from opspilot_x.copilot.worker import worker_tick

        queued = recorded_rows(path, "executions_v2", "outbox_v2")
        with closing(sqlite3.connect(path, isolation_level=None)) as held:
            held.execute("BEGIN IMMEDIATE")
            stalled = worker_tick(path, worker_id="contention-worker", clock=clock)
            assert stalled.busy and not stalled.processed
            held.rollback()
        assert recorded_rows(path, "executions_v2", "outbox_v2") == queued
        assert target_state(path) == (revision, before)

        def arrive_after_replacement(direction):
            assert direction == "APPLY"
            clock.value += timedelta(seconds=16)
            worker_tick(path, worker_id="lease-replacement", clock=clock)

        def tick(worker_id):
            return worker_tick(
                path, worker_id=worker_id, clock=clock, after_effect=arrive_after_replacement
            )

        with ThreadPoolExecutor(max_workers=2) as workers:
            list(workers.map(tick, ("initial-worker", "competing-worker")))
        active = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        assert target_state(path) == (revision + 1, {"minutes": 20})
        with closing(sqlite3.connect(path)) as db:
            assert db.execute(
                "SELECT lease_generation FROM outbox_v2 WHERE execution_id=? AND kind='APPLY'",
                (execution_id,),
            ).fetchone() == (2,)
        activation = datetime.fromisoformat(active["activatedAt"])

        clock.value = activation + timedelta(seconds=599, microseconds=999999)
        worker_tick(path, worker_id="test-worker", clock=clock)
        assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"
        assert target_state(path) == (revision + 1, {"minutes": 20})

        clock.value = activation + timedelta(seconds=600)
        advance_worker(client, path, execution_id, clock, "ROLLED_BACK", worker_id="replacement")
        assert target_state(path) == (revision + 2, before)
        assert len(receipts_in_db(path)) == 2
        worker_tick(path, worker_id="old-worker", clock=clock)
        assert target_state(path) == (revision + 2, before)
        assert len(receipts_in_db(path)) == 2


def test_expired_ttl_does_not_imply_a_verified_rollback(tmp_path):
    path = tmp_path / "worker-paused.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(
            client,
            conditions={**CONDITIONS, "errorThresholdBps": None, "conflictThreshold": None},
        )
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        active = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        activated = datetime.fromisoformat(active["activatedAt"])
        deadline = activated + timedelta(seconds=CONDITIONS["activeTtlSeconds"])
        clock.value = deadline + timedelta(seconds=5)
        overdue = execution(client, execution_id)
        assert overdue["state"] == "CANARY_ACTIVE"
        assert overdue["observation"]["reasons"] == ["TTL_EXPIRED"]
        assert overdue["rolledBackAt"] is None
        assert target_state(path) == (2, {"minutes": 20})
        assert len(receipts_in_db(path)) == 1

        clock.value += timedelta(seconds=10)
        recovered = advance_worker(client, path, execution_id, clock, "ROLLED_BACK")
        assert datetime.fromisoformat(recovered["observation"]["activeUntil"]) == deadline
        assert datetime.fromisoformat(recovered["rolledBackAt"]) == clock.value
        assert target_state(path) == (3, {"minutes": 30})
        rollback = next(r for r in recovered["receipts"] if r["kind"] == "ROLLBACK")
        receipt = client.get(f"{EXECUTIONS}/{execution_id}/receipts/{rollback['id']}").json()
        assert recovered["rolledBackAt"] == receipt["occurredAt"]


def test_late_confirmation_keeps_the_original_observation_deadline(tmp_path):
    from opspilot_x.copilot.worker import worker_tick

    path = tmp_path / "late-confirmation.sqlite3"
    clock = Clock()
    conditions = {**CONDITIONS, "activeTtlSeconds": 1800, "conflictThreshold": None}
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client, conditions=conditions)
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        applied_at = clock.value
        deadline = applied_at + timedelta(seconds=conditions["observationTimeoutSeconds"])

        def stall_after_commit(kind):
            assert kind == "APPLY"
            clock.value = datetime.fromisoformat(approval["expiresAt"]) + timedelta(seconds=1)

        worker_tick(path, worker_id="slow", clock=clock, after_effect=stall_after_commit)
        assert (
            deadline < clock.value < applied_at + timedelta(seconds=conditions["activeTtlSeconds"])
        )
        assert execution(client, execution_id)["state"] == "APPLYING"
        saved = receipts_in_db(path)
        assert len(saved) == 1

        # The next lease may confirm the existing effect, never apply it a second time.
        worker_tick(path, worker_id="recovery", clock=clock)
        active = execution(client, execution_id)
        assert active["state"] == "CANARY_ACTIVE"
        assert datetime.fromisoformat(active["activatedAt"]) == applied_at
        assert datetime.fromisoformat(active["observation"]["observationDeadline"]) == deadline
        assert active["observation"]["reasons"] == ["OBSERVATION_TIMEOUT"]
        assert active["rolledBackAt"] is None
        assert receipts_in_db(path) == saved
        assert target_state(path) == (2, {"minutes": 20})

        worker_tick(path, worker_id="monitor", clock=clock)
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK"
        assert final["reason"] == "OBSERVATION_TIMEOUT"
        assert datetime.fromisoformat(final["rolledBackAt"]) == clock.value
        assert len(receipts_in_db(path)) == 2
        assert target_state(path) == (3, {"minutes": 30})


def test_effect_receipts_recover_after_committed_response_loss_and_process_restart(tmp_path):
    from opspilot_x.copilot.worker import worker_tick

    path = tmp_path / "restarted-worker.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]

        def lose_response(direction):
            assert direction == "APPLY"
            raise RuntimeError("synthetic original worker stopped after commit")

        with pytest.raises(RuntimeError, match="stopped after commit"):
            worker_tick(path, worker_id="original", clock=clock, after_effect=lose_response)
        revision, state = target_state(path)
        assert state == {"minutes": 20}
        assert len(receipts_in_db(path)) == 1

        clock.value += timedelta(seconds=16)
        # Keep the process-restart assertion independent of PDF renderer startup.
        process = subprocess.run(
            [
                sys.executable,
                "-c",
                "from datetime import datetime; from pathlib import Path; import sys;"
                "from opspilot_x.copilot import worker;"
                "worker._render_one = lambda path: 0;"
                "result = worker.worker_tick(Path(sys.argv[1]), worker_id='new-process', "
                "clock=lambda: datetime.fromisoformat(sys.argv[2]));"
                "assert result.processed == 1",
                str(path),
                clock.value.isoformat(),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        assert process.returncode == 0, process.stderr
        active = execution(client, execution_id)
        assert active["state"] == "CANARY_ACTIVE", active
        assert len(active["receipts"]) == 1
        assert target_state(path) == (revision, state)
        assert len(receipts_in_db(path)) == 1

        activation = datetime.fromisoformat(active["activatedAt"])
        clock.value = activation + timedelta(seconds=600)

        def lose_rollback_response(direction):
            assert direction == "ROLLBACK"
            raise RuntimeError("synthetic rollback committed before confirmation")

        with pytest.raises(RuntimeError, match="rollback committed"):
            for _ in range(4):
                worker_tick(
                    path,
                    worker_id="original-rollback",
                    clock=clock,
                    after_effect=lose_rollback_response,
                )
        assert target_state(path) == (revision + 1, {"minutes": 30})
        saved = receipts_in_db(path)
        assert len(saved) == 2
        clock.value += timedelta(seconds=16)
        rolled_back = advance_worker(
            client, path, execution_id, clock, "ROLLED_BACK", worker_id="new-rollback-worker"
        )
        rollback = next(item for item in rolled_back["receipts"] if item["kind"] == "ROLLBACK")
        recovered = client.get(f"{EXECUTIONS}/{execution_id}/receipts/{rollback['id']}")
        assert recovered.status_code == 200, recovered.text
        assert recovered.json()["appliedReceiptId"] == active["receipts"][0]["id"]
        assert target_state(path) == (revision + 1, {"minutes": 30})
        assert receipts_in_db(path) == saved


def test_revoked_session_after_queue_cannot_write_target(tmp_path):
    path = tmp_path / "revoked-worker.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        before = target_state(path)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        revoke_sessions(path, "approver-1")
        login(client, "engineer-1")
        state = advance_worker(client, path, started.json()["executionId"], clock, "NEEDS_REVIEW")
        assert state["receipts"] == []
        assert target_state(path) == before
        assert receipts_in_db(path) == []


def test_known_approval_expiry_after_queue_cannot_write_target(tmp_path):
    path = tmp_path / "expired-worker.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        before = target_state(path)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]
        clock.value = datetime.fromisoformat(approval["expiresAt"])
        expired = advance_worker(client, path, execution_id, clock, "NEEDS_REVIEW")
        assert expired["receipts"] == []
        assert target_state(path) == before
        assert receipts_in_db(path) == []


def test_missing_apply_receipt_cannot_authorize_a_new_write(tmp_path):
    from opspilot_x.copilot.worker import worker_tick

    path = tmp_path / "missing-worker-receipt.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]

        def lose_reply(direction):
            assert direction == "APPLY"
            raise RuntimeError("synthetic committed response loss")

        with pytest.raises(RuntimeError, match="committed response loss"):
            worker_tick(path, worker_id="original", clock=clock, after_effect=lose_reply)
        applied = target_state(path)
        assert applied[1] == {"minutes": 20}
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "DELETE FROM operation_receipts_v2 WHERE execution_id=?",
                (execution_id,),
            )

        clock.value += timedelta(seconds=16)
        unresolved = advance_worker(client, path, execution_id, clock, "APPLY_UNKNOWN")
        assert unresolved["receipts"] == []
        clock.value += timedelta(seconds=32)
        worker_tick(path, worker_id="replacement", clock=clock)
        assert execution(client, execution_id)["state"] == "APPLY_UNKNOWN"
        assert target_state(path) == applied
        assert receipts_in_db(path) == []


def test_target_revision_drift_cannot_be_overwritten_at_rollback(tmp_path):
    path = tmp_path / "drifted-worker.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(
            client, conditions={**CONDITIONS, "errorThresholdBps": None, "conflictThreshold": None}
        )
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]
        current = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        activation = datetime.fromisoformat(current["activatedAt"])
        applied_revision, applied = target_state(path)

        changed_at = (activation + timedelta(seconds=20)).isoformat(timespec="microseconds")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """
                INSERT INTO v2_mock_nodes(tenant, team, ref, asset_id, unit, operation_id,
                    value_json, critical, roles, revision, valid_from, valid_to, recorded_at)
                SELECT tenant, team, ref, asset_id, unit, operation_id, value_json,
                    critical, roles, revision+1, ?, valid_to, ?
                FROM v2_mock_nodes
                WHERE tenant='demo' AND team='team_a' AND ref='alert-interval' AND revision=?
                """,
                (changed_at, changed_at, applied_revision),
            )
        clock.value = activation + timedelta(seconds=600)
        final = advance_worker(client, path, execution_id, clock, "NEEDS_REVIEW")
        assert len(final["receipts"]) == 1
        assert target_state(path) == (applied_revision + 1, applied)
        assert len(receipts_in_db(path)) == 1


def test_closed_error_window_rolls_back_before_ttl_without_duplicate_samples(tmp_path):
    from opspilot_x.copilot.canary import Observation
    from opspilot_x.copilot.worker import record_observation, worker_tick

    path = tmp_path / "threshold-worker.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        started = start_change(client, request_id, approval)
        assert started.status_code == 202, started.text
        execution_id = started.json()["executionId"]
        active = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        activated = datetime.fromisoformat(active["activatedAt"])
        samples = [
            Observation(
                "fixture",
                f"sample-{number}",
                "ERROR" if number < 2 else "OK",
                activated + timedelta(seconds=10),
                activated + timedelta(seconds=11),
            )
            for number in range(20)
        ]
        with closing(sqlite3.connect(path)) as db, db:
            assert all(record_observation(db, execution_id, sample) for sample in samples)
            assert record_observation(db, execution_id, samples[0]) is False
        clock.value = activated + timedelta(seconds=59)
        worker_tick(path, worker_id="before-window-close", clock=clock)
        assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"

        clock.value = activated + timedelta(seconds=60)
        finished = advance_worker(client, path, execution_id, clock, "ROLLED_BACK")
        rollback = next(item for item in finished["receipts"] if item["kind"] == "ROLLBACK")
        receipt = client.get(f"{EXECUTIONS}/{execution_id}/receipts/{rollback['id']}")
        assert receipt.status_code == 200, receipt.text
        assert receipt.json()["trigger"]["reason"] == "ERROR_THRESHOLD"
        assert target_state(path)[1] == {"minutes": 30}
