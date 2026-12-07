"""Closed-window evaluation of registered local canary observations."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Sequence

from .review import Conditions


@dataclass(frozen=True)
class Observation:
    source: str
    event_id: str
    outcome: Literal["OK", "ERROR", "CONFLICT"]
    occurred_at: datetime
    recorded_at: datetime


@dataclass(frozen=True)
class CanaryEvaluation:
    reasons: tuple[str, ...]
    qualifiedSamples: int = 0
    errors: int = 0
    conflicts: int = 0
    errorWindowEnd: datetime | None = None

    @property
    def trigger(self) -> str | None:
        return self.reasons[0] if self.reasons else None


def evaluate_canary(
    policy: Conditions,
    events: Sequence[Observation],
    *,
    activated_at: datetime,
    now: datetime,
) -> CanaryEvaluation:
    if now < activated_at:
        return CanaryEvaluation(())
    active_until = activated_at + timedelta(seconds=policy.activeTtlSeconds)
    windows: dict[int, list[Observation]] = defaultdict(list)
    counted = set()
    window_seconds = policy.observationWindowSeconds
    for event in sorted(events, key=lambda item: (item.recorded_at, item.source, item.event_id)):
        if not (activated_at <= event.occurred_at < active_until):
            continue
        index = int((event.occurred_at - activated_at).total_seconds()) // window_seconds
        closes = activated_at + timedelta(seconds=(index + 1) * window_seconds)
        key = (event.source, event.event_id)
        if (
            key not in counted
            and event.occurred_at <= event.recorded_at <= closes
            and closes <= min(now, active_until)
        ):
            counted.add(key)
            windows[index].append(event)

    error_trigger = conflict_trigger = observed = False
    sample_count = error_count = conflict_count = 0
    breach: tuple[int, int, datetime] | None = None
    observation_deadline = activated_at + timedelta(seconds=policy.observationTimeoutSeconds)
    for window_index, items in sorted(windows.items()):
        closes = activated_at + timedelta(seconds=(window_index + 1) * window_seconds)
        errors = sum(item.outcome == "ERROR" for item in items)
        conflicts = sum(item.outcome == "CONFLICT" for item in items)
        total = len(items) - conflicts
        if total > sample_count:
            sample_count, error_count = total, errors
        conflict_count = max(conflict_count, conflicts)
        if policy.errorThresholdBps is not None and total >= policy.minimumSamples:
            observed |= closes <= observation_deadline
            if errors * 10_000 > policy.errorThresholdBps * total and breach is None:
                error_trigger = True
                breach = (total, errors, closes)
        if policy.conflictThreshold is not None:
            observed |= (
                bool(items) and policy.errorThresholdBps is None and closes <= observation_deadline
            )
            conflict_trigger |= conflicts > policy.conflictThreshold

    use_metrics = policy.errorThresholdBps is not None or policy.conflictThreshold is not None
    reasons = tuple(
        code
        for code, triggered in (
            ("CONFIRMED_CONFLICT", conflict_trigger),
            ("TTL_EXPIRED", now >= active_until),
            ("ERROR_THRESHOLD", error_trigger),
            (
                "OBSERVATION_TIMEOUT",
                use_metrics and not observed and now >= observation_deadline,
            ),
        )
        if triggered
    )
    window_end = None
    if breach:
        sample_count, error_count, window_end = breach
    return CanaryEvaluation(reasons, sample_count, error_count, conflict_count, window_end)
