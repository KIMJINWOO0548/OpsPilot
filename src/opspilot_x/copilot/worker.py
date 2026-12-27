"""Explicit local worker for the durable v2 mock adapter and its receipts."""

import argparse
import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Callable
from uuid import uuid4

from pydantic import ValidationError

from .. import auth
from ..eie import CYCLIC_PRECEDENCE
from ..schema import Actor
from . import receipts
from .api import CopilotContext
from .canary import (
    ConflictCitations,
    Observation,
    decision_binding,
    matches_conflict_observation,
    observation_summary,
)
from .execution import (
    action_input_digest,
    append_execution_event,
    approval_by_id,
    execution_by_id,
    guard_target_available,
    operation_key,
)
from .impact import _policy_evidence, analysis_for
from .policy_trace import citation_pin
from .review import _active_approver_generation, guard_current_approval, load_verified_bundle
from .store import current_target, request_spec, verify_workspace, workspace_identity
from .types import Clocks, CopilotError, ImpactLimits, canonical, digest, utc_text

LEASE_SECONDS = 15


@dataclass(frozen=True)
class TickResult:
    processed: int = 0
    rendered: int = 0
    busy: bool = False


@dataclass(frozen=True)
class Lease:
    execution_id: str
    kind: str
    generation: int
    worker_id: str
    epoch: str


def _now() -> datetime:
    return datetime.now(UTC)


@contextmanager
def _db(path: Path, *, write: bool = False):
    with closing(sqlite3.connect(path, isolation_level=None, timeout=1)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def _state(db, execution_id: str, state: str, reason: str | None = None) -> None:
    db.execute(
        "UPDATE executions_v2 SET state=?,reason=?,revision=revision+1 WHERE id=?",
        (state, reason, execution_id),
    )


def _outcome(db, execution_id: str, kind: str, status: str) -> None:
    db.execute(
        "UPDATE outbox_v2 SET status=?,lease_owner=NULL,lease_until=NULL WHERE execution_id=? AND kind=?",
        (status, execution_id, kind),
    )


def _unknown(db, execution_id: str, kind: str, *, blocked: bool = False) -> None:
    _state(db, execution_id, f"{kind}_UNKNOWN", "VERIFY_OPERATION_RECEIPT")
    _outcome(db, execution_id, kind, "BLOCKED" if blocked else "UNKNOWN")


def _effect_row(db, execution_id: str, kind: str):
    return db.execute(
        "SELECT * FROM operation_receipts_v2 WHERE execution_id=? AND kind=?", (execution_id, kind)
    ).fetchone()


def _claim(db, worker_id: str, now: datetime) -> Lease | None:
    epoch = workspace_identity(db)
    stamp = utc_text(now)
    row = db.execute(
        "SELECT o.* FROM outbox_v2 o JOIN executions_v2 e ON e.id=o.execution_id "
        "WHERE e.epoch=? AND ((o.status='PENDING' AND o.next_attempt_at<=?) "
        "OR (o.status='CLAIMED' AND o.lease_until<=?) OR (o.status='UNKNOWN' "
        "AND EXISTS (SELECT 1 FROM operation_receipts_v2 r "
        "WHERE r.execution_id=o.execution_id AND r.kind=o.kind))) "
        "ORDER BY (o.status='UNKNOWN'),o.next_attempt_at,o.execution_id,o.kind LIMIT 1",
        (epoch, stamp, stamp),
    ).fetchone()
    if row is None:
        return None
    execution_id, kind = row["execution_id"], row["kind"]
    if row["status"] in {"CLAIMED", "UNKNOWN"}:
        effect = _effect_row(db, execution_id, kind)
        if effect is None:
            _unknown(db, execution_id, kind)
            return None
        try:
            receipts.verify_operation_receipt(db, effect, execution_by_id(db, execution_id))
        except CopilotError:
            _unknown(db, execution_id, kind, blocked=True)
            return None
    generation = row["lease_generation"] + 1
    db.execute(
        "UPDATE outbox_v2 SET status='CLAIMED',lease_owner=?,lease_generation=?,lease_until=? "
        "WHERE execution_id=? AND kind=?",
        (
            worker_id,
            generation,
            utc_text(now + timedelta(seconds=LEASE_SECONDS)),
            execution_id,
            kind,
        ),
    )
    _state(db, execution_id, "APPLYING" if kind == "APPLY" else "ROLLING_BACK")
    return Lease(execution_id, kind, generation, worker_id, epoch)


def _leased(db, lease: Lease, now: datetime):
    if workspace_identity(db) != lease.epoch:
        return None
    return db.execute(
        "SELECT * FROM outbox_v2 WHERE execution_id=? AND kind=? AND status='CLAIMED' "
        "AND lease_owner=? AND lease_generation=? AND lease_until>?",
        (lease.execution_id, lease.kind, lease.worker_id, lease.generation, utc_text(now)),
    ).fetchone()


def record_observation(
    db, execution_id: str, observation: Observation, *, conflict: ConflictCitations | None = None
) -> bool:
    if not observation.registered or (conflict is not None and observation.outcome != "CONFLICT"):
        raise ValueError("Unregistered canary observation")
    occurred = utc_text(observation.occurred_at)
    recorded = utc_text(observation.recorded_at)
    if not observation.event_id or occurred > recorded:
        raise ValueError("Invalid canary observation")
    return (
        db.execute(
            "INSERT INTO execution_events_v2(execution_id,source,event_id,kind,occurred_at,"
            "recorded_at,payload_json) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(execution_id,source,event_id) DO NOTHING",
            (
                execution_id,
                observation.source,
                observation.event_id,
                observation.outcome,
                occurred,
                recorded,
                canonical(conflict.model_dump(mode="json")) if conflict is not None else "{}",
            ),
        ).rowcount
        == 1
    )


def _request(db, execution):
    return db.execute(
        "SELECT * FROM change_requests_v2 WHERE id=?", (execution["request_id"],)
    ).fetchone()


def _monitor(db, now: datetime) -> None:
    epoch = workspace_identity(db)
    for execution in db.execute(
        "SELECT * FROM executions_v2 WHERE state='CANARY_ACTIVE' AND epoch=? ORDER BY id", (epoch,)
    ).fetchall():
        execution_id = execution["id"]
        approval = approval_by_id(db, execution["request_id"], execution["approval_id"])
        apply = _effect_row(db, execution_id, "APPLY")
        if approval is None or apply is None:
            _state(db, execution_id, "NEEDS_REVIEW", "APPLICATION_PROOF_MISSING")
            continue
        try:
            proof = receipts.verify_operation_receipt(db, apply, execution)
            bundle = load_verified_bundle(approval)
        except CopilotError:
            _state(db, execution_id, "NEEDS_REVIEW", "APPLICATION_PROOF_UNVERIFIED")
            continue
        activated = datetime.fromisoformat(proof["occurredAt"])
        if now < activated:
            continue
        request = _request(db, execution)
        spec = request_spec(request)
        actor = Actor(
            user_id=bundle.approverRef,
            tenant=request["tenant"],
            team=request["team"],
            role="approver",
        )
        # A logout must not cancel compensation. A removed reviewer or target, however,
        # cannot grant the monitor access to new source documents.
        if (
            bundle.conditions.conflictThreshold is not None
            and now < activated + timedelta(seconds=bundle.conditions.activeTtlSeconds)
            and _active_approver_generation(db, request, actor.user_id) == bundle.accountGeneration
            and current_target(db, actor, spec, now, effective_at=now) is not None
        ):
            clocks = Clocks(effectiveAt=now, knownAsOf=now)
            try:
                evidence = _policy_evidence(db, actor, spec, now)
            except ValidationError:
                # No valid observation for this check. Other executions and the
                # delegated time limits must still be evaluated in this tick.
                evidence = ()
            analysis = analysis_for(actor, spec, spec.claimKeys[0], clocks, evidence)
            if analysis.state in ("CONFLICT", "SUPPORTED"):
                signature = digest(
                    sorted((item.evidence_id, item.checksum) for item in analysis.citations)
                )
                # Preserve existing conflict IDs. Unchanged evidence counts only once.
                conflict = None
                if analysis.state == "SUPPORTED":
                    signature = f"supported:{signature}"
                else:
                    conflict = ConflictCitations(
                        reasonCode="PRECEDENCE_CYCLE"
                        if analysis.reason == CYCLIC_PRECEDENCE
                        else "CONTRADICTORY_ACTIONS",
                        pins=[citation_pin(item) for item in analysis.citations],
                    )
                record_observation(
                    db,
                    execution_id,
                    Observation("eie", signature, analysis.state, now, now),
                    conflict=conflict,
                )
        trigger = observation_summary(
            db, execution_id, bundle.conditions, activated, now, include_conflict_evidence=True
        )
        if trigger["reason"] is None:
            continue
        scheduled = db.execute(
            "INSERT INTO outbox_v2(execution_id,kind,operation_key,input_digest,status,lease_generation,"
            "next_attempt_at,trigger_json) VALUES(?,'ROLLBACK',?,?,'PENDING',0,?,?) "
            "ON CONFLICT(execution_id,kind) DO NOTHING",
            (
                execution_id,
                operation_key(request["tenant"], request["team"], execution_id, "ROLLBACK"),
                action_input_digest(approval["approval_digest"], "ROLLBACK", apply),
                utc_text(now),
                canonical(trigger),
            ),
        )
        if scheduled.rowcount:
            append_execution_event(
                db,
                execution_id,
                "worker",
                "ROLLBACK_DECIDED",
                now,
                now,
                decision_binding(execution_id, bundle.conditions, activated, trigger),
            )
        _state(db, execution_id, "ROLLBACK_PENDING", trigger["reason"])


def _ensure(condition, code: str) -> None:
    if not condition:
        raise CopilotError(409, code, "The mock operation precondition changed")


def _write_effect(db, lease: Lease, job, now: datetime) -> None:
    execution = execution_by_id(db, lease.execution_id)
    request = _request(db, execution)
    spec = request_spec(request)
    approval = approval_by_id(db, request["id"], execution["approval_id"])
    _ensure(approval is not None, "APPROVAL_MISSING")
    bundle = load_verified_bundle(approval)
    _ensure(
        bundle.operationId == spec.operationId
        and bundle.targetRef == spec.targetRef
        and bundle.assetId == spec.assetId
        and canonical(bundle.after) == canonical(spec.params.model_dump()),
        "APPROVAL_MISMATCH",
    )
    try:
        trigger = json.loads(job["trigger_json"])
    except (TypeError, ValueError) as exc:
        raise CopilotError(409, "ACTION_BINDING_MISMATCH", "Invalid operation trigger") from exc
    _ensure(isinstance(trigger, dict) and bool(trigger.get("reason")), "ACTION_BINDING_MISMATCH")
    apply_row = None
    if lease.kind == "APPLY":
        _ensure("conflictEvidence" not in trigger, "ACTION_BINDING_MISMATCH")
        identity = auth.session_identity_by_reference(db, execution["session_ref"])
        _ensure(
            identity
            and identity.reference == approval["session_ref"]
            and identity.account_generation == bundle.accountGeneration,
            "APPROVER_REVOKED",
        )
        actor = identity.actor
        context = CopilotContext(None, None, None, lambda: now, 3, ImpactLimits())
        guard_current_approval(context, db, actor, request, approval, now)
        review = context.visible_result(db, actor, request, bundle.simulationId)
        _ensure(review is not None, "REVIEW_REFRESH_REQUIRED")
        pins = {pin.pinId: pin for finding in review.scenarioFindings for pin in finding.pins}
        actor_ref, previous, before, after = (
            actor.user_id,
            bundle.targetRevision,
            bundle.before,
            bundle.after,
        )
    else:
        apply_row = _effect_row(db, lease.execution_id, "APPLY")
        _ensure(apply_row is not None, "APPLICATION_PROOF_MISSING")
        applied = receipts.verify_operation_receipt(db, apply_row, execution)
        _ensure(
            matches_conflict_observation(
                db,
                lease.execution_id,
                bundle.conditions,
                datetime.fromisoformat(applied["occurredAt"]),
                now,
                trigger,
            ),
            "ACTION_BINDING_MISMATCH",
        )
        actor = Actor(
            user_id=bundle.approverRef,
            tenant=request["tenant"],
            team=request["team"],
            role="approver",
        )
        actor_ref, previous = "system:local-rollback", applied["resultingRevision"]
        before, after = bundle.after, bundle.before
        _ensure(
            spec.kind != "PERMISSION" or after.get("allowed") is False,
            "PERMISSION_REGRANT_BLOCKED",
        )
        pins = {pin["pinId"]: pin for pin in applied["evidenceRefs"]}

    _ensure(
        job["operation_key"]
        == operation_key(actor.tenant, actor.team, lease.execution_id, lease.kind)
        and job["input_digest"]
        == action_input_digest(approval["approval_digest"], lease.kind, apply_row),
        "ACTION_BINDING_MISMATCH",
    )
    guard_target_available(
        db,
        request,
        bundle.targetRef,
        execution_id=lease.execution_id,
        rollback=lease.kind == "ROLLBACK",
    )
    target = current_target(db, actor, spec, now, effective_at=now)
    _ensure(
        target is not None
        and target.revision == previous
        and canonical(target.value) == canonical(before),
        "TARGET_DRIFT",
    )
    approved_revision = db.execute(
        "SELECT MAX(revision) FROM v2_mock_nodes WHERE tenant=? AND team=? AND ref=?",
        (actor.tenant, actor.team, target.ref),
    ).fetchone()[0]
    _ensure(approved_revision == previous, "TARGET_DRIFT")
    stamp = utc_text(now)
    changed = db.execute(
        "INSERT INTO v2_mock_nodes(tenant,team,ref,asset_id,unit,operation_id,value_json,critical,roles,"
        "revision,valid_from,valid_to,recorded_at) "
        "SELECT tenant,team,ref,asset_id,unit,operation_id,?,critical,roles,revision+1,?,NULL,? "
        "FROM v2_mock_nodes WHERE tenant=? AND team=? AND ref=? AND revision=?",
        (canonical(after), stamp, stamp, actor.tenant, actor.team, target.ref, previous),
    ).rowcount
    _ensure(changed == 1, "TARGET_DRIFT")
    receipt = receipts.OperationReceipt(
        receiptId=uuid4().hex,
        kind=lease.kind,
        occurredAt=now,
        recordedAt=now,
        requestId=request["id"],
        approvalId=approval["id"],
        executionId=lease.execution_id,
        operationKey=job["operation_key"],
        inputDigest=job["input_digest"],
        actorRef=actor_ref,
        policyVersion=bundle.policyVersion,
        targetRef=target.ref,
        previousRevision=previous,
        resultingRevision=previous + 1,
        trigger=trigger,
        evidenceRefs=list(pins.values()),
        appliedReceiptId=apply_row["id"] if apply_row else None,
        before=before,
        after=after,
    )
    receipts.store_operation_receipt(db, receipt)
    db.execute(
        "INSERT INTO v2_mock_history(tenant,team,event_id,ref,operation_id,outcome,roles,occurred_at,"
        "recorded_at) SELECT tenant,team,?,ref,operation_id,?,roles,?,? FROM v2_mock_nodes "
        "WHERE tenant=? AND team=? AND ref=? AND revision=?",
        (
            receipt.receiptId,
            "SUCCESS" if lease.kind == "APPLY" else "RECOVERED",
            stamp,
            stamp,
            actor.tenant,
            actor.team,
            target.ref,
            previous + 1,
        ),
    )


def _confirm(db, lease: Lease) -> None:
    execution = execution_by_id(db, lease.execution_id)
    receipt = _effect_row(db, lease.execution_id, lease.kind)
    if receipt is None:
        _unknown(db, lease.execution_id, lease.kind)
        return
    try:
        payload = receipts.verify_operation_receipt(db, receipt, execution)
    except CopilotError:
        _unknown(db, lease.execution_id, lease.kind, blocked=True)
        return
    if lease.kind == "APPLY":
        db.execute(
            "UPDATE executions_v2 SET activated_at=? WHERE id=?",
            (receipt["created_at"], lease.execution_id),
        )
        _state(db, lease.execution_id, "CANARY_ACTIVE")
    else:
        _state(db, lease.execution_id, "ROLLED_BACK", payload["trigger"]["reason"])
    _outcome(db, lease.execution_id, lease.kind, "DONE")
    recorded = datetime.fromisoformat(payload["recordedAt"])
    append_execution_event(
        db,
        lease.execution_id,
        "worker",
        f"{lease.kind}_CONFIRMED",
        recorded,
        recorded,
        {"receiptId": receipt["id"], "resultingRevision": payload["resultingRevision"]},
    )


def _render_one(path: Path) -> int:
    with _db(path) as db:
        row = db.execute(
            "SELECT r.* FROM operation_receipts_v2 r JOIN receipt_reports_v2 p ON p.receipt_id=r.id "
            "WHERE p.status IN ('PENDING','FAILED') "
            "ORDER BY (p.status='FAILED'),p.attempts,r.created_at,r.id LIMIT 1"
        ).fetchone()
        if row is None:
            return 0
        try:
            payload = receipts.verify_operation_receipt(
                db, row, execution_by_id(db, row["execution_id"])
            )
        except CopilotError:
            payload = None
    if payload is None:
        with _db(path, write=True) as db:
            current = _effect_row(db, row["execution_id"], row["kind"])
            if current is not None:
                try:
                    receipts.verify_operation_receipt(
                        db, current, execution_by_id(db, row["execution_id"])
                    )
                except CopilotError:
                    db.execute(
                        "UPDATE receipt_reports_v2 SET status='BLOCKED',error='RECEIPT_UNVERIFIED' "
                        "WHERE receipt_id=? AND status!='READY'",
                        (row["id"],),
                    )
        return 0
    status, pdf, checksum = "FAILED", None, None
    try:
        pdf = receipts.render_copilot_receipt(receipts.public_receipt(payload))
        checksum = hashlib.sha256(pdf).hexdigest()
        status = "READY"
    except (ValueError, RuntimeError, OSError):
        pass
    with _db(path, write=True) as db:
        current = _effect_row(db, row["execution_id"], row["kind"])
        if not current or current["payload_digest"] != row["payload_digest"]:
            return 0
        try:
            receipts.verify_operation_receipt(db, current, execution_by_id(db, row["execution_id"]))
        except CopilotError:
            return 0
        db.execute(
            "UPDATE receipt_reports_v2 SET status=?,pdf_bytes=?,pdf_digest=?,binding_digest=?,"
            "error=?,attempts=attempts+1 "
            "WHERE receipt_id=? AND status!='READY'",
            (
                status,
                pdf,
                checksum,
                receipts.report_binding(payload, checksum) if checksum is not None else None,
                None if status == "READY" else "REPORT_RENDER_FAILED",
                row["id"],
            ),
        )
    return int(status == "READY")


def _run_tick(
    db_path: Path,
    *,
    worker_id: str,
    clock: Callable[[], datetime] = _now,
    after_effect: Callable[[str], None] | None = None,
) -> TickResult:
    path = Path(db_path)
    verify_workspace(path)
    with _db(path, write=True) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='executions_v2'"
        ).fetchone():
            raise ValueError("Phase 3 must be initialized before starting the worker")
        now = clock()
        _monitor(db, now)
        lease = _claim(db, worker_id, now)
    if lease is None:
        return TickResult(rendered=_render_one(path))

    wrote = False
    try:
        with _db(path, write=True) as db:
            now = clock()
            job = _leased(db, lease, now)
            if job is None:
                return TickResult()
            if _effect_row(db, lease.execution_id, lease.kind) is None:
                _write_effect(db, lease, job, now)
                wrote = True
    except CopilotError as exc:
        with _db(path, write=True) as db:
            if _leased(db, lease, clock()) is not None:
                _state(db, lease.execution_id, "NEEDS_REVIEW", exc.code)
                _outcome(db, lease.execution_id, lease.kind, "BLOCKED")
        return TickResult(processed=1)
    if wrote and after_effect:
        after_effect(lease.kind)
    with _db(path, write=True) as db:
        if _leased(db, lease, clock()) is not None:
            _confirm(db, lease)
    return TickResult(processed=1, rendered=_render_one(path))


def worker_tick(
    db_path: Path,
    *,
    worker_id: str,
    clock: Callable[[], datetime] = _now,
    after_effect: Callable[[str], None] | None = None,
) -> TickResult:
    try:
        return _run_tick(db_path, worker_id=worker_id, clock=clock, after_effect=after_effect)
    except sqlite3.OperationalError as exc:
        if getattr(exc, "sqlite_errorcode", 0) & 255 not in (
            sqlite3.SQLITE_BUSY,
            sqlite3.SQLITE_LOCKED,
        ):
            raise
        return TickResult(busy=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--once", action="store_true")
    modes.add_argument("--poll", action="store_true")
    args = parser.parse_args()
    if os.environ.get("OPSPILOT_V2_PHASE") != "3":
        parser.error("The local worker requires OPSPILOT_V2_PHASE=3")
    worker_id = uuid4().hex
    try:
        while True:
            result = worker_tick(args.db, worker_id=worker_id)
            if args.once:
                print(
                    canonical(
                        {
                            "processed": result.processed,
                            "rendered": result.rendered,
                            "busy": result.busy,
                        }
                    )
                )
                return int(result.busy)
            time.sleep(1)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
