"""Closed-window evidence must distinguish EIE checks from service metrics."""

import json
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from opspilot_x.copilot import canary
from opspilot_x.copilot.canary import Observation, evaluate_canary
from opspilot_x.copilot.execution import initialize_execution
from opspilot_x.copilot.review import Conditions
from opspilot_x.copilot.worker import _monitor, record_observation, worker_tick

from copilot_fixtures import NOW, copilot_client
from test_copilot_receipts import retry_report
from test_copilot_worker import (
    EXECUTIONS,
    Clock,
    advance_worker,
    approve_change,
    execution,
    start_change,
)


def at(seconds):
    return NOW + timedelta(seconds=seconds)


def policy(**changes):
    return Conditions(
        activeTtlSeconds=60,
        observationWindowSeconds=1,
        observationTimeoutSeconds=12,
        minimumSamples=2,
        **changes,
    )


@pytest.mark.parametrize("outcome", ["OK", "ERROR"])
def test_fixture_traffic_cannot_prove_a_conflict_check(outcome):
    events = [Observation("fixture", str(i), outcome, at(0), at(1)) for i in range(2)]
    result = evaluate_canary(policy(errorThresholdBps=None), events, activated_at=NOW, now=at(12))
    assert result.trigger == "OBSERVATION_TIMEOUT"


def test_both_enabled_metrics_must_be_observed_by_deadline():
    events = [
        Observation("fixture", "one", "ERROR", at(1), at(1)),
        Observation("eie", "check", "SUPPORTED", at(1), at(1)),
    ]
    result = evaluate_canary(policy(), events, activated_at=NOW, now=at(12))
    assert result.reasons == ("OBSERVATION_TIMEOUT",)
    assert (result.qualifiedSamples, result.errors) == (1, 1)
    events = [Observation("fixture", str(i), "OK", at(0), at(1)) for i in range(2)]
    events.append(Observation("eie", "late", "SUPPORTED", at(12), at(12)))
    assert evaluate_canary(policy(), events, activated_at=NOW, now=at(13)).trigger == (
        "OBSERVATION_TIMEOUT"
    )
    events.append(Observation("eie", "on-time", "SUPPORTED", at(11), at(12)))
    assert evaluate_canary(policy(), events, activated_at=NOW, now=at(12)).trigger is None


def test_conflict_only_supported_check_avoids_timeout_and_is_frozen_in_ttl_receipt(tmp_path):
    path = tmp_path / "conflict-only.sqlite3"
    clock = Clock()
    conditions = policy(errorThresholdBps=None).model_dump()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client, conditions=conditions)
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        for second in [0.1, 0.2, 12]:
            clock.value = at(second)
            worker_tick(path, worker_id="observer", clock=clock)
        assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"
        clock.value = at(60)
        final = advance_worker(client, path, execution_id, clock, "ROLLED_BACK")
        receipt = next(item for item in final["receipts"] if item["kind"] == "ROLLBACK")
        endpoint = f"{EXECUTIONS}/{execution_id}/receipts/{receipt['id']}"
        trigger = client.get(endpoint).json()["trigger"]
        assert trigger["reasons"] == ["TTL_EXPIRED"]
        assert trigger["conditions"] == conditions
        assert trigger["qualifiedSamples"] == 0
        assert trigger["conflictObserved"] and not trigger["errorObserved"]
        assert trigger["windows"][0]["supported"] == 1
        assert trigger["closedWindows"] == 60
        clock.value = at(90)
        assert client.get(endpoint).json()["trigger"] == trigger


def test_preupgrade_rollback_intent_keeps_original_evidence_in_json_and_pdf(tmp_path):
    path = tmp_path / "historical.sqlite3"
    clock = Clock()
    conditions = policy(errorThresholdBps=None, conflictThreshold=None).model_dump()
    with copilot_client(path, phase=3, clock=clock) as client:
        request_id, approval = approve_change(client, conditions=conditions)
        execution_id = start_change(client, request_id, approval).json()["executionId"]
        advance_worker(client, path, execution_id, clock, "CANARY_ACTIVE")
        clock.value = at(60)
        legacy = {
            "reason": "TTL_EXPIRED",
            "reasons": ["TTL_EXPIRED"],
            "qualifiedSamples": 0,
            "errors": 0,
            "conflicts": 0,
        }
        # Resume a job written before observation windows were stored in the outbox.
        with closing(sqlite3.connect(path)) as db, db:
            db.row_factory = sqlite3.Row
            _monitor(db, clock())
            changed = db.execute(
                "UPDATE outbox_v2 SET trigger_json=? WHERE execution_id=? AND kind='ROLLBACK'",
                (json.dumps(legacy), execution_id),
            )
            assert changed.rowcount == 1
        final = advance_worker(client, path, execution_id, clock, "ROLLED_BACK")
        assert final["observation"] is None
        receipt = next(item for item in final["receipts"] if item["kind"] == "ROLLBACK")
        endpoint = f"{EXECUTIONS}/{execution_id}/receipts/{receipt['id']}"
        assert client.get(endpoint).json()["trigger"] == legacy
        pdf = retry_report(client, path, clock, execution_id, receipt["id"])
        assert pdf.content.startswith(b"%PDF-") and b"TTL_EXPIRED" in pdf.content
        assert b"Evaluated" not in pdf.content


def test_summary_retains_breach_windows_and_excludes_open_and_late_measurements():
    with closing(sqlite3.connect(":memory:")) as db:
        initialize_execution(db)
        for index in range(14):
            outcome = "ERROR" if index == 0 else "OK"
            for n in range(2):
                sample = Observation("fixture", f"{n}-{index}", outcome, at(index), at(index))
                assert record_observation(db, "run", sample)
        conflict = Observation("eie", "collision", "CONFLICT", at(1), at(2))
        assert record_observation(db, "run", conflict)
        assert not record_observation(db, "run", conflict)
        record_observation(db, "run", Observation("eie", "late", "CONFLICT", at(1), at(3)))
        db.execute("PRAGMA query_only=ON")
        data = canary.observation_summary(db, "run", policy(), NOW, at(13.5))
        assert data["reasons"] == ["CONFIRMED_CONFLICT", "ERROR_THRESHOLD"]
        assert data["closedWindows"] == 13
        assert data["omittedWindows"] == 3
        assert len(data["windows"]) == 10
        first, second = data["windows"][:2]
        assert first["errors"] == first["samples"] == 2
        assert first["errorExceeded"] and not first["conflictExceeded"]
        assert first["end"] == data["errorWindowEnd"] == second["start"]
        assert second["conflictExceeded"] and second["conflicts"] == 1
        assert data["windows"][-1]["end"] == at(13).isoformat(timespec="microseconds")


def test_irrelevant_stream_does_not_exhaust_budget_or_truncate_evidence():
    with closing(sqlite3.connect(":memory:")) as db:
        initialize_execution(db)
        for i in range(2049):
            record_observation(db, "run", Observation("fixture", str(i), "OK", NOW, NOW))
        record_observation(db, "run", Observation("eie", "valid", "CONFLICT", NOW, NOW))
        conflict_only = policy(errorThresholdBps=None)
        data = canary.observation_summary(db, "run", conflict_only, NOW, at(12))
        assert data["reason"] == "CONFIRMED_CONFLICT"
        assert "observations" not in data
        overloaded = canary.observation_summary(
            db, "run", policy(conflictThreshold=None), NOW, at(12)
        )
        assert overloaded["reason"] == "OBSERVATION_TIMEOUT"
        assert overloaded["observations"] == "OBSERVATION_BUDGET_EXCEEDED"
        assert overloaded["windows"] == []
