"""Final rollback conditions must match the independent reviewer's confirmation."""

import sqlite3
from contextlib import closing

from opspilot_x.copilot.review import initialize_review

from conftest import login
from copilot_fixtures import copilot_client, effect_rows, recorded_rows
from test_copilot_review import (
    CONDITIONS,
    command,
    confirm,
    detail,
    requested_review,
    review_binding,
)


def confirm_bounds(client, request, conditions, *, key):
    return command(
        client,
        request["id"],
        "checklist",
        review_binding(request),
        key=key,
        checklistDefinitionId=request["checklist"]["definitionId"],
        itemId="rollback-bounds",
        conditions=conditions,
    )


def test_changed_bounds_require_a_new_confirmation_not_a_new_review(tmp_path):
    path = tmp_path / "bounds.sqlite3"
    with copilot_client(path, phase=3) as client:
        request_id = requested_review(client, "PERMISSION")
        login(client, "approver-1")
        current = detail(client, request_id)
        binding = review_binding(current)
        for item in ("impact-scope", "policy-evidence", "rollback-bounds"):
            assert confirm(client, current, item).status_code == 200
        before = effect_rows(path)
        changed = {
            **CONDITIONS,
            "activeTtlSeconds": 30,
            "observationWindowSeconds": 10,
            "errorThresholdBps": None,
        }

        def decide(conditions, key):
            return command(
                client,
                request_id,
                "decision",
                binding,
                action="APPROVE_WITH_CONDITIONS",
                conditions=conditions,
                key=key,
            )

        blocked = decide(changed, "unreviewed-ttl")
        assert blocked.status_code == 409, blocked.text
        assert "ROLLBACK_CONFIRMATION_REQUIRED" in blocked.text
        assert recorded_rows(path, "approvals_v2")["approvals_v2"] == []
        assert detail(client, request_id)["checklist"]["confirmedConditions"] == CONDITIONS
        assert confirm_bounds(client, current, changed, key="second").status_code == 200
        # A different tab cannot silently restore the previously checked defaults.
        assert decide(CONDITIONS, "stale-tab").status_code == 409
        assert confirm(client, current, "rollback-bounds").status_code == 200
        latest = detail(client, request_id)
        assert latest["reviewVersion"] == binding["reviewVersion"]
        assert latest["checklist"]["confirmedConditions"] == changed
        assert all(item["confirmed"] for item in latest["checklist"]["items"])
        assert confirm_bounds(client, current, CONDITIONS, key="second").status_code == 409
        approved = decide(changed, "final")
        assert approved.status_code == 200, approved.text
        assert approved.json()["approval"]["conditions"] == changed
        assert len(recorded_rows(path, "approvals_v2")["approvals_v2"]) == 1
        assert effect_rows(path) == before


def test_conditions_are_scoped_to_the_rollback_item_and_live_session(tmp_path):
    path = tmp_path / "access.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client, "PERMISSION")
        current = detail(client, request_id)
        custom = {"conflictThreshold": None}
        forbidden = confirm_bounds(client, current, custom, key="author")
        assert forbidden.status_code == 403
        login(client, "approver-1")
        wrong_item = command(
            client,
            request_id,
            "checklist",
            review_binding(current),
            checklistDefinitionId=current["checklist"]["definitionId"],
            itemId="impact-scope",
            conditions=custom,
            key="wrong-scope",
        )
        assert wrong_item.status_code == 422
        invalid = confirm_bounds(client, current, {"activeTtlSeconds": 30}, key="short")
        assert invalid.status_code == 422
        response = confirm_bounds(client, current, custom, key="approver")
        assert response.status_code == 200, response.text
        assert response.json()["checklist"]["confirmedConditions"] == {**CONDITIONS, **custom}
        login(client, "engineer-1")
        assert detail(client, request_id)["checklist"]["confirmedConditions"] is None
        login(client, "approver-1")
        assert detail(client, request_id)["checklist"]["confirmedConditions"] is None


def test_legacy_or_unreadable_confirmation_cannot_unlock_approval(tmp_path):
    path = tmp_path / "old-confirmations.sqlite3"
    with copilot_client(path, phase=2) as client:
        request_id = requested_review(client, "PERMISSION")
        login(client, "approver-1")
        current = detail(client, request_id)
        for item in ("impact-scope", "policy-evidence", "rollback-bounds"):
            assert confirm(client, current, item).status_code == 200
        with closing(sqlite3.connect(path)) as db:
            db.execute("ALTER TABLE review_attestations_v2 DROP COLUMN conditions_json")
            initialize_review(db)
            initialize_review(db)
        for raw in (None, "malformed", "{}", '{"activeTtlSeconds": 0}'):
            with closing(sqlite3.connect(path)) as db, db:
                db.execute(
                    "UPDATE review_attestations_v2 SET conditions_json=? "
                    "WHERE item_id='rollback-bounds'",
                    (raw,),
                )
            after = detail(client, request_id)
            assert after["checklist"]["confirmedConditions"] is None
            assert after["reviewGate"] == "CHECKLIST_REQUIRED"
            assert "APPROVE_WITH_CONDITIONS" not in after["allowedActions"]
        assert confirm_bounds(client, current, CONDITIONS, key="renew").status_code == 200
        assert detail(client, request_id)["reviewGate"] == "READY"
