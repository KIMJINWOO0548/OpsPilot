from datetime import UTC, datetime, timedelta

from opspilot_x.copilot.canary import Observation, evaluate_canary
from opspilot_x.copilot.review import Conditions

START = datetime(2026, 12, 7, 3, tzinfo=UTC)


def t(seconds):
    return START + timedelta(seconds=seconds)


def signal(index, outcome="OK", occurred=1, recorded=2, source="fixture"):
    return Observation(source, str(index), outcome, t(occurred), t(recorded))


def test_canary_strict_error_rate_and_closed_window():
    policy = Conditions(
        activeTtlSeconds=60, observationWindowSeconds=10, observationTimeoutSeconds=30
    )
    events = [signal(i) for i in range(19)] + [signal(20, "ERROR")]
    events += [signal(20, "ERROR"), signal(21, "ERROR", recorded=11)]
    assert evaluate_canary(policy, events, activated_at=START, now=t(9)).trigger is None
    assert evaluate_canary(policy, events, activated_at=START, now=t(10)).trigger is None
    events[0] = signal(0, "ERROR")
    result = evaluate_canary(policy, events, activated_at=START, now=t(10))
    assert result.trigger == "ERROR_THRESHOLD"
    assert result.qualifiedSamples == 20


def test_canary_expiry_and_trigger_order():
    policy = Conditions(
        activeTtlSeconds=60, observationWindowSeconds=10, observationTimeoutSeconds=30
    )
    assert evaluate_canary(policy, [], activated_at=START, now=t(29)).trigger is None
    assert (
        evaluate_canary(policy, [], activated_at=START, now=t(30)).trigger == "OBSERVATION_TIMEOUT"
    )
    events = [signal(i, "OK" if i >= 2 else "ERROR") for i in range(20)]
    events.append(signal(50, "CONFLICT", source="eie"))
    result = evaluate_canary(policy, events, activated_at=START, now=t(60))
    assert result.reasons == ("CONFIRMED_CONFLICT", "TTL_EXPIRED", "ERROR_THRESHOLD")


def test_ttl_only_policy_does_not_require_metrics():
    policy = Conditions(
        activeTtlSeconds=60,
        observationWindowSeconds=10,
        observationTimeoutSeconds=30,
        errorThresholdBps=None,
        conflictThreshold=None,
    )
    assert evaluate_canary(policy, [], activated_at=START, now=t(59)).trigger is None
    assert evaluate_canary(policy, [], activated_at=START, now=t(60)).trigger == "TTL_EXPIRED"


def test_later_healthy_window_does_not_erase_observation_timeout():
    policy = Conditions(
        activeTtlSeconds=60, observationWindowSeconds=10, observationTimeoutSeconds=30
    )
    delayed = [signal(index, occurred=31, recorded=32) for index in range(20)]
    result = evaluate_canary(policy, delayed, activated_at=START, now=t(40))
    assert result.trigger == "OBSERVATION_TIMEOUT"


def test_receipt_error_counts_come_from_the_breached_window():
    policy = Conditions(
        activeTtlSeconds=60, observationWindowSeconds=10, observationTimeoutSeconds=30
    )
    healthy = [signal(index) for index in range(100)]
    breached = [signal(110 + index, "ERROR" if index < 10 else "OK", 11, 12) for index in range(20)]
    result = evaluate_canary(policy, healthy + breached, activated_at=START, now=t(25))
    assert result.trigger == "ERROR_THRESHOLD"
    assert (result.qualifiedSamples, result.errors, result.errorWindowEnd) == (20, 10, t(20))
