"""Review history is a scoped read model, never a raw audit log."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

from opspilot_x.auth import revoke_sessions
from opspilot_x.copilot.restore import quarantine_restored_copilot
from opspilot_x.copilot.types import canonical
from opspilot_x.evidence_store import initialize_evidence

from conftest import login
from copilot_fixtures import NOW, REQUESTS, copilot_client, dry_run, recorded_rows
from test_copilot_policy_trace import BASE, rule
from test_copilot_review import (
    CONDITIONS,
    add_reviewer,
    command,
    confirm,
    detail,
    requested_review,
    review_binding,
)

PUBLIC_FIELDS = {"reviewVersion", "kind", "occurredAt"}
EMPTY_HISTORY = {"items": [], "truncated": False}


def transition(client, request, path, reason, **values):
    response = command(
        client,
        request["id"],
        path,
        review_binding(request),
        reason=reason,
        **values,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_only_current_assignee_sees_review_notes_after_handover(tmp_path):
    path = tmp_path / "handover.sqlite3"
    with copilot_client(path, phase=2) as client:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client)
        login(client, "approver-1")
        initial = detail(client, request_id)
        paused = transition(client, initial, "decision", "현장 점검 대기", action="DEFER")
        resumed = transition(client, paused, "reopen", "현장 확인 완료")
        handed_over = transition(
            client, resumed, "handover", "교대자 확인 필요", assigneeRef="approver-2"
        )
        assert "reviewHistory" in handed_over
        summary = handed_over["reviewHistory"]
        assert not summary["truncated"]
        assert [item["kind"] for item in summary["items"]] == ["HANDOVER", "REOPEN", "DEFER"]
        assert all(set(item) == PUBLIC_FIELDS for item in summary["items"])

        login(client, "approver-2")
        before = recorded_rows(path, "review_events_v2", "change_requests_v2")
        history = detail(client, request_id)["reviewHistory"]
        assert recorded_rows(path, "review_events_v2", "change_requests_v2") == before
        for field in (
            "workspaceId",
            "reviewScope",
            "simulationId",
            "simulationDigest",
            "sessionRef",
        ):
            assert field not in canonical(history)
        handover, reopened, deferred = history["items"]
        assert [item["reviewVersion"] for item in history["items"]] == [
            handed_over["reviewVersion"],
            resumed["reviewVersion"],
            paused["reviewVersion"],
        ]
        assert all(datetime.fromisoformat(item["occurredAt"]) == NOW for item in history["items"])
        assert handover["assigneeRef"] == "approver-2"
        assert handover["actorRef"] == "approver-1"
        assert handover["approvalRevoked"] is False
        assert handover["reason"] == "교대자 확인 필요"
        assert reopened["reason"] == "현장 확인 완료"
        assert deferred["reason"] == "현장 점검 대기"

        revoke_sessions(path, "approver-2")
        assert client.get(f"{REQUESTS}/{request_id}").status_code == 401
        for user in ("approver-2", "engineer-1"):
            login(client, user)
            assert detail(client, request_id)["reviewHistory"] == summary
        for user in ("other-approver", "other-tenant"):
            login(client, user)
            assert client.get(f"{REQUESTS}/{request_id}").status_code == 404


def test_revoked_approval_snapshot_requires_intact_bundle_and_skips_attestations(tmp_path):
    path = tmp_path / "approval.sqlite3"
    with copilot_client(path, phase=3) as client:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client, "PERMISSION")
        login(client, "approver-1")
        request = detail(client, request_id)
        for item in request["checklist"]["items"]:
            assert confirm(client, request, item["id"]).status_code == 200
        approved = transition(
            client,
            request,
            "decision",
            "한시 허용",
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
        )
        transition(client, approved, "handover", "다시 검토", assigneeRef="approver-2")
        login(client, "approver-2")
        handed_over = detail(client, request_id)
        assert handed_over["approval"] is None
        handover, decision = handed_over["reviewHistory"]["items"]
        assert handover["approvalRevoked"] is True
        assert decision["reason"] == "한시 허용"
        snapshot = decision["approval"]
        assert set(snapshot) == {"action", "conditions", "createdAt", "expiresAt", "revokedAt"}
        assert snapshot["action"] == "APPROVE_WITH_CONDITIONS"
        assert snapshot["conditions"] == CONDITIONS
        assert datetime.fromisoformat(snapshot["revokedAt"]) == NOW
        assert datetime.fromisoformat(snapshot["createdAt"]) == NOW
        assert datetime.fromisoformat(snapshot["expiresAt"]) == datetime.fromisoformat(
            approved["approval"]["expiresAt"]
        )
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE approvals_v2 SET bundle_json='{}'")
        refreshed = detail(client, request_id)["reviewHistory"]
        assert all("approval" not in item for item in refreshed["items"])


def test_later_evidence_acl_revocation_hides_notes_even_when_original_dry_run_is_visible(tmp_path):
    path = tmp_path / "scope.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        original = detail(client, request_id)
        initialize_evidence(
            path,
            [
                rule(
                    "correction",
                    "manual_inspection",
                    recorded_at=NOW - timedelta(seconds=30),
                    supersedes=[BASE],
                )
            ],
        )
        held = transition(
            client, original, "decision", "correction requires a visit", action="DEFER"
        )
        assert held["reviewHistory"]["items"][0]["reason"] == "correction requires a visit"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "DELETE FROM evidence_acl WHERE evidence_id='correction' AND role='approver'"
            )
        changed = detail(client, request_id)
        assert changed["dryRun"] == original["dryRun"]
        assert set(changed["reviewHistory"]["items"][0]) == PUBLIC_FIELDS

        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DELETE FROM evidence_acl WHERE evidence_id=? AND role='approver'", (BASE,))
        detached = detail(client, request_id)
        assert detached["dryRun"] is None
        assert detached["reviewHistory"] == EMPTY_HISTORY
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE v2_mock_nodes SET roles='[]' WHERE ref='alert-interval'")
        assert client.get(f"{REQUESTS}/{request_id}").status_code == 404


def test_new_simulation_does_not_inherit_old_handover_notes(tmp_path):
    path = tmp_path / "new-run.sqlite3"
    with copilot_client(path, phase=2) as client:
        add_reviewer(path, "approver-2")
        request_id = requested_review(client)
        login(client, "approver-1")
        request = detail(client, request_id)
        transition(client, request, "handover", "이전 계산 확인", assigneeRef="approver-2")
        login(client, "approver-2")
        dry_run(client, request_id, key="another-calculation")
        refreshed = detail(client, request_id)
        assert refreshed["dryRun"]["simulationId"] != request["dryRun"]["simulationId"]
        assert refreshed["reviewHistory"] == EMPTY_HISTORY


def test_restore_rotation_separates_even_already_deferred_events(tmp_path):
    path = tmp_path / "restored.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        request = detail(client, request_id)
        held = transition(client, request, "decision", "복구 전 검토", action="DEFER")
        assert held["reviewHistory"]["items"][0]["reason"] == "복구 전 검토"
        with closing(sqlite3.connect(path)) as db, db:
            quarantine_restored_copilot(db)
        assert detail(client, request_id)["reviewHistory"] == EMPTY_HISTORY


def test_invalid_event_details_do_not_leak_or_break_a_valid_row(tmp_path):
    path = tmp_path / "invalid.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        request = detail(client, request_id)
        paused = transition(client, request, "decision", "정상 사유", action="DEFER")
        with closing(sqlite3.connect(path)) as db, db:
            version, stamp, raw = db.execute(
                "SELECT review_version,occurred_at,detail_json FROM review_events_v2"
            ).fetchone()
            bad = {**json.loads(raw), "reason": "private"}
            malformed = [
                "{",
                "null",
                "[]",
                "[" * 1100 + "]" * 1100,
                canonical({"reason": "unbound legacy note"}),
                canonical({**bad, "workspaceId": "another-workspace"}),
                canonical({**bad, "reviewScope": ["private"]}),
                canonical({**bad, "simulationId": "other"}),
                canonical({**bad, "simulationDigest": "0" * 64}),
                canonical({**bad, "reason": ["private"]}),
                canonical({**bad, "reason": "x" * 1001}),
                canonical({**bad, "reason": "x" * 20000}),
                canonical({**bad, "sessionRef": "sensitive"}),
                '{"reason":"duplicate",' + raw[1:],
                raw.replace("정상 사유", r"\ud800"),
            ]
            rows = [(version, "DEFER", "approver-1", stamp, body) for body in malformed] + [
                (version, "DEFER", "other-approver", stamp, canonical(bad)),
                (version, "DEFER", "approver-1", "private", canonical(bad)),
                (version + 1, "DEFER", "approver-1", stamp, canonical(bad)),
                (version, "INTERNAL", "approver-1", stamp, canonical(bad)),
                (
                    version,
                    "HANDOVER",
                    "approver-1",
                    stamp,
                    canonical({**bad, "approvalRevoked": False, "assigneeRef": "other-approver"}),
                ),
            ]
            db.executemany(
                "INSERT INTO review_events_v2 VALUES(?,?,?,?,?,?,?)",
                [(f"bad-{n}", request_id, *values) for n, values in enumerate(rows)],
            )
        assert detail(client, request_id)["reviewHistory"] == paused["reviewHistory"]


def test_history_keeps_only_twenty_recent_decisions(tmp_path):
    path = tmp_path / "bounded.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        request = detail(client, request_id)
        for cycle in range(11):
            paused = transition(
                client, request, "decision", f"pause {cycle}", key=f"pause-{cycle}", action="DEFER"
            )
            request = transition(client, paused, "reopen", f"ready {cycle}", key=f"ready-{cycle}")
        history = request["reviewHistory"]
        assert history["truncated"] is True
        latest = request["reviewVersion"]
        assert [item["reviewVersion"] for item in history["items"]] == list(
            range(latest, latest - 20, -1)
        )
