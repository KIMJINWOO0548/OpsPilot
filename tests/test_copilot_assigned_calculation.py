"""Only the author and the current assignee may replace an assigned simulation."""

from contextlib import closing

from fastapi.testclient import TestClient
from opspilot_x.auth import revoke_sessions
from opspilot_x.copilot import api

from conftest import login
from copilot_fixtures import REQUESTS, copilot_client, dry_run, recorded_rows
from test_copilot_review import (
    add_reviewer,
    command,
    confirm,
    detail,
    requested_review,
    review_binding,
)


def handover(client, request_id, assignee):
    response = command(
        client,
        request_id,
        "handover",
        review_binding(detail(client, request_id)),
        assigneeRef=assignee,
        reason="교대 담당자에게 원복 조건 확인 요청",
    )
    assert response.status_code == 200, response.text


def calculate(client, request_id):
    return client.post(
        f"{REQUESTS}/{request_id}/dry-runs",
        json={"requestRevision": 1},
        headers={"Idempotency-Key": "replace-calculation"},
    )


def assert_denied(client, request_id):
    current = detail(client, request_id)
    response = calculate(client, request_id)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ASSIGNED_REVIEW_REQUIRED"
    assert "RUN_DRY_RUN" not in current["allowedActions"]


def test_previous_reviewer_cannot_reset_handover_notes_or_active_confirmation(tmp_path):
    path = tmp_path / "handover.sqlite3"
    with copilot_client(path, phase=2) as client, closing(TestClient(client.app)) as assignee:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client, "PERMISSION")
        login(client, "approver-1")
        assert "RUN_DRY_RUN" in detail(client, request_id)["allowedActions"]
        dry_run(client, request_id, key="unassigned-review")
        handover(client, request_id, "approver-2")
        login(assignee, "approver-2")
        response = confirm(assignee, detail(assignee, request_id), "impact-scope")
        assert response.status_code == 200, response.text
        before = detail(assignee, request_id)
        assert (
            before["reviewHistory"]["items"][0]["reason"] == "교대 담당자에게 원복 조건 확인 요청"
        )
        assert any(
            item["id"] == "impact-scope" and item["confirmed"]
            for item in before["checklist"]["items"]
        )
        rows = recorded_rows(path, "dry_runs_v2", "request_idempotency_v2")
        assert_denied(client, request_id)
        assert detail(assignee, request_id) == before
        assert recorded_rows(path, *rows) == rows


def test_author_and_assignee_can_recalculate_but_rotation_invalidates_the_assignment(tmp_path):
    path = tmp_path / "generation.sqlite3"
    with copilot_client(path, phase=2) as client:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client)
        login(client, "approver-1")
        handover(client, request_id, "approver-2")
        for user in ("engineer-1", "approver-2"):
            login(client, user)
            assert "RUN_DRY_RUN" in detail(client, request_id)["allowedActions"]
            result = dry_run(client, request_id, key=f"recalculate-{user}")
            assert detail(client, request_id)["dryRun"] == result
        revoke_sessions(path, "approver-2")
        login(client, "approver-2")
        assert_denied(client, request_id)
        assert detail(client, request_id)["dryRun"] == result


def test_handover_while_calculating_discards_the_previous_assignees_result(tmp_path, monkeypatch):
    path = tmp_path / "changed-during-review.sqlite3"
    with copilot_client(path, phase=2) as client, closing(TestClient(client.app)) as peer:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client)
        login(client, "approver-1")
        handover(client, request_id, "approver-2")
        login(client, "approver-2")
        login(peer, "approver-2")
        before = detail(client, request_id)
        rows = recorded_rows(path, "dry_runs_v2")
        compute = api.compute_dry_run

        def transfer_before_publish(*args, **kwargs):
            result = compute(*args, **kwargs)
            handover(peer, request_id, "approver-1")
            return result

        monkeypatch.setattr(api, "compute_dry_run", transfer_before_publish)
        response = calculate(client, request_id)
        assert response.status_code in (403, 409), response.text
        after = detail(client, request_id)
        assert after["assigneeRef"] == "approver-1"
        assert after["reviewVersion"] == before["reviewVersion"] + 1
        assert after["dryRun"] == before["dryRun"]
        assert recorded_rows(path, *rows) == rows
