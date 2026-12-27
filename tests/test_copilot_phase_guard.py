"""A Phase 2 API must not revoke the approval for a Phase 3 execution."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from opspilot_x.api import create_app
from opspilot_x.copilot.worker import worker_tick

from conftest import login
from copilot_fixtures import copilot_client, recorded_rows
from test_copilot_review import CONDITIONS, add_reviewer, command, detail, review_binding
from test_copilot_worker import Clock, approve_change, execution, start_change, target_state


@pytest.mark.parametrize("applied", [False, True], ids=["queued", "active"])
def test_phase_two_preserves_execution_until_phase_three_resumes(tmp_path, applied):
    path = tmp_path / "phase-switch.sqlite3"
    clock = Clock()
    conditions = dict(CONDITIONS, errorThresholdBps=None, conflictThreshold=None)
    with copilot_client(path, phase=3, clock=clock) as client:
        add_reviewer(path, "approver-2")
        request_id, approval = approve_change(client, conditions=conditions)
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        if applied:
            worker_tick(path, worker_id="apply", clock=clock)
        state = "CANARY_ACTIVE" if applied else "APPLY_QUEUED"
        assert execution(client, execution_id)["state"] == state

    tables = ("approvals_v2", "executions_v2", "outbox_v2", "change_requests_v2")
    before = recorded_rows(path, *tables)
    with TestClient(create_app(path, copilot_phase=2, copilot_clock=clock)) as review:
        for user, route, extra in (
            ("engineer-1", "cancel", {}),
            ("approver-1", "handover", {"assigneeRef": "approver-2"}),
        ):
            login(review, user)
            current = detail(review, request_id)
            response = command(
                review, request_id, route, review_binding(current), reason="Review change", **extra
            )
            assert response.status_code == 409, response.text
            assert response.json()["detail"]["code"] == "EXECUTION_REVIEW_REQUIRED"
            assert route.upper() not in current["allowedActions"]
            assert "EXECUTION_REVIEW_REQUIRED" in current["reasonCodes"]
    assert recorded_rows(path, *tables) == before

    with TestClient(create_app(path, copilot_phase=3, copilot_clock=clock)) as resumed:
        login(resumed, "engineer-1")
        assert execution(resumed, execution_id)["state"] == state
        current = detail(resumed, request_id)
        if applied:
            assert "CANCEL" not in current["allowedActions"]
            clock.value += timedelta(seconds=conditions["activeTtlSeconds"])
            worker_tick(path, worker_id="rollback", clock=clock)
            outcome = execution(resumed, execution_id)
            assert outcome["state"] == "ROLLED_BACK" and outcome["reason"] == "TTL_EXPIRED"
            assert target_state(path) == (3, {"minutes": 30})
        else:
            assert "CANCEL" in current["allowedActions"]
            # The rejected Phase 2 command did not consume this idempotency key.
            canceled = command(
                resumed, request_id, "cancel", review_binding(current), reason="Review change"
            )
            assert canceled.status_code == 200, canceled.text
            worker_tick(path, worker_id="idle", clock=clock)
            assert execution(resumed, execution_id)["state"] == "CANCELED"
            assert target_state(path) == (1, {"minutes": 30})
