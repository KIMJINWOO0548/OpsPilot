"""Verify the read-only projection, decision gates, and incomplete graph handling."""

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest
from opspilot_x.copilot import impact
from opspilot_x.copilot.store import request_clocks, request_spec
from opspilot_x.copilot.types import ImpactLimits
from opspilot_x.schema import Actor

from conftest import login
from copilot_fixtures import (
    EFFECTIVE,
    NOW,
    change_spec,
    copilot_client,
    dry_run,
    recorded_rows,
    register,
)
from test_copilot_impact import CONFIG_TARGET, insert_job
from test_copilot_review import CONDITIONS, command, detail, requested_review, review_binding


def test_trace_projects_one_shortest_authorized_path_and_never_enters_the_digest(tmp_path):
    path = tmp_path / "paths.sqlite3"
    with copilot_client(path, phase=2) as client:
        with closing(sqlite3.connect(path)) as db, db:
            # The seed already has a cycle through monitor and notify. Add a tied path.
            insert_job(db, "job-alpha")
            db.execute(
                """INSERT INTO v2_mock_edges
                   SELECT tenant, team, 'job-alpha', target_ref, roles, revision,
                          valid_from, valid_to, recorded_at
                   FROM v2_mock_edges WHERE target_ref='job-notify'"""
            )
            insert_job(db, "private", roles=("approver",))
            insert_job(db, "behind-private", source_ref="private")
            insert_job(db, "expired", valid_to=EFFECTIVE)
            insert_job(db, "future", recorded_at="2026-11-26T00:00:00Z")
            db.execute("UPDATE v2_mock_nodes SET critical=1 WHERE ref IN ('private','future')")
        request_id = register(client)["id"]
        original = dry_run(client, request_id)
        review = detail(client, request_id)
        assert "impactTrace" not in original and review["dryRun"] == original
        assert review["riskAssessment"]["riskLevel"] == "Medium"
        assert review.get("impactTrace") == [
            {"ref": ref, "unit": unit, "depth": depth, "parentRef": parent, "critical": False}
            for ref, unit, depth, parent in [
                (CONFIG_TARGET, "settings", 0, None),
                ("job-alpha", "jobs", 1, CONFIG_TARGET),
                ("job-monitor", "jobs", 1, CONFIG_TARGET),
                ("job-notify", "jobs", 2, "job-alpha"),
            ]
        ]
        login(client, "approver-1")
        detached = detail(client, request_id)
        assert detached["dryRun"] is None and detached["impactTrace"] is None
        assert "REVIEW_REFRESH_REQUIRED" in detached["reasonCodes"]


def test_critical_indirect_dependency_requires_confirmation_but_cannot_override_hold(tmp_path):
    path = tmp_path / "critical.sqlite3"
    with copilot_client(path, phase=2) as client:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE v2_mock_nodes SET critical=1 WHERE ref='job-notify'")
        request_id = requested_review(client)
        conflict = register(client, change_spec(params={"minutes": 35}), key="conflict")
        dry_run(client, conflict["id"], key="simulate-conflict")
        login(client, "approver-1")
        review = detail(client, request_id)
        assert review["reviewGate"] == "CHECKLIST_REQUIRED"
        risk = review["riskAssessment"]
        assert risk["riskLevel"] == "High" and risk["recommendation"] == "APPROVE_WITH_CONDITIONS"
        assert "CRITICAL_ASSET" not in review["reasonCodes"]
        reason = risk["keyEvidence"][0]
        assert reason["reasonCode"] == "CRITICAL_DEPENDENCY" and reason["pin"] is None
        assert review["impactTrace"][-1] == {
            "ref": "job-notify",
            "unit": "jobs",
            "critical": True,
            "depth": 2,
            "parentRef": "job-monitor",
        }
        blocked = command(
            client,
            request_id,
            "decision",
            review_binding(review),
            action="APPROVE_WITH_CONDITIONS",
            conditions=CONDITIONS,
        )
        assert blocked.status_code == 409, blocked.text
        held = detail(client, conflict["id"])
        assert held["reviewGate"] == "HOLD" and "CHECKLIST" not in held["allowedActions"]
        assert held["riskAssessment"]["keyEvidence"][0]["reasonCode"] == "SIMULATED_POLICY_CONFLICT"


@pytest.mark.parametrize(
    ("kind", "params"),
    [
        ("CONFIG", {"minutes": 30}),
        ("SQL", {"tier": "standard"}),
        ("PERMISSION", {"roleRef": "fixture-reader", "allowed": False}),
    ],
)
def test_no_change_blocks_direct_approval_without_disabling_defer_or_reject(tmp_path, kind, params):
    path = tmp_path / "unchanged.sqlite3"
    with copilot_client(path, phase=3) as client:
        request_id = register(client, change_spec(kind, params=params))["id"]
        simulation = dry_run(client, request_id)
        assert all(count["value"] == 0 for count in simulation["counts"])
        login(client, "approver-1")
        review = detail(client, request_id)
        assert review["reviewGate"] == "HOLD"
        assert review["impactTrace"] == []
        assert review["riskAssessment"]["keyEvidence"][0]["reasonCode"] == "NO_CHANGE"
        assert {"DEFER", "REJECT"} <= set(review["allowedActions"])
        assert not {"APPROVE", "APPROVE_WITH_CONDITIONS", "CHECKLIST"} & set(
            review["allowedActions"]
        )
        for action in ("APPROVE", "APPROVE_WITH_CONDITIONS"):
            denied = command(
                client,
                request_id,
                "decision",
                review_binding(review),
                key=action,
                action=action,
                conditions=CONDITIONS if action == "APPROVE_WITH_CONDITIONS" else None,
            )
            assert denied.status_code == 409, denied.text
        assert recorded_rows(path, "approvals_v2")["approvals_v2"] == []


def test_integer_is_not_a_verified_false_permission(tmp_path):
    path = tmp_path / "unknown.sqlite3"
    with copilot_client(path, phase=2) as client:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """UPDATE v2_mock_nodes SET value_json='{"roleRef":"fixture-reader","allowed":0}'
                   WHERE ref='fixture-role-read'"""
            )
        spec = change_spec("PERMISSION", params={"roleRef": "fixture-reader", "allowed": False})
        request_id = register(client, spec)["id"]
        simulation = dry_run(client, request_id)
        assert simulation["coverage"] == "UNKNOWN" and not simulation["diff"]
        review = detail(client, request_id)
        assert review["reviewGate"] == "HOLD" and "NO_CHANGE" not in review["reasonCodes"]
        assert "impactTrace" in review and review["impactTrace"] is None


def test_missing_vertex_and_tighter_replay_limits_never_publish_an_incomplete_path(
    tmp_path, engineer
):
    path = tmp_path / "bounded.sqlite3"
    limits = ImpactLimits()
    with copilot_client(path, phase=2) as client:
        request_id = register(client)["id"]
        with closing(sqlite3.connect(path)) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM change_requests_v2 WHERE id=?", (request_id,)
            ).fetchone()
            spec = request_spec(row)
            snapshot = impact.load_impact_snapshot(
                db, Actor(**engineer), spec, request_clocks(row), limits
            )
        broken = replace(snapshot, nodes=tuple(n for n in snapshot.nodes if n.ref != "job-monitor"))
        inputs = dict(request_id=request_id, request_revision=1, now=NOW)
        partial = impact.compute_dry_run(broken, spec, limits, **inputs)
        assert partial.coverage == "PARTIAL"
        assert all(count.value is None for count in partial.counts)
        assert impact.impact_trace(broken, partial, limits) is None
        complete = impact.compute_dry_run(snapshot, spec, limits, **inputs)
        assert complete.coverage == "COMPLETE"
        for reduced in (
            ImpactLimits(maxDepth=1),
            ImpactLimits(maxEdges=2),
            ImpactLimits(maxNodes=2),
        ):
            assert impact.impact_trace(snapshot, complete, reduced) is None
        complete.counts[0].value = 0
        assert impact.impact_trace(snapshot, complete, limits) is None
