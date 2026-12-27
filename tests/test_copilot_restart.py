"""An assigned reviewer may reopen an ordinary decision without reading a lost scope."""

import sqlite3
from contextlib import closing

import pytest
from opspilot_x.auth import revoke_sessions
from opspilot_x.copilot.restore import quarantine_restored_copilot

from conftest import login
from copilot_fixtures import REQUESTS, copilot_client, dry_run, effect_rows, recorded_rows
from test_copilot_policy_trace import BASE
from test_copilot_review import (
    add_reviewer,
    command,
    confirm,
    detail,
    requested_review,
    review_binding,
)
from test_copilot_worker import approve_change, execution, start_change


def pause(client, request_id, action="DEFER"):
    login(client, "approver-1")
    review = detail(client, request_id)
    response = command(
        client, request_id, "decision", review_binding(review), action=action, reason="private-note"
    )
    assert response.status_code == 200, response.text
    return response.json()


def withdraw_scope(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM evidence_acl WHERE role='approver' AND evidence_id=?", (BASE,))


def restart(client, request, key="restart", **fields):
    binding = {name: request[name] for name in ("requestRevision", "reviewVersion")}
    return command(
        client, request["id"], "restart-review", {**binding, **fields}, reason="Recheck", key=key
    )


@pytest.mark.parametrize("action", ["DEFER", "REJECT"])
def test_restart_requires_a_new_simulation_and_never_inherits_decisions(tmp_path, action):
    path = tmp_path / "restart.sqlite3"
    with copilot_client(path, phase=3) as client:
        request_id = requested_review(client, "PERMISSION")
        login(client, "approver-1")
        original = detail(client, request_id)
        assert confirm(client, original, "impact-scope").status_code == 200
        paused = command(
            client,
            request_id,
            "decision",
            review_binding(original),
            action=action,
            reason="private-note",
        ).json()
        assert "REOPEN" in paused["allowedActions"]
        assert restart(client, paused, "still-visible").status_code == 409
        withdraw_scope(path)
        before = effect_rows(path)
        hidden = detail(client, request_id)
        assert hidden["dryRun"] is None and "private-note" not in str(hidden)
        assert hidden["allowedActions"] == ["RESTART_REVIEW"]
        assert restart(client, original, "previous").status_code == 409
        assert restart(client, hidden, "revision", requestRevision=2).status_code == 409
        assert restart(client, hidden, "forged", simulationId="old").status_code == 422

        response = restart(client, hidden)
        assert response.status_code == 200, response.text
        pending = response.json()
        assert pending["state"] == "REVIEW_PENDING"
        assert pending["reviewVersion"] == paused["reviewVersion"] + 1
        assert pending["requestRevision"] == paused["requestRevision"]
        assert pending["knownAsOf"] == paused["knownAsOf"]
        assert pending["effectiveAt"] == paused["effectiveAt"]
        assert pending["allowedActions"] == ["RUN_DRY_RUN"]
        assert pending["dryRun"] is None and pending["approval"] is None
        assert restart(client, hidden).json() == pending
        assert restart(client, hidden, "duplicate").status_code == 409
        assert (
            command(
                client,
                request_id,
                "decision",
                review_binding(original),
                action="APPROVE",
                key="old-decision",
            ).status_code
            == 409
        )
        recalculated = dry_run(client, request_id, key="new-scope")
        latest = detail(client, request_id)
        assert recalculated["simulationId"] != original["dryRun"]["simulationId"]
        assert "private-note" not in str(latest)
        assert not any(item["confirmed"] for item in latest["checklist"]["items"])
        assert latest["reviewGate"] == "HOLD"
        assert effect_rows(path) == before
        assert not any(recorded_rows(path, "approvals_v2", "executions_v2", "outbox_v2").values())


def test_restart_revalidates_assignment_generation_and_current_target(tmp_path):
    path = tmp_path / "assignment.sqlite3"
    with copilot_client(path, phase=2) as client:
        add_reviewer(path, "another")
        paused = pause(client, requested_review(client))
        withdraw_scope(path)
        for user in ("engineer-1", "another"):
            login(client, user)
            assert "RESTART_REVIEW" not in detail(client, paused["id"])["allowedActions"]
            assert restart(client, paused, user).status_code == 403
        revoke_sessions(path, "approver-1")
        login(client, "approver-1")
        assert "RESTART_REVIEW" not in detail(client, paused["id"])["allowedActions"]
        assert restart(client, paused).status_code == 403
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE v2_mock_nodes SET roles='[]' WHERE ref='alert-interval'")
        assert client.get(f"{REQUESTS}/{paused['id']}").status_code == 404
        assert restart(client, paused).status_code == 404


def test_restore_or_corrupted_storage_cannot_enable_a_restart(tmp_path):
    path = tmp_path / "quarantine.sqlite3"
    with copilot_client(path, phase=3) as client:
        paused = pause(client, requested_review(client))
        with closing(sqlite3.connect(path)) as db, db:
            original = db.execute("SELECT result_json FROM dry_runs_v2").fetchone()[0]
            db.execute("UPDATE dry_runs_v2 SET result_json='{}'")
        assert "RESTART_REVIEW" not in detail(client, paused["id"])["allowedActions"]
        assert restart(client, paused, "invalid-result").status_code == 409
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE dry_runs_v2 SET result_json=?", (original,))
            quarantine_restored_copilot(db)
        assert "REOPEN" not in detail(client, paused["id"])["allowedActions"]
        assert (
            command(
                client, paused["id"], "reopen", review_binding(paused), reason="restored"
            ).status_code
            == 409
        )
        withdraw_scope(path)
        assert "RESTART_REVIEW" not in detail(client, paused["id"])["allowedActions"]
        assert restart(client, paused, "restored").status_code == 409


def test_pre_effect_handover_keeps_canceled_execution_out_of_the_new_review(tmp_path):
    path = tmp_path / "handover.sqlite3"
    with copilot_client(path, phase=3) as client:
        add_reviewer(path, "next-reviewer")
        request_id, approval = approve_change(client)
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        before = effect_rows(path)
        transfer = command(
            client,
            request_id,
            "handover",
            review_binding(detail(client, request_id)),
            reason="Check the revised shift plan",
            assigneeRef="next-reviewer",
        )
        assert transfer.status_code == 200, transfer.text
        assert execution(client, execution_id)["state"] == "CANCELED"
        login(client, "next-reviewer")
        fresh = detail(client, request_id)
        assert fresh["executionId"] is None
        assert fresh["approval"] is None
        assert fresh["reviewHistory"]["items"][0]["approvalRevoked"]
        assert "APPROVE_WITH_CONDITIONS" in fresh["allowedActions"]
        assert effect_rows(path) == before


def test_assigned_private_review_cannot_be_claimed_by_another_or_rotated_reviewer(tmp_path):
    path = tmp_path / "assignment-bound.sqlite3"
    with copilot_client(path, phase=2) as client:
        add_reviewer(path, "second")
        add_reviewer(path, "third")
        request_id = requested_review(client)
        login(client, "approver-1")
        current = detail(client, request_id)
        first = command(
            client,
            request_id,
            "handover",
            review_binding(current),
            reason="private-note",
            assigneeRef="second",
        )
        assert first.status_code == 200, first.text
        login(client, "second")
        assigned = detail(client, request_id)
        assert "HANDOVER" in assigned["allowedActions"]
        assert "private-note" in str(assigned)
        revoke_sessions(path, "second")
        for user in ("third", "second"):
            login(client, user)
            refreshed = detail(client, request_id)
            assert "private-note" not in str(refreshed)
            assert "HANDOVER" not in refreshed["allowedActions"]
            denied = command(
                client,
                request_id,
                "handover",
                review_binding(refreshed),
                reason="redirect to self",
                assigneeRef=user,
                key=user,
            )
            assert denied.status_code == 403
            assert detail(client, request_id)["reviewVersion"] == assigned["reviewVersion"]
