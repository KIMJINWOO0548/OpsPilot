"""HTTP review gates validated against real authenticated synthetic requests."""

from datetime import timedelta

from opspilot_x.auth import create_user, revoke_sessions
from opspilot_x.eie import load_seed
from opspilot_x.evidence_store import initialize_evidence

from conftest import PASSWORD, login
from copilot_fixtures import (
    NOW,
    REQUESTS,
    change_spec,
    copilot_client,
    dry_run,
    effect_rows,
    recorded_rows,
    register,
)

CONDITIONS = {
    "activeTtlSeconds": 600,
    "observationWindowSeconds": 60,
    "observationTimeoutSeconds": 180,
    "minimumSamples": 20,
    "errorThresholdBps": 500,
    "conflictThreshold": 0,
}


def detail(client, request_id):
    response = client.get(f"{REQUESTS}/{request_id}")
    assert response.status_code == 200, response.text
    return response.json()


def review_binding(request):
    simulation = request["dryRun"]
    return {
        "requestRevision": request["requestRevision"],
        "reviewVersion": request["reviewVersion"],
        "simulationId": simulation["simulationId"],
        "simulationDigest": simulation["simulationDigest"],
    }


def command(client, request_id, path, binding, *, key=None, **values):
    return client.post(
        f"{REQUESTS}/{request_id}/{path}",
        json={**binding, **values},
        headers={"Idempotency-Key": key or path},
    )


def confirm(client, request, item_id, *, key=None):
    return command(
        client,
        request["id"],
        "checklist",
        review_binding(request),
        key=key or f"confirm-{item_id}",
        checklistDefinitionId=request["checklist"]["definitionId"],
        itemId=item_id,
    )


def add_reviewer(path, reviewer_id):
    create_user(
        path,
        username=reviewer_id,
        password=PASSWORD,
        user_id=reviewer_id,
        tenant="demo",
        team="team_a",
        role="approver",
    )


def requested_review(client, kind="CONFIG", *, key="register-review"):
    saved = register(client, change_spec(kind), key=key)
    dry_run(client, saved["id"])
    return saved["id"]


def test_high_risk_requires_an_independent_reviewer_and_every_item(tmp_path):
    path = tmp_path / "high-risk.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client, "PERMISSION")
        initial = detail(client, request_id)
        risk = initial["riskAssessment"]
        assert risk["riskLevel"] == "High"
        assert risk["recommendation"] == "APPROVE_WITH_CONDITIONS"
        assert 0 < len(risk["keyEvidence"]) <= 3

        forbidden = command(
            client,
            request_id,
            "decision",
            review_binding(initial),
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Attempt by the author",
            key="author-self-approval",
        )
        assert forbidden.status_code == 403, forbidden.text

        # No v1 or synthetic target state may be changed by review.
        before = effect_rows(path)
        login(client, "approver-1")
        current = detail(client, request_id)
        binding = review_binding(current)
        items = {item["id"] for item in current["checklist"]["items"]}
        assert items == {"impact-scope", "policy-evidence", "rollback-bounds"}
        assert "APPROVE_WITH_CONDITIONS" not in current["allowedActions"]
        for item in ("impact-scope", "policy-evidence"):
            response = confirm(client, current, item)
            assert response.status_code == 200, response.text
        waiting = detail(client, request_id)
        assert waiting["reviewVersion"] == current["reviewVersion"]
        assert "APPROVE_WITH_CONDITIONS" not in waiting["allowedActions"]

        missing = command(
            client,
            request_id,
            "decision",
            binding,
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="One required attestation is missing",
            key="missing-attestation",
        )
        assert missing.status_code == 409, missing.text
        forged = command(
            client,
            request_id,
            "decision",
            binding,
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="A forged confirmation must be rejected",
            checked=True,
            key="forged-attestation",
        )
        assert forged.status_code == 422, forged.text

        final_item = confirm(client, current, "rollback-bounds")
        assert final_item.status_code == 200, final_item.text
        assert "APPROVE_WITH_CONDITIONS" in detail(client, request_id)["allowedActions"]
        bypass = command(
            client,
            request_id,
            "decision",
            binding,
            action="APPROVE",
            reason="A high-risk case needs conditions",
            key="plain-approve",
        )
        assert bypass.status_code == 409, bypass.text

        approval_input = dict(
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Independent scope, evidence and rollback checks complete",
            key="conditional-approve",
        )
        outcome = command(client, request_id, "decision", binding, **approval_input)
        assert outcome.status_code == 200, outcome.text
        decision = detail(client, request_id)
        assert decision["state"] == "APPROVED"
        approval = decision["approval"]
        assert approval["reviewVersion"] == binding["reviewVersion"] + 1
        assert approval["approvalDigest"] and approval["id"]
        replay = command(client, request_id, "decision", binding, **approval_input)
        assert replay.status_code == 200, replay.text
        assert detail(client, request_id)["approval"]["id"] == approval["id"]
        assert len(recorded_rows(path, "approvals_v2")["approvals_v2"]) == 1
        assert (
            command(
                client,
                request_id,
                "executions",
                {
                    "approvalId": approval["id"],
                    "approvalDigest": approval["approvalDigest"],
                    "reviewVersion": approval["reviewVersion"],
                },
            ).status_code
            == 404
        )
    assert effect_rows(path) == before


def test_expired_simulation_explains_the_hold_before_reporting_impact(tmp_path):
    now = NOW
    with copilot_client(tmp_path / "expiration.sqlite3", phase=2, clock=lambda: now) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        assert "APPROVE_WITH_CONDITIONS" in detail(client, request_id)["allowedActions"]
        now += timedelta(minutes=15)
        expired = detail(client, request_id)
        risk = expired["riskAssessment"]
        assert risk["recommendation"] == "HOLD"
        assert risk["keyEvidence"][0]["reasonCode"] == "SIMULATION_EXPIRED"
        assert risk["keyEvidence"][0]["pin"] is None
        assert risk["requiredConditions"] == []
        assert "APPROVE_WITH_CONDITIONS" not in expired["allowedActions"]


def test_current_conflict_after_dry_run_holds_independent_approval(tmp_path):
    path = tmp_path / "current-eie.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        initial = detail(client, request_id)
        assert initial["riskAssessment"]["riskLevel"] == "Medium"
        binding = review_binding(initial)

        sop = next(row for row in load_seed() if row.evidence_id == "SOP-A103-v2")
        initialize_evidence(
            path,
            [
                sop.model_copy(
                    update={
                        "evidence_id": evidence_id,
                        "recorded_at": NOW - timedelta(seconds=30),
                        "value": "manual_inspection",
                        "supersedes": [],
                    }
                )
                for evidence_id in ("A-synthetic-current-conflict", "B-same-instruction")
            ],
        )
        visible = detail(client, request_id)
        assert visible["dryRun"]["simulationDigest"] == binding["simulationDigest"]
        assert visible["riskAssessment"]["riskLevel"] == "High"
        assert visible["riskAssessment"]["recommendation"] == "HOLD"
        reasons = visible["riskAssessment"]["keyEvidence"]
        assert {item["pin"]["evidenceId"] for item in reasons if item["pin"]} == {
            "A-synthetic-current-conflict",
            "SOP-A103-v2",
        }
        assert all(item["reasonCode"] == "EIE_CONFLICT" for item in reasons if item["pin"])
        assert "APPROVE_WITH_CONDITIONS" not in visible["allowedActions"]
        pin = next(
            item["pin"]
            for item in visible["riskAssessment"]["keyEvidence"]
            if item["pin"] and item["pin"]["evidenceId"] == "A-synthetic-current-conflict"
        )
        source = client.get(f"{REQUESTS}/{request_id}/sources/{pin['pinId']}")
        assert source.status_code == 200, source.text
        assert source.json()["checksum"] == pin["checksum"]
        stale = command(
            client,
            request_id,
            "decision",
            binding,
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Attempt against an older snapshot",
        )
        assert stale.status_code == 409, stale.text
        assert recorded_rows(path, "approvals_v2")["approvals_v2"] == []


def test_attestation_cannot_be_replayed_after_session_rotation_and_handover(tmp_path):
    path = tmp_path / "approval-races.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client, "PERMISSION")
        add_reviewer(path, "approver-2")
        login(client, "approver-1")
        initial = detail(client, request_id)
        logged_in = review_binding(initial)
        for item in ("impact-scope", "policy-evidence", "rollback-bounds"):
            confirmed = confirm(client, initial, item)
            assert confirmed.status_code == 200, confirmed.text
        assert "APPROVE_WITH_CONDITIONS" in detail(client, request_id)["allowedActions"]

        login(client, "approver-1")
        assert "APPROVE_WITH_CONDITIONS" not in detail(client, request_id)["allowedActions"]
        replay = command(
            client,
            request_id,
            "decision",
            logged_in,
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Prior login's attestation does not transfer",
            key="session-replay",
        )
        assert replay.status_code == 409, replay.text

        handed = command(
            client,
            request_id,
            "handover",
            logged_in,
            assigneeRef="approver-2",
            reason="Independent change of reviewer",
        )
        assert handed.status_code == 200, handed.text
        switched = detail(client, request_id)
        assert switched["reviewVersion"] == logged_in["reviewVersion"] + 1
        assert "APPROVE_WITH_CONDITIONS" not in switched["allowedActions"]
        login(client, "approver-2")
        later = detail(client, request_id)
        reviewed = command(
            client,
            request_id,
            "decision",
            logged_in,
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Prior review version does not transfer",
            key="handover-replay",
        )
        assert reviewed.status_code == 409, reviewed.text
        assert all(not entry["confirmed"] for entry in later["checklist"]["items"])
        assert recorded_rows(path, "approvals_v2")["approvals_v2"] == []
        revoke_sessions(path, "approver-2")
        revoked = confirm(client, later, "impact-scope")
        assert revoked.status_code == 401, revoked.text


def test_defer_reopen_and_author_cancel_move_review_version(tmp_path):
    path = tmp_path / "review-transitions.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        before = effect_rows(path)
        login(client, "approver-1")
        current = detail(client, request_id)
        deferred = command(
            client,
            request_id,
            "decision",
            review_binding(current),
            action="DEFER",
            reason="A reasonable follow-up is needed",
        )
        assert deferred.status_code == 200, deferred.text
        paused = detail(client, request_id)
        assert paused["state"] == "DEFERRED"
        assert paused["reviewVersion"] == current["reviewVersion"] + 1

        opened = command(
            client,
            request_id,
            "reopen",
            review_binding(paused),
            reason="The review can resume",
        )
        assert opened.status_code == 200, opened.text
        reopened = detail(client, request_id)
        assert reopened["state"] == "REVIEW_PENDING"
        assert reopened["reviewVersion"] == paused["reviewVersion"] + 1

        login(client, "engineer-1")
        canceled = command(
            client,
            request_id,
            "cancel",
            review_binding(reopened),
            reason="Author withdrew the scope",
        )
        assert canceled.status_code == 200, canceled.text
        withdrawn = detail(client, request_id)
        assert withdrawn["state"] == "CANCELED"
        assert withdrawn["reviewVersion"] == reopened["reviewVersion"] + 1
        login(client, "approver-1")
        forbidden = command(
            client,
            request_id,
            "reopen",
            review_binding(withdrawn),
            reason="Terminal author cancellation cannot be reopened",
            key="reopen-canceled",
        )
        assert forbidden.status_code == 409, forbidden.text
    assert effect_rows(path) == before
