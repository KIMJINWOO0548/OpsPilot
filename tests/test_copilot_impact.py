import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest
from opspilot_x.auth import revoke_sessions
from opspilot_x.eie import load_seed
from opspilot_x.evidence_store import initialize_evidence

from conftest import login
from copilot_fixtures import (
    EFFECTIVE,
    FIXTURE_OPERATIONS,
    KNOWN,
    NOW,
    REQUESTS,
    change_spec,
    copilot_client,
    dry_run,
    effect_rows,
    recorded_rows,
    register,
)

CONFIG_TARGET = FIXTURE_OPERATIONS["CONFIG"][1]
BEFORE = "2026-11-01T00:00:00Z"


def timestamp(value):
    return datetime.fromisoformat(value).isoformat(timespec="microseconds")


def insert_job(
    db,
    ref,
    *,
    roles=("engineer", "approver"),
    recorded_at=BEFORE,
    valid_to=None,
    source_ref=CONFIG_TARGET,
):
    roles_json = json.dumps(list(roles))
    start = timestamp(BEFORE)
    end = timestamp(valid_to) if valid_to is not None else None
    recorded = timestamp(recorded_at)
    db.execute(
        """
        INSERT INTO v2_mock_nodes(tenant, team, ref, asset_id, unit, operation_id,
            value_json, critical, roles, revision, valid_from, valid_to, recorded_at)
        VALUES('demo', 'team_a', ?, 'A-103', 'jobs', NULL, '{}', 0, ?, 1, ?, ?, ?)
        """,
        (ref, roles_json, start, end, recorded),
    )
    db.execute(
        """
        INSERT INTO v2_mock_edges(tenant, team, source_ref, target_ref, roles,
            revision, valid_from, valid_to, recorded_at)
        VALUES('demo', 'team_a', ?, ?, ?, 1, ?, ?, ?)
        """,
        (source_ref, ref, roles_json, start, end, recorded),
    )


def impact_count(result, unit):
    return next(count for count in result["counts"] if count["unit"] == unit)


def diff_entry(result, target):
    return next(entry for entry in result["diff"] if entry["targetRef"] == target)


def test_registered_changes_count_without_target_writes(tmp_path):
    """DR-01 checks all units and real v1 and fixture row contents stay intact."""
    path = tmp_path / "dry-run.sqlite3"
    with copilot_client(path) as client:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """
                INSERT INTO v2_mock_edges(tenant, team, source_ref, target_ref, roles,
                    revision, valid_from, valid_to, recorded_at)
                SELECT tenant, team, target_ref, source_ref, roles,
                    revision, valid_from, valid_to, recorded_at
                FROM v2_mock_edges WHERE source_ref = ?
                """,
                (CONFIG_TARGET,),
            )
        before = effect_rows(path)
        settings = register(client)
        config = dry_run(client, settings["id"])
        assert dry_run(client, settings["id"]) == config
        assert impact_count(config, "settings")["value"] == 1
        assert impact_count(config, "jobs")["value"] == 2
        assert impact_count(config, "settings")["estimateKind"] == "EXACT_IN_SNAPSHOT"
        assert diff_entry(config, CONFIG_TARGET)["before"] == {"minutes": 30}
        assert diff_entry(config, CONFIG_TARGET)["after"] == {"minutes": 20}
        projected_setting = register(
            client,
            change_spec(effectiveAt=(NOW + timedelta(hours=1)).isoformat()),
            key="project-settings",
        )
        projected = dry_run(client, projected_setting["id"])
        assert impact_count(projected, "jobs")["value"] == 2
        assert impact_count(projected, "jobs")["estimateKind"] == "ESTIMATE"
        assert impact_count(projected, "settings")["estimateKind"] == "EXACT_IN_SNAPSHOT"
        changed_setting = register(
            client, change_spec(params={"minutes": 35}), key="simulate-conflict"
        )
        forecast = dry_run(client, changed_setting["id"])
        assert any(
            finding["classification"] == "SIMULATED"
            and finding["baselineState"] == "SUPPORTED"
            and finding["state"] == "CONFLICT"
            for finding in forecast["scenarioFindings"]
        )
        unchanged_policy = client.get(
            f"{REQUESTS}/{changed_setting['id']}/comparison",
            params={"knownAsOf": KNOWN},
        )
        assert unchanged_policy.status_code == 200, unchanged_policy.text
        assert unchanged_policy.json()["items"][0]["after"]["state"] == "SUPPORTED"

        sql_request = register(client, change_spec("SQL"), key="register-sql")
        sql = dry_run(client, sql_request["id"])
        assert impact_count(sql, "rows")["value"] == 1
        sql_change = diff_entry(sql, FIXTURE_OPERATIONS["SQL"][1])
        assert sql_change["before"] == {"tier": "standard"}
        assert sql_change["after"] == {"tier": "enhanced"}

        permission_request = register(client, change_spec("PERMISSION"), key="register-permission")
        permission = dry_run(client, permission_request["id"])
        assert impact_count(permission, "permissions")["value"] == 1
        permission_change = diff_entry(permission, FIXTURE_OPERATIONS["PERMISSION"][1])
        assert permission_change["before"]["allowed"] is False
        assert permission_change["after"]["allowed"] is True
        for result in (config, sql, permission):
            assert result["coverage"] == "COMPLETE"
            assert result["scenarioFindings"]
    assert effect_rows(path) == before


def test_temporal_replay_excludes_late_records(tmp_path):
    """DR-02 pins inclusive system checkpoints and exclusive effective end boundaries."""
    path = tmp_path / "bitemporal.sqlite3"
    with copilot_client(path) as client:
        saved = register(client)
        baseline = dry_run(client, saved["id"])
        with closing(sqlite3.connect(path)) as db, db:
            insert_job(db, "at-system-cutoff", recorded_at=KNOWN)
            insert_job(db, "late-correction", recorded_at="2026-11-25T12:00:01Z")
            insert_job(db, "expired-in-effective-time", valid_to=EFFECTIVE)
            for event, recorded in (
                ("eligible-at-cutoff", KNOWN),
                ("late-history", "2026-11-25T12:00:01Z"),
            ):
                db.execute(
                    """
                    INSERT INTO v2_mock_history(tenant, team, event_id, ref, operation_id,
                        outcome, roles, occurred_at, recorded_at)
                    VALUES('demo', 'team_a', ?, ?, 'set_alert_interval', 'FAILURE',
                        '["engineer","approver"]', ?, ?)
                    """,
                    (event, CONFIG_TARGET, timestamp(BEFORE), timestamp(recorded)),
                )
        report = dry_run(client, saved["id"], key="current-known-cutoff")
        assert impact_count(report, "jobs")["value"] == impact_count(baseline, "jobs")["value"] + 1
        assert report["history"]["matchedCount"] == baseline["history"]["matchedCount"] + 1
        assert report["history"]["failed"] == baseline["history"]["failed"] + 1

        historical = register(
            client,
            change_spec(effectiveAt="2026-10-02T03:00:00Z", knownAsOf="2026-10-02T03:00:00Z"),
            key="register-historical",
        )
        response = client.get(
            f"{REQUESTS}/{historical['id']}/comparison",
            params={"knownAsOf": "2026-10-04T03:00:00Z"},
        )
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert item["before"]["state"] == "STALE"
        assert item["after"]["state"] == "SUPPORTED"
        assert item["before"]["effective_at"] == item["after"]["effective_at"]
        assert item["after"]["citations"][0]["evidence_id"] == "SOP-A103-v2"
        assert (
            client.get(
                f"{REQUESTS}/{historical['id']}/comparison",
                params={"knownAsOf": (NOW + timedelta(seconds=1)).isoformat()},
            ).status_code
            == 422
        )


def test_hidden_inventory_does_not_change_output_or_digest(tmp_path):
    """DR-03 hidden and nonexistent branches produce the same authorized result."""
    path = tmp_path / "acl-projection.sqlite3"
    with copilot_client(path) as client:
        with closing(sqlite3.connect(path)) as db, db:
            insert_job(db, "invisible-middle", roles=("approver",))
            insert_job(db, "visible-after-invisible", source_ref="invisible-middle")
            db.execute(
                "DELETE FROM v2_mock_edges WHERE target_ref = ?",
                ("invisible-middle",),
            )
        saved = register(client)
        baseline = dry_run(client, saved["id"])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """
                INSERT INTO v2_mock_edges(tenant, team, source_ref, target_ref, roles,
                    revision, valid_from, valid_to, recorded_at)
                VALUES('demo', 'team_a', ?, 'invisible-middle', '["approver"]',
                    1, ?, NULL, ?)
                """,
                (CONFIG_TARGET, timestamp(BEFORE), timestamp(BEFORE)),
            )
            db.execute(
                """
                INSERT INTO v2_mock_history(tenant, team, event_id, ref, operation_id,
                    outcome, roles, occurred_at, recorded_at)
                VALUES('demo','team_a','invisible-history',?,'set_alert_interval','FAILURE',
                    '["approver"]',?,?)
                """,
                (CONFIG_TARGET, timestamp(BEFORE), timestamp(BEFORE)),
            )
        sop = next(row for row in load_seed() if row.evidence_id == "SOP-A103-v2")
        initialize_evidence(
            path,
            [
                sop.model_copy(
                    update={
                        "evidence_id": "invisible-evidence",
                        "readable_roles": ["approver"],
                        "value": "manual_inspection",
                        "supersedes": [sop.evidence_id],
                    }
                )
            ],
        )
        comparison = dry_run(client, saved["id"], key="hidden-projection")
        assert comparison["simulationId"] != baseline["simulationId"]
        for key in (
            "counts",
            "diff",
            "history",
            "scenarioFindings",
            "coverage",
            "simulationDigest",
        ):
            assert comparison[key] == baseline[key], key
        assert "invisible" not in json.dumps(comparison)


def test_budget_returns_hold_with_unknown_count(tmp_path):
    from opspilot_x.copilot.types import ImpactLimits

    path = tmp_path / "bounded.sqlite3"
    with copilot_client(path, copilot_limits=ImpactLimits(maxNodes=2)) as client:
        saved = register(client)
        result = dry_run(client, saved["id"])
        assert result["coverage"] in {"PARTIAL", "UNKNOWN"}
        assert impact_count(result, "jobs")["value"] is None
        assert impact_count(result, "jobs")["estimateKind"] == "UNKNOWN"
        detail = client.get(f"{REQUESTS}/{saved['id']}").json()
        assert "APPROVE" not in detail["allowedActions"]


@pytest.mark.parametrize("change", ("revoke-session", "advance-target-revision"))
def test_recalculation_does_not_publish_after_revocation_or_revision_change(
    tmp_path, monkeypatch, change
):
    from opspilot_x.copilot import api

    path = tmp_path / "snapshot-race.sqlite3"
    compute = api.compute_dry_run
    with copilot_client(path) as client:
        saved = register(client)

        def changed_snapshot(*args, **kwargs):
            if change == "revoke-session":
                revoke_sessions(path, "engineer-1")
            else:
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(
                        "UPDATE v2_mock_nodes SET revision=revision+1 WHERE ref=?",
                        (CONFIG_TARGET,),
                    )
            return compute(*args, **kwargs)

        monkeypatch.setattr(api, "compute_dry_run", changed_snapshot)
        response = client.post(
            f"{REQUESTS}/{saved['id']}/dry-runs",
            json={"requestRevision": 1},
            headers={"Idempotency-Key": "raced-dry-run"},
        )
        assert response.status_code == (401 if change == "revoke-session" else 409), response.text
        assert recorded_rows(path, "dry_runs_v2") == {"dry_runs_v2": []}


def test_reader_with_different_projection_must_refresh(tmp_path):
    path = tmp_path / "review-projection.sqlite3"
    with copilot_client(path) as client:
        saved = register(client)
        result = dry_run(client, saved["id"])
        pin = next(pin for finding in result["scenarioFindings"] for pin in finding["pins"])
        pin_path = f"{REQUESTS}/{saved['id']}/sources/{pin['pinId']}"
        visible = client.get(pin_path)
        assert visible.status_code == 200, visible.text
        assert visible.json()["evidenceId"] == pin["evidenceId"]
        assert visible.json()["text"]

        with closing(sqlite3.connect(path)) as db, db:
            insert_job(db, "approver-only-dependency", roles=("approver",))
        login(client, "approver-1")
        guarded = client.get(f"{REQUESTS}/{saved['id']}")
        assert guarded.status_code == 200, guarded.text
        assert guarded.json()["dryRun"] is None
        assert "REVIEW_REFRESH_REQUIRED" in guarded.json()["reasonCodes"]
        assert client.get(pin_path).status_code == 404


def test_current_acl_applies_to_historical_inventory(tmp_path):
    path = tmp_path / "historical-revocation.sqlite3"
    with copilot_client(path) as client:
        saved = register(client)
        original = dry_run(client, saved["id"])
        assert impact_count(original, "jobs")["value"] == 2
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """
                INSERT INTO v2_mock_nodes(tenant, team, ref, asset_id, unit, operation_id,
                    value_json, critical, roles, revision, valid_from, valid_to, recorded_at)
                SELECT tenant, team, ref, asset_id, unit, operation_id, value_json,
                    critical, '["approver"]', revision + 1, valid_from, valid_to, ?
                FROM v2_mock_nodes WHERE ref = 'job-monitor' AND revision = 1
                """,
                (timestamp("2026-11-25T12:00:30Z"),),
            )
        guarded = client.get(f"{REQUESTS}/{saved['id']}").json()
        assert guarded["dryRun"] is None
        refreshed = dry_run(client, saved["id"], key="after-grant-revocation")
        assert all(count["unit"] != "jobs" for count in refreshed["counts"])
        assert "job-monitor" not in json.dumps(refreshed)


def test_invalid_saved_impact_requires_refresh_instead_of_replaying(tmp_path):
    path = tmp_path / "corrupted-projection.sqlite3"
    with copilot_client(path) as client:
        saved = register(client)
        result = dry_run(client, saved["id"])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE dry_runs_v2 SET result_json='{}' WHERE id=?",
                (result["simulationId"],),
            )

        response = client.get(f"{REQUESTS}/{saved['id']}")
        assert response.status_code == 200, response.text
        assert response.json()["dryRun"] is None
        assert response.json()["reviewGate"] == "HOLD"
        assert response.json()["reasonCodes"] == ["REVIEW_REFRESH_REQUIRED"]
        replay = client.post(
            f"{REQUESTS}/{saved['id']}/dry-runs",
            json={"requestRevision": 1},
            headers={"Idempotency-Key": "calculate-copilot-test"},
        )
        assert replay.status_code == 409, replay.text
        refreshed = dry_run(client, saved["id"], key="refreshed-projection")
        assert refreshed["simulationDigest"] == result["simulationDigest"]
        changed_expiry = dict(refreshed, validUntil=(NOW + timedelta(days=1)).isoformat())
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE dry_runs_v2 SET result_json=? WHERE id=?",
                (json.dumps(changed_expiry), refreshed["simulationId"]),
            )
        assert client.get(f"{REQUESTS}/{saved['id']}").json()["dryRun"] is None
