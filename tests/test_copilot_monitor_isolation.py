"""Local corruption must not stop independent compensation or rewrite a sealed decision."""

import sqlite3
from contextlib import closing

from opspilot_x.copilot.canary import Observation, observation_summary
from opspilot_x.copilot.execution import initialize_execution
from opspilot_x.copilot.review import Conditions
from opspilot_x.copilot.worker import _monitor, record_observation, worker_tick
from opspilot_x.evidence_store import initialize_evidence

from conftest import login
from copilot_fixtures import NOW, change_spec, copilot_client
from test_copilot_conflict_receipt import at, pending_rollback, receipt_url
from test_copilot_policy_trace import rule
from test_copilot_worker import Clock, approve_change, execution, start_change, target_state

TTL = Conditions(
    activeTtlSeconds=30, observationWindowSeconds=1, errorThresholdBps=None, conflictThreshold=None
)


def activate(client, path, clock, policy, *, spec=None):
    approval = approve_change(client, conditions=policy.model_dump(), spec=spec)
    execution_id = start_change(client, *approval).json()["executionId"]
    worker_tick(path, worker_id="apply", clock=clock)
    assert execution(client, execution_id)["state"] == "CANARY_ACTIVE"
    return execution_id


def test_malformed_later_sop_cannot_block_another_ttl_or_cancel_observation_timeout(tmp_path):
    path, clock = tmp_path / "independent.sqlite3", Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        first = activate(client, path, clock, TTL)
        clock.value = at(1)
        login(client, "engineer-1")
        with closing(sqlite3.connect(path)) as db, db:
            # Force a conditional review independently of the local seed's history date.
            db.execute("DELETE FROM v2_mock_history WHERE ref='service-tier'")
        spec = change_spec("SQL", knownAsOf=clock().isoformat(), effectiveAt=clock().isoformat())
        policy = Conditions(
            activeTtlSeconds=60,
            observationWindowSeconds=1,
            observationTimeoutSeconds=40,
            errorThresholdBps=None,
        )
        second = activate(client, path, clock, policy, spec=spec)
        initialize_evidence(path, [rule("later", "manual_inspection", recorded_at=at(2))])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE evidence_documents SET payload='{}' WHERE evidence_id='later'")

        clock.value = at(30)
        worker_tick(path, worker_id="ttl", clock=clock)
        assert execution(client, first)["reason"] == "TTL_EXPIRED"
        assert target_state(path) == (3, {"minutes": 30})
        observed = execution(client, second)
        assert observed["state"] == "CANARY_ACTIVE"
        assert not observed["observation"]["conflictObserved"]
        clock.value = at(41)
        worker_tick(path, worker_id="timeout", clock=clock)
        final = execution(client, second)
        assert final["state"] == "ROLLED_BACK" and final["reason"] == "OBSERVATION_TIMEOUT"


def test_invalid_observation_clock_withholds_rates_but_keeps_ttl(tmp_path):
    path, clock = tmp_path / "invalid-event.sqlite3", Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        policy = Conditions(
            activeTtlSeconds=30,
            observationWindowSeconds=1,
            observationTimeoutSeconds=30,
            minimumSamples=1,
            conflictThreshold=None,
        )
        execution_id = activate(client, path, clock, policy)
        with closing(sqlite3.connect(path)) as db, db:
            record_observation(
                db, execution_id, Observation("fixture", "one", "ERROR", at(1), at(1))
            )
            db.execute(
                "UPDATE execution_events_v2 SET recorded_at=? WHERE source='fixture'",
                (at(1).replace(tzinfo=None).isoformat(),),
            )
        clock.value = at(2)
        worker_tick(path, worker_id="read", clock=clock)
        active = execution(client, execution_id)
        assert active["state"] == "CANARY_ACTIVE"
        assert active["observation"]["observations"] == "OBSERVATION_INVALID"
        assert active["observation"]["windows"] == []
        clock.value = at(30)
        worker_tick(path, worker_id="rollback", clock=clock)
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK" and final["reason"] == "TTL_EXPIRED"
        assert final["observation"]["observations"] == "OBSERVATION_INVALID"
        assert target_state(path) == (3, {"minutes": 30})


def test_malformed_conflict_payload_is_not_an_uncited_legacy_event():
    with closing(sqlite3.connect(":memory:")) as db:
        initialize_execution(db)
        record_observation(db, "run", Observation("eie", "id", "CONFLICT", at(1), at(1)))
        db.execute("UPDATE execution_events_v2 SET payload_json='invalid'")
        summary = observation_summary(db, "run", Conditions(), NOW, at(60))
        assert summary["reason"] is None and summary["windows"] == []
        assert summary["observations"] == "OBSERVATION_INVALID"


def test_changed_modern_trigger_without_conflict_pins_is_blocked_before_effect(tmp_path):
    path, clock = tmp_path / "intent.sqlite3", Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = activate(client, path, clock, TTL)
        clock.value = at(30)
        with closing(sqlite3.connect(path)) as db, db:
            db.row_factory = sqlite3.Row
            _monitor(db, clock())
            db.execute(
                "UPDATE outbox_v2 SET trigger_json=json_set(trigger_json,"
                "'$.reason','CONFIRMED_CONFLICT') WHERE kind='ROLLBACK'"
            )
        worker_tick(path, worker_id="rollback", clock=clock)
        final = execution(client, execution_id)
        assert final["state"] == "NEEDS_REVIEW" and final["reason"] == "ACTION_BINDING_MISMATCH"
        assert target_state(path) == (2, {"minutes": 20})


def test_backfill_and_later_citation_damage_do_not_rewrite_a_sealed_conflict(tmp_path):
    path, clock = tmp_path / "sealed.sqlite3", Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id = pending_rollback(client, path, clock)
        with closing(sqlite3.connect(path)) as db, db:
            record_observation(
                db, execution_id, Observation("eie", "late", "SUPPORTED", at(2), at(2))
            )
        worker_tick(path, worker_id="rollback", clock=clock)
        final = execution(client, execution_id)
        assert final["state"] == "ROLLED_BACK"
        assert final["observation"]["windows"][0]["supported"] == 0
        url = receipt_url(final)
        response = client.get(url)
        assert response.status_code == 200 and response.json()["trigger"]["conflictEvidence"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE execution_events_v2 SET payload_json='invalid' WHERE source='eie'")
        assert client.get(url).content == response.content
        assert target_state(path) == (3, {"minutes": 30})
