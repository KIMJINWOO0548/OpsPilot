"""Closed-window evaluation of registered local canary observations."""

import json
import sqlite3
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Literal, Sequence

from pydantic import Field

from .impact import pin_id
from .review import Conditions
from .types import Input, SourcePin, canonical, digest, utc_text

MAX_OBSERVATIONS = 2048
RECENT_WINDOWS = 8


class ConflictCitations(Input):
    reasonCode: Literal["CONTRADICTORY_ACTIONS", "PRECEDENCE_CYCLE"]
    pins: list[SourcePin] = Field(min_length=1)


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
    crossing: Observation | None = None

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
    crossing = None
    observation_deadline = activated_at + timedelta(seconds=policy.observationTimeoutSeconds)
    for window_index, items in sorted(windows.items()):
        closes = activated_at + (window_index + 1) * interval
        errors = sum(item.outcome == "ERROR" for item in items)
        collisions = [item for item in items if item.outcome == "CONFLICT"]
        conflicts = len(collisions)
        conflict_exceeded = (
            policy.conflictThreshold is not None and conflicts > policy.conflictThreshold
        )
        if crossing is None and conflict_exceeded:
            # Only events actually counted in the first breached window are eligible.
            crossing = collisions[policy.conflictThreshold]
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
                conflictExceeded=conflict_exceeded,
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
        crossing,
    )


def _stored_observation(row) -> tuple[Observation, ConflictCitations | None]:
    source, event_id, outcome, occurred, recorded, payload = row
    if not all(
        isinstance(value, str) and value for value in (event_id, occurred, recorded, payload)
    ):
        raise ValueError("Missing observation fields")
    event = Observation(
        source,
        event_id,
        outcome,
        datetime.fromisoformat(occurred),
        datetime.fromisoformat(recorded),
    )
    if (
        event.occurred_at.tzinfo is None
        or event.recorded_at.tzinfo is None
        or event.occurred_at > event.recorded_at
    ):
        raise ValueError("Invalid observation clocks")
    if payload == "{}":
        # Legacy conflicts have no citations. Never substitute today's policy.
        return event, None
    if outcome != "CONFLICT":
        raise ValueError("Unexpected observation payload")
    record = ConflictCitations.model_validate_json(payload)
    if digest(sorted((p.evidenceId, p.checksum) for p in record.pins)) != event_id or any(
        p.pinId != pin_id(p.evidenceId, p.sourceVersion, p.checksum) for p in record.pins
    ):
        raise ValueError("Conflict citations do not match the observation")
    return event, record


def observation_summary(
    db: sqlite3.Connection,
    execution_id: str,
    policy: Conditions,
    activated_at: datetime,
    now: datetime,
    *,
    include_conflict_evidence: bool = False,
) -> dict:
    """Return the same bounded evidence for a live read and a frozen rollback decision."""
    active_until = activated_at + timedelta(seconds=policy.activeTtlSeconds)
    interval = timedelta(seconds=policy.observationWindowSeconds)
    closed = max(0, (min(now, active_until) - activated_at) // interval)
    cutoff = utc_text(activated_at + closed * interval)
    rows = db.execute(
        "SELECT source,event_id,kind,occurred_at,recorded_at,payload_json FROM execution_events_v2 "
        "WHERE execution_id=? AND ((occurred_at>=? AND occurred_at<? AND recorded_at<=?) "
        "OR julianday(occurred_at) IS NULL OR julianday(recorded_at) IS NULL) "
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
    # An incomplete stream cannot establish either a breach or a healthy check.
    # The preapproved observation deadline and TTL remain independent of the data.
    events = []
    citations = {}
    issue = None
    if len(rows) > MAX_OBSERVATIONS:
        issue = "OBSERVATION_BUDGET_EXCEEDED"
    else:
        for row in rows:
            try:
                event, record = _stored_observation(row)
            except ValueError:
                issue = "OBSERVATION_INVALID"
                events.clear()
                break
            events.append(event)
            if record is not None:
                citations[event.event_id] = record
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
    if issue:
        summary["observations"] = issue
    if result.errorWindowEnd is not None:
        summary["errorWindowEnd"] = utc_text(result.errorWindowEnd)
    crossing = result.crossing
    if include_conflict_evidence and crossing is not None and crossing.event_id in citations:
        window = next(w for w in windows if w.conflictExceeded)
        summary["conflictEvidence"] = {
            "version": 1,
            "windowEnd": window.end,
            "occurredAt": utc_text(crossing.occurred_at),
            "recordedAt": utc_text(crossing.recorded_at),
            "ordinal": policy.conflictThreshold + 1,
            **citations[crossing.event_id].model_dump(mode="json"),
        }
    return summary


_LEGACY_FIELDS = {"reason", "reasons", "qualifiedSamples", "errors", "conflicts"}


def _decision_digest(execution_id: str, policy: Conditions, activated_at: datetime, trigger: dict):
    return digest([execution_id, policy.model_dump(mode="json"), utc_text(activated_at), trigger])


def decision_binding(execution_id: str, policy: Conditions, activated_at: datetime, trigger: dict):
    """Freeze the decision in the worker journal in the transaction that enqueues rollback."""
    binding = {"triggerDigest": _decision_digest(execution_id, policy, activated_at, trigger)}
    if "conflictEvidence" not in trigger and "observations" not in trigger:
        # A pre-window worker can retain only the original five fields. Never
        # allow this projection to remove a citation or a coverage warning.
        legacy = {field: trigger[field] for field in _LEGACY_FIELDS}
        binding["legacyDigest"] = _decision_digest(execution_id, policy, activated_at, legacy)
    return binding


def matches_conflict_observation(
    db: sqlite3.Connection,
    execution_id: str,
    policy: Conditions,
    activated_at: datetime,
    committed_at: datetime,
    trigger: dict,
) -> bool:
    """Check the same decision before compensation and when reading its receipt."""
    decisions = db.execute(
        "SELECT recorded_at,payload_json FROM execution_events_v2 WHERE execution_id=? "
        "AND source='worker' AND kind='ROLLBACK_DECIDED' LIMIT 2",
        (execution_id,),
    ).fetchall()
    try:
        legacy = trigger.keys() == _LEGACY_FIELDS
        if decisions:
            # Backfilled observations and later document access changes must not
            # invalidate the original compensation or change a committed receipt.
            stamp, payload = decisions[0]
            if (
                len(decisions) != 1
                or not activated_at <= datetime.fromisoformat(stamp) <= committed_at
            ):
                return False
            key = "legacyDigest" if legacy else "triggerDigest"
            return json.loads(payload)[key] == _decision_digest(
                execution_id, policy, activated_at, trigger
            )
        if legacy:
            # Before window snapshots there could be no attributed conflict pins.
            return (
                trigger["reason"] == trigger["reasons"][0]
                and not db.execute(
                    "SELECT 1 FROM execution_events_v2 WHERE execution_id=? AND source='eie' "
                    "AND kind='CONFLICT' AND payload_json!='{}' LIMIT 1",
                    (execution_id,),
                ).fetchone()
            )
        # Old unsealed window snapshots have only their evaluation cutoff.
        evaluated = datetime.fromisoformat(trigger["evaluatedAt"])
        if not activated_at <= evaluated <= committed_at:
            return False
        # The confirmed apply time and the approved policy are immutable. Do not use the
        # reader's clock, the current SOP, or the current document ACL to decide rollback.
        expected = observation_summary(
            db, execution_id, policy, activated_at, evaluated, include_conflict_evidence=True
        )
        return expected["reason"] is not None and canonical(trigger) == canonical(expected)
    except (IndexError, KeyError, TypeError, ValueError, OverflowError):
        return False
