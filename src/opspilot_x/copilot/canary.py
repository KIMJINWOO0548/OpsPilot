"""Closed-window evaluation of registered local canary observations."""

import sqlite3
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Literal, Sequence

from .review import Conditions
from .types import utc_text

MAX_OBSERVATIONS = 2048
RECENT_WINDOWS = 8


@dataclass(frozen=True)
class Observation:
    source: str
    event_id: str
    outcome: Literal["OK", "ERROR", "CONFLICT", "SUPPORTED"]
    occurred_at: datetime
    recorded_at: datetime

    @property
    def registered(self) -> bool:
        return (self.source == "fixture" and self.outcome in {"OK", "ERROR"}) or (
            self.source == "eie" and self.outcome in {"CONFLICT", "SUPPORTED"}
        )


@dataclass(frozen=True)
class Window:
    start: str
    end: str
    samples: int
    errors: int
    conflicts: int
    supported: int
    errorExceeded: bool
    conflictExceeded: bool


@dataclass(frozen=True)
class CanaryEvaluation:
    reasons: tuple[str, ...]
    qualifiedSamples: int = 0
    errors: int = 0
    conflicts: int = 0
    errorWindowEnd: datetime | None = None
    errorObserved: bool = False
    conflictObserved: bool = False
    windows: tuple[Window, ...] = ()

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
    interval = timedelta(seconds=policy.observationWindowSeconds)
    for event in sorted(events, key=lambda item: (item.recorded_at, item.source, item.event_id)):
        if not event.registered or not (activated_at <= event.occurred_at < active_until):
            continue
        if event.source == "fixture" and policy.errorThresholdBps is None:
            continue
        if event.source == "eie" and policy.conflictThreshold is None:
            continue
        index = (event.occurred_at - activated_at) // interval
        closes = activated_at + (index + 1) * interval
        key = (event.source, event.event_id)
        if (
            key not in counted
            and event.occurred_at <= event.recorded_at <= closes
            and closes <= min(now, active_until)
        ):
            counted.add(key)
            windows[index].append(event)

    error_observed = conflict_observed = False
    history: list[Window] = []
    sample_count = error_count = conflict_count = 0
    breach: tuple[int, int, datetime] | None = None
    observation_deadline = activated_at + timedelta(seconds=policy.observationTimeoutSeconds)
    for window_index, items in sorted(windows.items()):
        closes = activated_at + (window_index + 1) * interval
        errors = sum(item.outcome == "ERROR" for item in items)
        conflicts = sum(item.outcome == "CONFLICT" for item in items)
        supported = sum(item.outcome == "SUPPORTED" for item in items)
        total = sum(item.source == "fixture" for item in items)
        if total > sample_count:
            sample_count, error_count = total, errors
        conflict_count = max(conflict_count, conflicts)
        if closes <= observation_deadline:
            error_observed |= total >= policy.minimumSamples
            conflict_observed |= conflicts + supported > 0
        error_exceeded = (
            policy.errorThresholdBps is not None
            and total >= policy.minimumSamples
            and errors * 10_000 > policy.errorThresholdBps * total
        )
        if error_exceeded and breach is None:
            breach = (total, errors, closes)
        history.append(
            Window(
                start=utc_text(closes - interval),
                end=utc_text(closes),
                samples=total,
                errors=errors,
                conflicts=conflicts,
                supported=supported,
                errorExceeded=error_exceeded,
                conflictExceeded=policy.conflictThreshold is not None
                and conflicts > policy.conflictThreshold,
            )
        )

    missing = (policy.errorThresholdBps is not None and not error_observed) or (
        policy.conflictThreshold is not None and not conflict_observed
    )
    reasons = tuple(
        code
        for code, triggered in (
            ("CONFIRMED_CONFLICT", any(window.conflictExceeded for window in history)),
            ("TTL_EXPIRED", now >= active_until),
            ("ERROR_THRESHOLD", breach is not None),
            ("OBSERVATION_TIMEOUT", missing and now >= observation_deadline),
        )
        if triggered
    )
    window_end = None
    if breach:
        sample_count, error_count, window_end = breach
    return CanaryEvaluation(
        reasons,
        sample_count,
        error_count,
        conflict_count,
        window_end,
        error_observed,
        conflict_observed,
        tuple(history),
    )


def observation_summary(
    db: sqlite3.Connection,
    execution_id: str,
    policy: Conditions,
    activated_at: datetime,
    now: datetime,
) -> dict:
    """Return the same bounded evidence for a live read and a frozen rollback decision."""
    active_until = activated_at + timedelta(seconds=policy.activeTtlSeconds)
    interval = timedelta(seconds=policy.observationWindowSeconds)
    closed = max(0, (min(now, active_until) - activated_at) // interval)
    cutoff = utc_text(activated_at + closed * interval)
    rows = db.execute(
        "SELECT source,event_id,kind,occurred_at,recorded_at FROM execution_events_v2 "
        "WHERE execution_id=? AND occurred_at>=? AND occurred_at<? AND recorded_at<=? "
        "AND ((? AND source='fixture' AND kind IN ('OK','ERROR')) "
        "OR (? AND source='eie' AND kind IN ('CONFLICT','SUPPORTED'))) LIMIT ?",
        (
            execution_id,
            utc_text(activated_at),
            cutoff,
            cutoff,
            policy.errorThresholdBps is not None,
            policy.conflictThreshold is not None,
            MAX_OBSERVATIONS + 1,
        ),
    ).fetchall()
    # Never extrapolate a rate or declare a healthy check from a truncated stream.
    over_budget = len(rows) > MAX_OBSERVATIONS
    events = (
        []
        if over_budget
        else [
            Observation(
                row[0],
                row[1],
                row[2],
                datetime.fromisoformat(row[3]),
                datetime.fromisoformat(row[4]),
            )
            for row in rows
        ]
    )
    result = evaluate_canary(policy, events, activated_at=activated_at, now=now)
    windows = result.windows
    keep = set(windows[-RECENT_WINDOWS:])
    for field in ("errorExceeded", "conflictExceeded"):
        first = next((w for w in windows if getattr(w, field)), None)
        if first:
            keep.add(first)
    summary = {
        "reason": result.trigger,
        "reasons": list(result.reasons),
        "qualifiedSamples": result.qualifiedSamples,
        "errors": result.errors,
        "conflicts": result.conflicts,
        "conditions": policy.model_dump(mode="json"),
        "evaluatedAt": utc_text(now),
        "activeUntil": utc_text(active_until),
        "observationDeadline": utc_text(
            activated_at + timedelta(seconds=policy.observationTimeoutSeconds)
        ),
        "errorObserved": result.errorObserved,
        "conflictObserved": result.conflictObserved,
        "closedWindows": closed,
        "windows": [asdict(window) for window in windows if window in keep],
        "omittedWindows": len(windows) - len(keep),
    }
    if over_budget:
        summary["observations"] = "OBSERVATION_BUDGET_EXCEEDED"
    if result.errorWindowEnd is not None:
        summary["errorWindowEnd"] = utc_text(result.errorWindowEnd)
    return summary
