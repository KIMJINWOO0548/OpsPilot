"""The next temporary change must never adopt an expiring value as its baseline."""

import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from opspilot_x.copilot.worker import worker_tick

from conftest import login
from copilot_fixtures import change_spec, copilot_client, dry_run, recorded_rows, register
from test_copilot_review import CONDITIONS, command, detail, review_binding
from test_copilot_worker import (
    Clock,
    advance_worker,
    approve_change,
    receipts_in_db,
    start_change,
    target_state,
)

TTL_ONLY = {**CONDITIONS, "errorThresholdBps": None, "conflictThreshold": None}


def approve_next(client, clock, key, *, kind="CONFIG"):
    login(client, "engineer-1")
    now = clock().isoformat()
    spec = change_spec(kind, effectiveAt=now, knownAsOf=now)
    if kind == "CONFIG":
        spec["params"] = {"minutes": 15}
    request_id = register(client, spec, key=key)["id"]
    dry_run(client, request_id)
    login(client, "approver-1")
    pending = detail(client, request_id)
    # The independent SQL fixture can have recent local history or none.
    action = pending["riskAssessment"]["recommendation"]
    assert action in {"APPROVE", "APPROVE_WITH_CONDITIONS"}
    response = command(
        client,
        request_id,
        "decision",
        review_binding(pending),
        action=action,
        conditions=TTL_ONLY if action == "APPROVE_WITH_CONDITIONS" else None,
        reason="Review an independent change against the latest snapshot",
    )
    assert response.status_code == 200, response.text
    return request_id, detail(client, request_id)["approval"]


def assert_locked(response):
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "TARGET_CANARY_LOCKED"


def test_active_canary_cannot_become_a_second_rollback_baseline(tmp_path):
    path = tmp_path / "active.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        first = approve_change(client, conditions=TTL_ONLY)
        first_id = start_change(client, *first).json()["executionId"]
        advance_worker(client, path, first_id, clock, "CANARY_ACTIVE")
        clock.value += timedelta(seconds=1)
        second = approve_next(client, clock, "next")
        blocked = detail(client, second[0])
        assert blocked["dryRun"]["diff"][0]["before"] == {"minutes": 20}
        assert "TARGET_CANARY_LOCKED" in blocked["reasonCodes"]
        assert "START_EXECUTION" not in blocked["allowedActions"]
        before = recorded_rows(path, "executions_v2", "outbox_v2", "request_idempotency_v2")
        assert_locked(start_change(client, *second))
        assert_locked(start_change(client, *second, key="second-key"))
        assert recorded_rows(path, *before) == before
        assert start_change(client, *first, key="lost-reply").json()["executionId"] == first_id
        assert target_state(path) == (2, {"minutes": 20})
        clock.value += timedelta(seconds=599)
        advance_worker(client, path, first_id, clock, "ROLLED_BACK")
        assert target_state(path) == (3, {"minutes": 30})
        assert start_change(client, *second).status_code == 409
        renewed = approve_next(client, clock, "renewed")
        started = start_change(client, *renewed)
        assert started.status_code == 202, started.text
        advance_worker(client, path, started.json()["executionId"], clock, "CANARY_ACTIVE")
        assert target_state(path) == (4, {"minutes": 15})


def test_queued_canary_reserves_only_its_target_until_cancelled(tmp_path):
    path = tmp_path / "queued.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        first = approve_change(client, conditions=TTL_ONLY)
        assert start_change(client, *first).status_code == 202
        second = approve_next(client, clock, "next")
        assert_locked(start_change(client, *second))
        for tenant, team in (("other", "team_a"), ("demo", "team_b")):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute(
                    "UPDATE change_requests_v2 SET tenant=?,team=? WHERE id=?",
                    (tenant, team, first[0]),
                )
            assert "START_EXECUTION" in detail(client, second[0])["allowedActions"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE change_requests_v2 SET tenant='demo',team='team_a' WHERE id=?", (first[0],)
            )
        independent = approve_next(client, clock, "elsewhere", kind="SQL")
        assert start_change(client, *independent).status_code == 202
        login(client, "engineer-1")
        response = command(
            client,
            first[0],
            "cancel",
            review_binding(detail(client, first[0])),
            reason="Release the pending reservation",
        )
        assert response.status_code == 200, response.text
        renewed = approve_next(client, clock, "renewed")
        assert start_change(client, *renewed).status_code == 202


def test_unconfirmed_effect_and_quarantined_target_stay_locked(tmp_path):
    from opspilot_x.copilot.restore import quarantine_restored_copilot

    path = tmp_path / "lost.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        started = start_change(client, *approve_change(client, conditions=TTL_ONLY))
        execution_id = started.json()["executionId"]

        def lose_reply(_):
            raise RuntimeError("lost response")

        with pytest.raises(RuntimeError, match="lost response"):
            worker_tick(path, worker_id="original", clock=clock, after_effect=lose_reply)
        second = approve_next(client, clock, "next")
        assert_locked(start_change(client, *second))
        clock.value += timedelta(seconds=16)
        advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        with closing(sqlite3.connect(path)) as db, db:
            quarantine_restored_copilot(db)
        restored = approve_next(client, clock, "restored")
        assert_locked(start_change(client, *restored))
        assert target_state(path) == (2, {"minutes": 20})
        assert len(receipts_in_db(path)) == 1


@pytest.mark.parametrize("already_applied", [False, True])
def test_worker_refuses_a_preexisting_overlapping_intent(tmp_path, already_applied):
    path = tmp_path / "legacy.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        first = approve_change(client, conditions=TTL_ONLY)
        first_id = start_change(client, *first).json()["executionId"]
        advance_worker(client, path, first_id, clock, "CANARY_ACTIVE")
        clock.value += timedelta(seconds=1)
        second = approve_next(client, clock, "next")
        # Recreate two overlapping intents from a database predating the admission guard.
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE executions_v2 SET state='CANCELED' WHERE id=?", (first_id,))
        started = start_change(client, *second)
        assert started.status_code == 202, started.text
        second_id = started.json()["executionId"]
        if already_applied:
            advance_worker(client, path, second_id, clock, "CANARY_ACTIVE")
            clock.value += timedelta(seconds=600)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE executions_v2 SET state='CANARY_ACTIVE' WHERE id=?", (first_id,))
        held = advance_worker(client, path, second_id, clock, "NEEDS_REVIEW")
        assert held["reason"] == "TARGET_CANARY_LOCKED"
        if already_applied:
            # Neither automatic rollback may reintroduce an expired temporary value.
            advance_worker(client, path, first_id, clock, "NEEDS_REVIEW")
            assert target_state(path) == (3, {"minutes": 15})
            assert len(receipts_in_db(path)) == 2
            return
        assert target_state(path) == (2, {"minutes": 20})
        clock.value += timedelta(seconds=599)
        advance_worker(client, path, first_id, clock, "ROLLED_BACK")
        assert target_state(path) == (3, {"minutes": 30})
        assert len(receipts_in_db(path)) == 2
