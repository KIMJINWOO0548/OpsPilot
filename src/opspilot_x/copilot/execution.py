"""Durable execution intents and authorized reads for the local mock worker."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from fastapi import Depends, Request, Response
from pydantic import Field

from .. import auth
from ..eie import authorized, effective_at
from ..evidence_store import authorized_evidence
from ..schema import Actor
from .api import IdempotencyKey
from .impact import dry_run_digest
from .review import approval_by_id, eligible_reviewer, guard_current_approval, load_verified_bundle
from .store import (
    idempotent_result,
    load_dry_run,
    record_idempotency,
    request_spec,
    workspace_identity,
)
from .types import ChangeSpec, CopilotError, DryRunResult, Input, canonical, digest, utc_text

_SCHEMA = """
CREATE TABLE IF NOT EXISTS executions_v2 (
    id TEXT PRIMARY KEY, approval_id TEXT NOT NULL UNIQUE REFERENCES approvals_v2(id),
    request_id TEXT NOT NULL REFERENCES change_requests_v2(id), state TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>0), created_at TEXT NOT NULL,
    activated_at TEXT, reason TEXT, epoch TEXT NOT NULL, session_ref TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS executions_v2_request ON executions_v2(request_id,created_at,id);
CREATE TABLE IF NOT EXISTS outbox_v2 (
    execution_id TEXT NOT NULL REFERENCES executions_v2(id),
    kind TEXT NOT NULL CHECK(kind IN ('APPLY','ROLLBACK')), operation_key TEXT NOT NULL UNIQUE,
    input_digest TEXT NOT NULL, status TEXT NOT NULL, lease_owner TEXT,
    lease_generation INTEGER NOT NULL CHECK(lease_generation>=0), lease_until TEXT,
    next_attempt_at TEXT NOT NULL, trigger_json TEXT, PRIMARY KEY(execution_id,kind)
);
CREATE INDEX IF NOT EXISTS outbox_v2_due ON outbox_v2(status,next_attempt_at,execution_id,kind);
CREATE TABLE IF NOT EXISTS operation_receipts_v2 (
    id TEXT PRIMARY KEY, execution_id TEXT NOT NULL REFERENCES executions_v2(id),
    kind TEXT NOT NULL CHECK(kind IN ('APPLY','ROLLBACK')), operation_key TEXT NOT NULL UNIQUE,
    input_digest TEXT NOT NULL, payload_json TEXT NOT NULL, payload_digest TEXT NOT NULL,
    created_at TEXT NOT NULL, UNIQUE(execution_id,kind)
);
CREATE TABLE IF NOT EXISTS execution_events_v2 (
    execution_id TEXT NOT NULL REFERENCES executions_v2(id), source TEXT NOT NULL, event_id TEXT NOT NULL,
    kind TEXT NOT NULL, occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL, payload_json TEXT NOT NULL,
    PRIMARY KEY(execution_id,source,event_id)
);
CREATE INDEX IF NOT EXISTS execution_events_v2_clock
    ON execution_events_v2(execution_id,occurred_at,recorded_at);
CREATE TABLE IF NOT EXISTS receipt_reports_v2 (
    receipt_id TEXT PRIMARY KEY REFERENCES operation_receipts_v2(id), pdf_bytes BLOB,
    pdf_digest TEXT, status TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0), binding_digest TEXT
);
"""


class StartCommand(Input):
    approvalId: str = Field(min_length=1, max_length=80)
    reviewVersion: int = Field(ge=1, strict=True)
    approvalDigest: str = Field(pattern=r"^[0-9a-f]{64}$")


def initialize_execution(db) -> None:
    db.executescript(_SCHEMA)
    columns = {row[1] for row in db.execute("PRAGMA table_info(receipt_reports_v2)")}
    if "attempts" not in columns:
        db.execute("ALTER TABLE receipt_reports_v2 ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
    if "binding_digest" not in columns:
        db.execute("ALTER TABLE receipt_reports_v2 ADD COLUMN binding_digest TEXT")


def execution_by_id(db, execution_id: str):
    return db.execute("SELECT * FROM executions_v2 WHERE id=?", (execution_id,)).fetchone()


def execution_for_approval(db, approval_id: str):
    return db.execute("SELECT * FROM executions_v2 WHERE approval_id=?", (approval_id,)).fetchone()


def can_change_before_effect(db, execution) -> bool:
    if execution is None or execution["state"] == "CANCELED":
        return True
    if execution["state"] != "APPLY_QUEUED":
        return False
    return (
        db.execute(
            "SELECT 1 FROM outbox_v2 WHERE execution_id=? AND kind='APPLY' AND status='PENDING' "
            "AND lease_owner IS NULL AND NOT EXISTS (SELECT 1 FROM operation_receipts_v2 WHERE execution_id=?)",
            (execution["id"], execution["id"]),
        ).fetchone()
        is not None
    )


def operation_key(tenant: str, team: str, execution_id: str, kind: str) -> str:
    return digest([tenant, team, execution_id, kind])


def action_input_digest(approval_digest: str, kind: str, applied_receipt=None) -> str:
    bound = {"approvalDigest": approval_digest, "kind": kind}
    if kind == "ROLLBACK" and applied_receipt is not None:
        if applied_receipt["kind"] != "APPLY":
            raise ValueError("Rollback requires an application receipt")
        bound.update(
            appliedReceiptId=applied_receipt["id"],
            appliedReceiptDigest=applied_receipt["payload_digest"],
            appliedRevision=json.loads(applied_receipt["payload_json"])["resultingRevision"],
        )
    elif kind != "APPLY" or applied_receipt is not None:
        raise ValueError("Action and receipt direction do not match")
    return digest(bound)


def append_execution_event(
    db,
    execution_id: str,
    source: str,
    kind: str,
    occurred_at: datetime,
    recorded_at: datetime,
    payload: dict,
) -> None:
    db.execute(
        "INSERT INTO execution_events_v2 VALUES(?,?,?,?,?,?,?)",
        (
            execution_id,
            source,
            uuid4().hex,
            kind,
            utc_text(occurred_at),
            utc_text(recorded_at),
            canonical(payload),
        ),
    )


def cancel_execution_for_review(db, approval, now: datetime) -> None:
    execution = execution_for_approval(db, approval["id"])
    if execution is None or execution["state"] == "CANCELED":
        return
    if not can_change_before_effect(db, execution):
        raise CopilotError(
            409,
            "EXECUTION_ALREADY_ATTEMPTED",
            "Resolve the existing execution before changing review",
        )
    changed = db.execute(
        "UPDATE outbox_v2 SET status='CANCELED',lease_generation=lease_generation+1 "
        "WHERE execution_id=? AND kind='APPLY' AND status='PENDING' AND lease_owner IS NULL",
        (execution["id"],),
    )
    if changed.rowcount != 1:
        raise CopilotError(
            409,
            "EXECUTION_ALREADY_ATTEMPTED",
            "Resolve the existing execution before changing review",
        )
    db.execute(
        "UPDATE executions_v2 SET state='CANCELED',revision=revision+1,reason='REVIEW_CHANGED' WHERE id=?",
        (execution["id"],),
    )
    append_execution_event(
        db, execution["id"], "SERVER", "CANCELED", now, now, {"reason": "REVIEW_CHANGED"}
    )


def guard_target_available(db, request, target_ref, *, execution_id=None, rollback=False):
    """Check under the same write lock as admission or effect, including restored work."""
    # A failed precondition before APPLY has no temporary value to protect. An
    # unconfirmed effect or a quarantined snapshot must keep the reservation.
    conflict = db.execute(
        """
        SELECT 1 FROM executions_v2 e
        JOIN change_requests_v2 r ON r.id=e.request_id
        WHERE r.tenant=? AND r.team=? AND e.id IS NOT ?
          AND e.state NOT IN ('CANCELED','ROLLED_BACK')
          AND json_extract(r.spec_json,'$.targetRef')=?
          AND NOT (? AND e.state='APPLY_QUEUED')
          AND NOT (
            e.state='NEEDS_REVIEW' AND e.activated_at IS NULL
            AND EXISTS (SELECT 1 FROM outbox_v2 o WHERE o.execution_id=e.id
                        AND o.kind='APPLY' AND o.status='BLOCKED')
            AND NOT EXISTS (SELECT 1 FROM operation_receipts_v2 p WHERE p.execution_id=e.id)
          )
        LIMIT 1
        """,
        (request["tenant"], request["team"], execution_id, target_ref, rollback),
    ).fetchone()
    if conflict:
        raise CopilotError(
            409, "TARGET_CANARY_LOCKED", "Resolve the existing canary before reusing this target"
        )


def enqueue_execution(
    context, db, actor: Actor, session: auth.SessionIdentity, request, approval, now: datetime
):
    bundle = guard_current_approval(context, db, actor, request, approval, now)
    if (
        session.actor != actor
        or session.account_generation != approval["account_generation"]
        or session.reference != approval["session_ref"]
    ):
        raise CopilotError(409, "APPROVAL_STALE", "Approval account generation changed")
    guard_target_available(db, request, bundle.targetRef)
    execution_id = uuid4().hex
    db.execute(
        "INSERT INTO executions_v2 VALUES(?,?,?,'APPLY_QUEUED',1,?,NULL,NULL,?,?)",
        (
            execution_id,
            approval["id"],
            request["id"],
            utc_text(now),
            workspace_identity(db),
            session.reference,
        ),
    )
    # The request approval is preserved. The worker advances only this execution's state and lease.
    db.execute(
        "INSERT INTO outbox_v2 VALUES(?,'APPLY',?,?,'PENDING',NULL,0,NULL,?,?)",
        (
            execution_id,
            operation_key(actor.tenant, actor.team, execution_id, "APPLY"),
            action_input_digest(approval["approval_digest"], "APPLY"),
            utc_text(now),
            canonical({"reason": "OPERATOR_START"}),
        ),
    )
    append_execution_event(
        db, execution_id, "SERVER", "APPLY_QUEUED", now, now, {"approvalId": approval["id"]}
    )
    return execution_by_id(db, execution_id)


def _not_found() -> CopilotError:
    return CopilotError(404, "NOT_FOUND", "Execution or receipt not found")


@dataclass(frozen=True)
class _ReceiptScope:
    actor: Actor
    spec: ChangeSpec
    approved_pins: dict[str, dict]


def _visible_sources(db, actor, spec, pins, cutoff: datetime, observed_at: datetime | None = None):
    # Authorize in SQL using the current reader before looking up any source content.
    sources = {}
    for pin in pins:
        try:
            matches = authorized_evidence(
                "", actor, spec.assetId, cutoff, connection=db, evidence_id=pin["evidenceId"]
            )
        except (ValueError, TypeError, OverflowError) as exc:
            raise _not_found() from exc
        item = matches[0] if len(matches) == 1 else None
        if (
            item is None
            or item.evidence_id != pin["evidenceId"]
            or not authorized(item, actor)
            or item.asset_id != spec.assetId
            or item.claim_key not in spec.claimKeys
            or item.authority != "approved_sop"
            or item.recorded_at > cutoff
            or (observed_at is not None and not effective_at(item, observed_at))
            or item.source_id != pin["sourceId"]
            or item.source_version != pin["sourceVersion"]
            or item.locator != pin["locator"]
            or item.checksum != pin["checksum"]
            or hashlib.sha256(item.text.encode("utf-8")).hexdigest() != item.checksum
        ):
            raise _not_found()
        sources[pin["pinId"]] = {**pin, "text": item.text}
    return sources


def _receipt_scope(db, actor: Actor, request, approval):
    stored = load_dry_run(db, request["id"], approval["simulation_id"])
    if stored is None:
        raise _not_found()
    try:
        result = DryRunResult.model_validate_json(stored["result_json"])
        matches = (
            result.requestId == request["id"]
            and result.requestRevision == request["request_revision"]
            and result.simulationId == approval["simulation_id"]
            and result.inputSnapshot == stored["scope_digest"]
            and result.simulationDigest == approval["simulation_digest"] == dry_run_digest(result)
            and utc_text(result.computedAt) == stored["created_at"]
        )
    except (OverflowError, ValueError):
        matches = False
    if not matches:
        raise _not_found()
    pins = {
        pin.pinId: pin.model_dump(mode="json")
        for finding in result.scenarioFindings
        for pin in finding.pins
    }
    spec = request_spec(request)
    _visible_sources(db, actor, spec, pins.values(), result.clocks.knownAsOf)
    return _ReceiptScope(actor, spec, pins)


def _conflict_sources(db, scope: _ReceiptScope, payload: dict) -> dict:
    evidence = payload["trigger"].get("conflictEvidence")
    if evidence is None:
        return {}
    return _visible_sources(
        db,
        scope.actor,
        scope.spec,
        evidence["pins"],
        datetime.fromisoformat(evidence["recordedAt"]),
        datetime.fromisoformat(evidence["occurredAt"]),
    )


def scoped_execution(context, db, actor, execution_id):
    execution = execution_by_id(db, execution_id)
    if execution is None:
        raise _not_found()
    try:
        request = context.request(db, actor, execution["request_id"])
        approval = approval_by_id(db, request["id"], execution["approval_id"])
        if approval is None:
            raise _not_found()
        scope = _receipt_scope(db, actor, request, approval)
    except CopilotError as exc:
        if exc.status != 404:
            raise
        raise _not_found() from exc
    return execution, approval, scope


def _verify_visible_receipt(db, row, execution, scope: _ReceiptScope):
    from .receipts import verify_operation_receipt

    payload = verify_operation_receipt(db, row, execution)
    if any(scope.approved_pins.get(pin["pinId"]) != pin for pin in payload["evidenceRefs"]):
        raise CopilotError(409, "RECEIPT_UNVERIFIED", "The receipt contains mismatched evidence")
    return payload


def _execution_response(db, execution, approval, scope: _ReceiptScope, now: datetime):
    from .canary import observation_summary
    from .receipts import receipt_report

    receipts = []
    verified = {}
    for row in db.execute(
        "SELECT r.*,p.status AS report_status FROM operation_receipts_v2 AS r "
        "LEFT JOIN receipt_reports_v2 AS p ON p.receipt_id=r.id WHERE r.execution_id=? "
        "ORDER BY r.created_at,r.id",
        (execution["id"],),
    ):
        try:
            payload = _verify_visible_receipt(db, row, execution, scope)
        except CopilotError:
            continue
        verified[row["kind"]] = payload
        try:
            _conflict_sources(db, scope, payload)
        except CopilotError as exc:
            if exc.status != 404:
                raise
            # The effect is verified even when this reader may no longer see the cited rule.
            # Withhold the entire download and the new pins, retaining the existing summary.
            payload["trigger"].pop("conflictEvidence", None)
            continue
        status = row["report_status"] or "PENDING"
        if status == "BLOCKED":
            status = "FAILED"
        if status == "READY":
            try:
                if receipt_report(db, payload) is None:
                    status = "FAILED"
            except CopilotError:
                status = "FAILED"
        receipts.append({"id": row["id"], "kind": row["kind"], "reportStatus": status})
    state, reason = execution["state"], execution["reason"]
    verified_kinds = set(verified)
    if state == "ROLLED_BACK" and "ROLLBACK" not in verified_kinds:
        state, reason = "ROLLBACK_UNKNOWN", "RECEIPT_UNAVAILABLE"
    if (
        state
        in {"CANARY_ACTIVE", "ROLLBACK_PENDING", "ROLLING_BACK", "ROLLBACK_UNKNOWN", "ROLLED_BACK"}
        and "APPLY" not in verified_kinds
    ):
        state, reason = "APPLY_UNKNOWN", "RECEIPT_UNAVAILABLE"
    try:
        conditions = load_verified_bundle(approval, allow_revoked=True).conditions
    except CopilotError:
        conditions = None
    observation = None
    activated_at = None
    if "APPLY" in verified:
        activated = datetime.fromisoformat(verified["APPLY"]["occurredAt"])
        activated_at = utc_text(activated)
    if conditions is not None and state == "CANARY_ACTIVE":
        # A GET can explain a threshold, but only the worker may enqueue rollback.
        observation = observation_summary(db, execution["id"], conditions, activated, now)
    elif conditions is not None and state == "ROLLED_BACK":
        # Never re-evaluate an old decision against a later clock or new observations.
        trigger = verified["ROLLBACK"]["trigger"]
        reason = trigger["reason"]
        if "evaluatedAt" in trigger:
            observation = trigger
    return {
        "executionId": execution["id"],
        "approvalId": execution["approval_id"],
        "requestId": execution["request_id"],
        "state": state,
        "revision": execution["revision"],
        "createdAt": execution["created_at"],
        "activatedAt": activated_at,
        # TTL is a trigger, never proof of a completed effect.
        "rolledBackAt": verified["ROLLBACK"]["occurredAt"] if state == "ROLLED_BACK" else None,
        "reason": reason,
        "conditions": conditions,
        "observation": observation,
        "receipts": receipts,
    }


def mount_execution(router, context):
    context.cancel_execution_for_review = cancel_execution_for_review
    principal = context.principal

    @router.post("/change-requests/{request_id}/executions", status_code=202)
    def start(
        request_id: str,
        body: StartCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        with context.write(http, actor) as (db, current):
            request = context.request(db, current, request_id)
            if not eligible_reviewer(request, current):
                raise CopilotError(
                    403, "INDEPENDENT_REVIEW_REQUIRED", "Independent team approver required"
                )
            session = auth.session_identity(db, http.cookies.get(auth.COOKIE))
            if session is None or session.actor != current:
                raise CopilotError(401, "SESSION_REQUIRED", "Current session required")
            input_digest = digest(body.model_dump(mode="json"))
            existing_id = idempotent_result(
                db, current, "START", request_id, idempotency_key, input_digest
            )
            approval = approval_by_id(db, request_id, body.approvalId)
            if approval is None:
                raise _not_found()
            if approval["approver_ref"] != current.user_id:
                raise CopilotError(403, "APPROVER_REQUIRED", "Original approving actor required")
            if (
                approval["approval_digest"] != body.approvalDigest
                or approval["review_version"] != body.reviewVersion
            ):
                raise CopilotError(409, "APPROVAL_STALE", "Approval evidence no longer matches")
            execution = execution_for_approval(db, approval["id"])
            if existing_id is not None and (execution is None or existing_id != execution["id"]):
                raise CopilotError(
                    409, "EXECUTION_UNAVAILABLE", "The original execution requires review"
                )
            if execution is None:
                execution = enqueue_execution(
                    context, db, current, session, request, approval, context.now()
                )
            execution, approval, scope = scoped_execution(context, db, current, execution["id"])
            if existing_id is None:
                record_idempotency(
                    db, current, "START", request_id, idempotency_key, input_digest, execution["id"]
                )
            return _execution_response(db, execution, approval, scope, context.now())

    @router.get("/executions/{execution_id}")
    def execution_detail(execution_id: str, http: Request, actor: Actor = Depends(principal)):
        with context.read(http, actor) as (db, current):
            execution, approval, scope = scoped_execution(context, db, current, execution_id)
            return _execution_response(db, execution, approval, scope, context.now())

    def verified_receipt(db, current, execution_id, receipt_id):
        execution, _, scope = scoped_execution(context, db, current, execution_id)
        row = db.execute(
            "SELECT * FROM operation_receipts_v2 WHERE execution_id=? AND id=?",
            (execution_id, receipt_id),
        ).fetchone()
        if row is None:
            raise _not_found()
        payload = _verify_visible_receipt(db, row, execution, scope)
        return payload, _conflict_sources(db, scope, payload)

    @router.get("/executions/{execution_id}/receipts/{receipt_id}/sources/{pin_id}")
    def conflict_source(
        execution_id: str,
        receipt_id: str,
        pin_id: str,
        http: Request,
        actor: Actor = Depends(principal),
    ):
        with context.read(http, actor) as (db, current):
            _, sources = verified_receipt(db, current, execution_id, receipt_id)
            if pin_id not in sources:
                raise _not_found()
            return Response(
                canonical(sources[pin_id]),
                media_type="application/json",
                headers={"Cache-Control": "no-store"},
            )

    @router.get("/executions/{execution_id}/receipts/{receipt_id}")
    def json_receipt(
        execution_id: str, receipt_id: str, http: Request, actor: Actor = Depends(principal)
    ):
        from .receipts import public_receipt

        with context.read(http, actor) as (db, current):
            verified, _ = verified_receipt(db, current, execution_id, receipt_id)
            payload = public_receipt(verified)
            # These are the exact bytes hashed by the PDF's JSON SHA-256 field.
            return Response(
                canonical(payload),
                media_type="application/json",
                headers={"Cache-Control": "no-store"},
            )

    @router.get("/executions/{execution_id}/receipts/{receipt_id}/pdf")
    def pdf_receipt(
        execution_id: str, receipt_id: str, http: Request, actor: Actor = Depends(principal)
    ):
        from .receipts import receipt_report

        with context.read(http, actor) as (db, current):
            payload, _ = verified_receipt(db, current, execution_id, receipt_id)
            report = receipt_report(db, payload)
            if report is None:
                raise CopilotError(409, "REPORT_NOT_READY", "The receipt PDF is not ready")
            pdf, checksum = report
            etag = f'"{checksum}"'
            headers = {"ETag": etag, "Cache-Control": "no-store"}
            if any(
                tag.strip().removeprefix("W/") in (etag, "*")
                for tag in http.headers.get("if-none-match", "").split(",")
            ):
                return Response(status_code=304, headers=headers)
            headers["Content-Disposition"] = (
                f'attachment; filename="opspilot-receipt-{receipt_id}.pdf"'
            )
            return Response(pdf, media_type="application/pdf", headers=headers)
