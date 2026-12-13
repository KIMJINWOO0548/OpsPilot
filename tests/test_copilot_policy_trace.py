"""Follow policy time and independent approval through the authenticated v2 API."""

import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest
from opspilot_x.eie import load_seed
from opspilot_x.evidence_store import initialize_evidence

from conftest import login
from copilot_fixtures import EFFECTIVE, NOW, REQUESTS, copilot_client, recorded_rows
from test_copilot_review import CONDITIONS, command, detail, requested_review, review_binding

BASE = "SOP-A103-v2"
AT_REQUEST = datetime.fromisoformat(EFFECTIVE)


def rule(name, instruction, **changes):
    base = next(item for item in load_seed() if item.evidence_id == BASE)
    text = f"{name} requires {instruction}."
    return base.model_copy(
        update={
            "evidence_id": name,
            "source_id": name,
            "source_version": "1",
            "locator": f"{name}#1",
            "value": instruction,
            "text": text,
            "checksum": hashlib.sha256(text.encode()).hexdigest(),
            "recorded_at": AT_REQUEST,
            "supersedes": [],
            **changes,
        }
    )


@pytest.mark.parametrize("cycle", [False, True], ids=["contradiction", "cycle"])
def test_unchanged_conflict_holds_without_claiming_policy_changed(tmp_path, cycle):
    path = tmp_path / "conflict.sqlite3"
    with copilot_client(path, phase=2) as client:
        rules = [rule("rule-a", "manual_inspection", supersedes=["rule-b"] if cycle else [])]
        if cycle:
            # An unrelated, consistent SOP survives even if both cyclic rules are discarded.
            # Agreement on the instruction does not establish replacement order.
            rules.append(rule("rule-b", "manual_inspection", supersedes=["rule-a"]))
        initialize_evidence(path, rules)
        request_id = requested_review(client)
        login(client, "approver-1")
        review = detail(client, request_id)
        assert review["reviewGate"] == "HOLD"
        assert "EIE_CONFLICT" in review["reasonCodes"]
        assert "CURRENT_EVIDENCE_CHANGED" not in review["reasonCodes"]
        assert review["riskAssessment"]["recommendation"] == "HOLD"
        citations = [
            reason["pin"]["evidenceId"]
            for reason in review["riskAssessment"]["keyEvidence"]
            if reason["reasonCode"] == "EIE_CONFLICT"
        ]
        assert set(citations) == ({"rule-a", "rule-b"} if cycle else {BASE, "rule-a"})
        assert not {"APPROVE", "APPROVE_WITH_CONDITIONS", "CHECKLIST"} & set(
            review["allowedActions"]
        )

        for point in review["policyTrace"].values():
            assert point["state"] == "CONFLICT"
            assert point["action"] is None
            assert point["reasonCode"] == ("PRECEDENCE_CYCLE" if cycle else "CONTRADICTORY_ACTIONS")
            members = {pin["evidenceId"] for pin in point["pins"] if pin["cycleMember"]}
            assert members == ({"rule-a", "rule-b"} if cycle else set())
        pins = {pin["evidenceId"]: pin for pin in review["policyTrace"]["current"]["pins"]}
        for evidence in rules:
            pin = pins[evidence.evidence_id]
            response = client.get(f"{REQUESTS}/{request_id}/sources/{pin['pinId']}")
            assert response.status_code == 200
            assert response.json()["text"] == evidence.text

        blocked = command(
            client,
            request_id,
            "decision",
            review_binding(review),
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Attempt direct approval despite the conflict",
        )
        assert blocked.status_code == 409, blocked.text
        assert recorded_rows(path, "approvals_v2")["approvals_v2"] == []


def test_late_correction_and_new_effective_rule_have_distinct_authorized_sources(tmp_path):
    path = tmp_path / "trace.sqlite3"
    recorded = NOW - timedelta(seconds=30)
    with copilot_client(path, phase=3) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        original = detail(client, request_id)
        assert "APPROVE_WITH_CONDITIONS" in original["allowedActions"]
        correction = rule(
            "correction",
            "manual_inspection",
            recorded_at=recorded,
            valid_from=AT_REQUEST,
            valid_to=NOW,
            supersedes=[BASE],
        )
        new_rule = rule(
            "new-rule",
            "replace_filter",
            recorded_at=recorded,
            valid_from=NOW,
            supersedes=[BASE, "correction"],
        )
        initialize_evidence(path, [correction, new_rule])
        review = detail(client, request_id)
        assert review["dryRun"] == original["dryRun"]
        assert "CURRENT_EVIDENCE_CHANGED" in review["reasonCodes"]
        assert review["reviewGate"] == "HOLD"
        trace = review["policyTrace"]
        for stage, effective, known, evidence_id, action in [
            ("requested", AT_REQUEST, AT_REQUEST, BASE, "sensor_diagnostic_first"),
            ("reobserved", AT_REQUEST, NOW, "correction", "manual_inspection"),
            ("current", NOW, NOW, "new-rule", "replace_filter"),
        ]:
            point = trace[stage]
            assert datetime.fromisoformat(point["effectiveAt"]) == effective
            assert datetime.fromisoformat(point["knownAsOf"]) == known
            assert point["state"] == "SUPPORTED" and point["reasonCode"] == "CONSISTENT"
            assert point["action"] == action
            (pin,) = point["pins"]
            assert pin["evidenceId"] == evidence_id and pin["instruction"] == action
            assert not pin["cycleMember"]

        pin = trace["reobserved"]["pins"][0]
        assert datetime.fromisoformat(pin["recordedAt"]) == recorded
        assert datetime.fromisoformat(pin["validFrom"]) == AT_REQUEST
        assert datetime.fromisoformat(pin["validTo"]) == NOW
        assert trace["current"]["pins"][0]["validTo"] is None
        url = f"{REQUESTS}/{request_id}/sources/{pin['pinId']}"
        source = client.get(url)
        assert source.status_code == 200
        assert source.json()["text"] == correction.text
        assert source.json()["checksum"] == pin["checksum"] == correction.checksum
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "DELETE FROM evidence_acl WHERE evidence_id='correction' AND role='approver'"
            )
        assert client.get(url).status_code == 404
        refreshed = detail(client, request_id)
        assert refreshed["policyTrace"]["reobserved"]["pins"] == trace["requested"]["pins"]


def test_hidden_future_and_incident_relations_cannot_displace_authorized_policy(tmp_path):
    path = tmp_path / "scope.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client)
        login(client, "approver-1")
        original = detail(client, request_id)
        records = [
            rule("hidden", "manual_inspection", readable_roles=["viewer"], supersedes=[BASE]),
            rule(
                "future",
                "replace_filter",
                recorded_at=NOW + timedelta(seconds=1),
                supersedes=[BASE],
            ),
            rule(
                "note",
                "manual_inspection",
                authority="incident_note",
                recorded_at=NOW,
                supersedes=[BASE],
            ),
        ]
        initialize_evidence(path, records)
        review = detail(client, request_id)
        assert review["reviewGate"] == "READY"
        assert review["policyTrace"] == original["policyTrace"]
        assert review["riskAssessment"] == original["riskAssessment"]
        assert review["allowedActions"] == original["allowedActions"]
        approved = command(
            client,
            request_id,
            "decision",
            review_binding(original),
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
            reason="Independent review of the original authorized instructions",
        )
        assert approved.status_code == 200, approved.text


def test_policy_upgrade_blocks_first_effect_but_preserves_completed_receipts(tmp_path, monkeypatch):
    from opspilot_x.copilot import review

    from test_copilot_receipts import retry_report
    from test_copilot_worker import EXECUTIONS, Clock, advance_worker, approve_change, start_change

    path = tmp_path / "policy-upgrade.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client)
        with monkeypatch.context() as upgrade:
            upgrade.setattr(review, "POLICY_VERSION", "next-review-policy")
            changed = detail(client, request_id)
            assert changed["approval"] == approval
            assert "POLICY_CHANGED" in changed["reasonCodes"]
            assert "START_EXECUTION" not in changed["allowedActions"]
            blocked = start_change(client, request_id, approval, key="stale-policy")
            assert blocked.status_code == 409
            assert recorded_rows(path, "executions_v2")["executions_v2"] == []

        # Repeat the upgrade with a previously committed effect and published documents.
        started = start_change(client, request_id, approval)
        assert started.status_code == 202
        execution_id = started.json()["executionId"]
        active = advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        receipt_id = next(item["id"] for item in active["receipts"] if item["kind"] == "APPLY")
        url = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        before = client.get(url)
        assert before.status_code == 200
        pdf = retry_report(client, path, clock, execution_id, receipt_id)
        monkeypatch.setattr(review, "POLICY_VERSION", "next-review-policy")
        assert client.get(url).content == before.content
        assert client.get(url + "/pdf").content == pdf.content
