"""Version-bound independent review for the synthetic copilot."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import uuid4

from fastapi import Depends, Request
from pydantic import Field, model_validator

from .. import auth
from ..schema import Actor, Analysis
from .api import IdempotencyKey
from .impact import ImpactSnapshot, analysis_for, load_impact_snapshot
from .policy_trace import PolicyTrace, policy_point
from .risk import RiskAssessment, assess_risk
from .store import idempotent_result, record_idempotency, request_clocks, request_spec
from .types import (
    POLICY_VERSION,
    ChangeSpec,
    Clocks,
    CopilotError,
    DryRunResult,
    Input,
    canonical,
    digest,
    utc_text,
)

CHECKLIST_ID = "high-risk-v1"
CHECKLIST_ITEMS = ("impact-scope", "policy-evidence", "rollback-bounds")
APPROVAL_ACTIONS = ("APPROVE", "APPROVE_WITH_CONDITIONS")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS review_attestations_v2 (
    request_id TEXT NOT NULL REFERENCES change_requests_v2(id), review_version INTEGER NOT NULL,
    definition_id TEXT NOT NULL, item_id TEXT NOT NULL, approver_ref TEXT NOT NULL,
    session_ref TEXT NOT NULL, account_generation INTEGER NOT NULL, simulation_digest TEXT NOT NULL,
    policy_version TEXT NOT NULL, attested_at TEXT NOT NULL,
    PRIMARY KEY (request_id,review_version,definition_id,item_id,approver_ref)
);
CREATE TABLE IF NOT EXISTS approvals_v2 (
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES change_requests_v2(id),
    reviewed_version INTEGER NOT NULL, review_version INTEGER NOT NULL, approver_ref TEXT NOT NULL,
    session_ref TEXT NOT NULL, account_generation INTEGER NOT NULL, simulation_id TEXT NOT NULL,
    simulation_digest TEXT NOT NULL, approval_digest TEXT NOT NULL, policy_version TEXT NOT NULL,
    target_revision INTEGER NOT NULL, bundle_json TEXT NOT NULL, created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL, revoked_at TEXT,
    UNIQUE(request_id,review_version)
);
CREATE UNIQUE INDEX IF NOT EXISTS approvals_v2_current ON approvals_v2(request_id)
    WHERE revoked_at IS NULL;
CREATE TABLE IF NOT EXISTS review_events_v2 (
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES change_requests_v2(id),
    review_version INTEGER NOT NULL, kind TEXT NOT NULL, actor_ref TEXT NOT NULL,
    occurred_at TEXT NOT NULL, detail_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS review_events_v2_request ON review_events_v2(request_id,occurred_at,id);
"""


class Conditions(Input):
    activeTtlSeconds: int = Field(default=600, ge=30, le=3600, strict=True)
    observationWindowSeconds: int = Field(default=60, ge=1, le=3600, strict=True)
    observationTimeoutSeconds: int = Field(default=180, ge=1, le=3600, strict=True)
    minimumSamples: int = Field(default=20, ge=1, le=200, strict=True)
    errorThresholdBps: int | None = Field(default=500, ge=0, le=10000, strict=True)
    conflictThreshold: int | None = Field(default=0, ge=0, le=100, strict=True)

    @model_validator(mode="after")
    def window_within_bounds(self):
        if self.observationWindowSeconds > min(
            self.observationTimeoutSeconds, self.activeTtlSeconds
        ):
            raise ValueError(
                "The observation window must fit the observation timeout and active TTL"
            )
        return self


class ReviewBinding(Input):
    requestRevision: int = Field(ge=1, strict=True)
    reviewVersion: int = Field(ge=1, strict=True)
    simulationId: str = Field(min_length=1, max_length=80)
    simulationDigest: str = Field(pattern=r"^[0-9a-f]{64}$")


class AttestCommand(ReviewBinding):
    checklistDefinitionId: Literal["high-risk-v1"]
    itemId: Literal["impact-scope", "policy-evidence", "rollback-bounds"]


class ReviewCommand(ReviewBinding):
    action: Literal["APPROVE", "APPROVE_WITH_CONDITIONS", "REJECT", "DEFER"]
    reason: str | None = Field(default=None, min_length=1, max_length=1000)
    conditions: Conditions | None = None

    @model_validator(mode="after")
    def relevant_decision_fields(self):
        if self.action in ("REJECT", "DEFER") and not self.reason:
            raise ValueError("This decision requires a reason")
        if self.action != "APPROVE_WITH_CONDITIONS" and self.conditions is not None:
            raise ValueError("Conditions are only accepted for a conditional approval")
        return self


class ChangeReviewCommand(ReviewBinding):
    reason: str = Field(min_length=1, max_length=1000)


class HandoverCommand(ChangeReviewCommand):
    assigneeRef: str = Field(min_length=1, max_length=80)


class ApprovalBundle(Input):
    requestId: str
    requestRevision: int
    reviewedVersion: int
    reviewVersion: int
    approverRef: str
    accountGeneration: int
    simulationId: str
    simulationDigest: str
    policyVersion: str
    targetRef: str
    targetRevision: int
    assetId: str
    operationId: str
    before: dict
    after: dict
    conditions: Conditions
    action: Literal["APPROVE", "APPROVE_WITH_CONDITIONS"]
    attestations: list[str]
    evidenceSignature: str
    createdAt: datetime
    expiresAt: datetime


@dataclass(frozen=True)
class ReviewContext:
    risk: RiskAssessment
    historical: ImpactSnapshot
    current: ImpactSnapshot
    previous: Analysis
    analysis: Analysis
    signature: str
    blockers: tuple[str, ...]

    def policy_trace(self, spec: ChangeSpec) -> PolicyTrace:
        # Isolate what changed through later discovery, then through business time.
        clocks = Clocks(
            effectiveAt=self.historical.clocks.effectiveAt, knownAsOf=self.current.clocks.knownAsOf
        )
        reobserved = analysis_for(
            self.current.actor, spec, spec.claimKeys[0], clocks, self.current.evidence
        )
        return PolicyTrace(
            requested=policy_point(self.previous, self.historical.evidence),
            reobserved=policy_point(reobserved, self.current.evidence),
            current=policy_point(self.analysis, self.current.evidence),
        )


def initialize_review(db) -> None:
    db.executescript(_SCHEMA)


def _signature(analysis: Analysis) -> str:
    return digest(
        {
            "state": analysis.state,
            "action": analysis.recommended_action,
            "pins": [
                [item.evidence_id, item.source_version, item.checksum]
                for item in analysis.citations
            ],
        }
    )


def inspect_review(
    context, db, actor: Actor, request, result: DryRunResult, now: datetime
) -> ReviewContext:
    spec, clocks = request_spec(request), request_clocks(request)
    historical = load_impact_snapshot(db, actor, spec, clocks, context.limits)
    current_clocks = Clocks(effectiveAt=now, knownAsOf=now)
    current = load_impact_snapshot(db, actor, spec, current_clocks, context.limits)
    claim = spec.claimKeys[0]
    analysis = analysis_for(actor, spec, claim, current_clocks, current.evidence)
    previous = analysis_for(actor, spec, claim, clocks, historical.evidence)
    signature = _signature(analysis)
    blockers = []
    if not (
        0 <= (now - clocks.effectiveAt).total_seconds() <= 3600
        and 0 <= (now - clocks.knownAsOf).total_seconds() <= 3600
        and result.computedAt <= now < result.validUntil
    ):
        blockers.append("SIMULATION_EXPIRED")
    if signature != _signature(previous):
        blockers.append("CURRENT_EVIDENCE_CHANGED")
    if (
        current.target.revision != historical.target.revision
        or current.target.value != historical.target.value
    ):
        blockers.append("TARGET_CHANGED")
    if current.topology_digest != historical.topology_digest:
        blockers.append("DEPENDENCIES_CHANGED")
    if current.history != historical.history:
        blockers.append("EXECUTION_HISTORY_CHANGED")
    if current.truncated or historical.truncated:
        blockers.append("INCOMPLETE_IMPACT")
    if result.policyVersion != POLICY_VERSION:
        blockers.append("POLICY_CHANGED")
    risk = assess_risk(
        result,
        analysis,
        critical_asset=current.target.critical,
        blockers=tuple(blockers),
        current_evidence=current.evidence,
    )
    return ReviewContext(risk, historical, current, previous, analysis, signature, tuple(blockers))


def approval_by_id(db, request_id: str, approval_id: str):
    return db.execute(
        "SELECT * FROM approvals_v2 WHERE request_id=? AND id=?", (request_id, approval_id)
    ).fetchone()


def active_approval(db, request_id: str):
    return db.execute(
        "SELECT * FROM approvals_v2 WHERE request_id=? AND revoked_at IS NULL", (request_id,)
    ).fetchone()


def load_verified_bundle(row, *, allow_revoked: bool = False) -> ApprovalBundle:
    if row is None or (row["revoked_at"] is not None and not allow_revoked):
        raise CopilotError(409, "APPROVAL_UNAVAILABLE", "A current approval is required")
    try:
        bundle = ApprovalBundle.model_validate_json(row["bundle_json"])
        matches = (
            digest(bundle.model_dump(mode="json")) == row["approval_digest"]
            and bundle.requestId == row["request_id"]
            and bundle.reviewVersion == row["review_version"]
            and bundle.reviewedVersion == row["reviewed_version"]
            and bundle.approverRef == row["approver_ref"]
            and bundle.accountGeneration == row["account_generation"]
            and bundle.simulationId == row["simulation_id"]
            and bundle.simulationDigest == row["simulation_digest"]
            and bundle.policyVersion == row["policy_version"]
            and bundle.targetRevision == row["target_revision"]
            and utc_text(bundle.createdAt) == row["created_at"]
            and utc_text(bundle.expiresAt) == row["expires_at"]
        )
    except (ValueError, OverflowError):
        matches = False
    if not matches:
        raise CopilotError(409, "APPROVAL_UNAVAILABLE", "Approval evidence does not match")
    return bundle


def eligible_reviewer(request, actor: Actor) -> bool:
    return (
        actor.role == "approver"
        and actor.user_id != request["owner_user"]
        and actor.tenant == request["tenant"]
        and actor.team == request["team"]
    )


def _active_approver_generation(db, request, user_id):
    row = db.execute(
        "SELECT session_version FROM users WHERE tenant=? AND team=? AND user_id=? "
        "AND role='approver' AND disabled=0",
        (request["tenant"], request["team"], user_id),
    ).fetchone()
    return row[0] if row else None


def _reviewer(db, request, actor, *, allow_unassigned=False):
    if not eligible_reviewer(request, actor):
        raise CopilotError(403, "INDEPENDENT_REVIEW_REQUIRED", "Independent team approver required")
    assignee = request["assignee"]
    generation = _active_approver_generation(db, request, actor.user_id)
    if generation is None or (
        assignee is not None
        and not allow_unassigned
        and (assignee != actor.user_id or request["assignee_generation"] != generation)
    ):
        raise CopilotError(403, "ASSIGNED_REVIEW_REQUIRED", "Current assigned approver required")
    return generation


def guard_current_approval(
    context, db, actor: Actor, request, approval, now: datetime
) -> ApprovalBundle:
    bundle = load_verified_bundle(approval)
    generation = _reviewer(db, request, actor)
    if (
        request["state"] != "APPROVED"
        or bundle.policyVersion != POLICY_VERSION
        or request["review_version"] != bundle.reviewVersion
        or request["request_revision"] != bundle.requestRevision
        or actor.user_id != bundle.approverRef
        or generation != bundle.accountGeneration
        or now >= bundle.expiresAt
    ):
        raise CopilotError(409, "APPROVAL_STALE", "Approval must be renewed before applying")
    result = context.visible_result(db, actor, request, bundle.simulationId)
    if result is None or result.simulationDigest != bundle.simulationDigest:
        raise CopilotError(409, "APPROVAL_STALE", "Approval no longer matches visible impact")
    view = inspect_review(context, db, actor, request, result, now)
    target = view.current.target
    spec = request_spec(request)
    if (
        view.risk.recommendation != bundle.action
        or (view.risk.riskLevel == "High" and not set(CHECKLIST_ITEMS) <= set(bundle.attestations))
        or target.revision != bundle.targetRevision
        or target.ref != bundle.targetRef
        or target.asset_id != bundle.assetId
        or target.operation_id != bundle.operationId
        or target.value != bundle.before
        or spec.params.model_dump() != bundle.after
        or view.signature != bundle.evidenceSignature
    ):
        raise CopilotError(409, "APPROVAL_STALE", "Current evidence or target changed")
    return bundle


def _attested(
    db, request, session: auth.SessionIdentity | None, result: DryRunResult | None, now: datetime
) -> set[str]:
    if session is None or result is None:
        return set()
    return {
        row[0]
        for row in db.execute(
            "SELECT item_id FROM review_attestations_v2 WHERE request_id=? AND review_version=? "
            "AND definition_id=? AND approver_ref=? AND session_ref=? AND account_generation=? "
            "AND simulation_digest=? AND policy_version=? AND attested_at<=?",
            (
                request["id"],
                request["review_version"],
                CHECKLIST_ID,
                session.actor.user_id,
                session.reference,
                session.account_generation,
                result.simulationDigest,
                POLICY_VERSION,
                utc_text(now),
            ),
        )
    }


def _approval_view(row):
    if row is None:
        return None
    try:
        bundle = load_verified_bundle(row)
    except CopilotError:
        return None
    return {
        "id": row["id"],
        "approvalDigest": row["approval_digest"],
        "reviewVersion": bundle.reviewVersion,
        "reviewedVersion": bundle.reviewedVersion,
        "createdAt": bundle.createdAt,
        "expiresAt": bundle.expiresAt,
        "conditions": bundle.conditions,
        "action": bundle.action,
        "approverRef": bundle.approverRef,
    }


def review_detail(context, db, actor, request, detail, now: datetime, http=None):
    result = detail["dryRun"]
    approval = active_approval(db, request["id"])
    actions = list(detail["allowedActions"])
    session = auth.session_identity(db, http.cookies.get(auth.COOKIE)) if http is not None else None
    confirmed = _attested(db, request, session, result, now)
    risk = None
    trace = None
    state = request["state"]
    execution_id = None
    may_change = True
    if context.phase == 3:
        from .execution import (
            can_change_before_effect,
            execution_for_approval,
            guard_target_available,
            scoped_execution,
        )

        if approval is not None:
            execution = execution_for_approval(db, approval["id"])
            may_change = can_change_before_effect(db, execution)
        else:
            execution = db.execute(
                "SELECT id FROM executions_v2 WHERE request_id=? "
                "ORDER BY created_at DESC,id DESC LIMIT 1",
                (request["id"],),
            ).fetchone()
        if execution:
            try:
                scoped_execution(context, db, actor, execution["id"])
                execution_id = execution["id"]
            except CopilotError:
                pass
    if result is not None:
        try:
            view = inspect_review(context, db, actor, request, result, now)
            trace = view.policy_trace(detail["spec"])
            risk = view.risk
        except CopilotError:
            risk = None
    if result is not None and eligible_reviewer(request, actor):
        generation = _active_approver_generation(db, request, actor.user_id)
        assigned = request["assignee"] is None or (
            request["assignee"] == actor.user_id and request["assignee_generation"] == generation
        )
        if state in ("REVIEW_PENDING", "APPROVED") and generation is not None and may_change:
            actions.append("HANDOVER")
        if state in ("REJECTED", "DEFERRED") and assigned:
            actions.append("REOPEN")
        if assigned and state == "REVIEW_PENDING":
            actions.extend(("REJECT", "DEFER"))
            if risk is not None and risk.recommendation in APPROVAL_ACTIONS:
                if risk.riskLevel == "High" and not set(CHECKLIST_ITEMS) <= confirmed:
                    actions.append("CHECKLIST")
                else:
                    actions.append(risk.recommendation)
        if (
            context.phase == 3
            and approval is not None
            and approval["approver_ref"] == actor.user_id
            and session is not None
            and session.reference == approval["session_ref"]
            and state == "APPROVED"
            and execution_id is None
        ):
            try:
                bundle = guard_current_approval(context, db, actor, request, approval, now)
                guard_target_available(db, request, bundle.targetRef)
                actions.append("START_EXECUTION")
            except CopilotError as exc:
                if exc.code == "TARGET_CANARY_LOCKED":
                    detail["reasonCodes"] = [*detail["reasonCodes"], exc.code]
    if (
        result is not None
        and request["owner_user"] == actor.user_id
        and state in ("REVIEW_PENDING", "APPROVED")
        and may_change
    ):
        actions.append("CANCEL")
    detail.update(
        riskAssessment=risk,
        policyTrace=trace,
        checklist={
            "definitionId": CHECKLIST_ID,
            "items": [{"id": item, "confirmed": item in confirmed} for item in CHECKLIST_ITEMS],
        },
        approval=_approval_view(approval) if result is not None else None,
        assigneeRef=request["assignee"],
        allowedActions=actions,
    )
    if context.phase == 3:
        detail["executionId"] = execution_id
    detail["reviewGate"] = risk.reviewGate if risk else "HOLD"
    if (
        risk is not None
        and set(CHECKLIST_ITEMS) <= confirmed
        and risk.reviewGate == "CHECKLIST_REQUIRED"
    ):
        detail["reviewGate"] = "READY"
    if risk is not None:
        detail["reasonCodes"] = list(dict.fromkeys([*detail["reasonCodes"], *risk.reasonCodes]))
    return detail


def _live_session(db, http, actor):
    identity = auth.session_identity(db, http.cookies.get(auth.COOKIE))
    if identity is None or identity.actor != actor:
        raise CopilotError(401, "SESSION_REQUIRED", "Current session required")
    return identity


def _require_binding(context, db, actor, request, command) -> DryRunResult:
    if (
        request["request_revision"] != command.requestRevision
        or request["review_version"] != command.reviewVersion
        or request["latest_simulation_id"] != command.simulationId
    ):
        raise CopilotError(409, "STALE_REVIEW", "Refresh the review before deciding")
    result = context.visible_result(db, actor, request)
    if result is None or result.simulationDigest != command.simulationDigest:
        raise CopilotError(
            409, "REVIEW_REFRESH_REQUIRED", "Recalculate impact for the current scope"
        )
    return result


def _event(db, request, version, actor, kind, now, detail):
    db.execute(
        "INSERT INTO review_events_v2 VALUES(?,?,?,?,?,?,?)",
        (
            uuid4().hex,
            request["id"],
            version,
            kind,
            actor.user_id,
            utc_text(now),
            canonical(detail),
        ),
    )


def _transition(db, request, state, assignee, generation):
    next_version = request["review_version"] + 1
    changed = db.execute(
        "UPDATE change_requests_v2 SET state=?,review_version=?,assignee=?,assignee_generation=? "
        "WHERE id=? AND review_version=?",
        (state, next_version, assignee, generation, request["id"], request["review_version"]),
    )
    if changed.rowcount != 1:
        raise CopilotError(409, "STALE_REVIEW", "Review version changed")
    return next_version


def attest_review(context, db, actor, request, command, now, session):
    _reviewer(db, request, actor)
    result = _require_binding(context, db, actor, request, command)
    if request["state"] != "REVIEW_PENDING":
        raise CopilotError(
            409, "REVIEW_NOT_PENDING", "Only pending reviews can receive confirmation"
        )
    view = inspect_review(context, db, actor, request, result, now)
    if view.risk.riskLevel != "High" or view.risk.recommendation == "HOLD":
        raise CopilotError(
            409, "CHECKLIST_NOT_AVAILABLE", "The checklist cannot release this review"
        )
    if command.itemId not in _attested(db, request, session, result, now):
        db.execute(
            "INSERT INTO review_attestations_v2 VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(request_id,review_version,definition_id,item_id,approver_ref) DO UPDATE SET "
            "session_ref=excluded.session_ref,account_generation=excluded.account_generation,"
            "simulation_digest=excluded.simulation_digest,policy_version=excluded.policy_version,"
            "attested_at=excluded.attested_at",
            (
                request["id"],
                request["review_version"],
                CHECKLIST_ID,
                command.itemId,
                actor.user_id,
                session.reference,
                session.account_generation,
                result.simulationDigest,
                POLICY_VERSION,
                utc_text(now),
            ),
        )
        _event(
            db, request, request["review_version"], actor, "ATTEST", now, {"itemId": command.itemId}
        )


def decide_review(context, db, actor, request, command, now, session):
    generation = _reviewer(db, request, actor)
    result = _require_binding(context, db, actor, request, command)
    if request["state"] != "REVIEW_PENDING":
        raise CopilotError(409, "REVIEW_NOT_PENDING", "Only pending reviews can receive a decision")
    if command.action not in APPROVAL_ACTIONS:
        state = "REJECTED" if command.action == "REJECT" else "DEFERRED"
        version = _transition(db, request, state, actor.user_id, generation)
        _event(db, request, version, actor, command.action, now, {"reason": command.reason})
        return
    view = inspect_review(context, db, actor, request, result, now)
    if view.risk.recommendation != command.action:
        raise CopilotError(
            409, "REVIEW_GATE_BLOCKED", "The requested approval does not satisfy review policy"
        )
    confirms = _attested(db, request, session, result, now)
    if view.risk.riskLevel == "High" and not set(CHECKLIST_ITEMS) <= confirms:
        raise CopilotError(409, "CHECKLIST_REQUIRED", "Confirm each required high-risk check")
    spec = request_spec(request)
    target = view.current.target
    version = _transition(db, request, "APPROVED", actor.user_id, generation)
    bundle = ApprovalBundle(
        requestId=request["id"],
        requestRevision=request["request_revision"],
        reviewedVersion=request["review_version"],
        reviewVersion=version,
        approverRef=actor.user_id,
        accountGeneration=generation,
        simulationId=result.simulationId,
        simulationDigest=result.simulationDigest,
        policyVersion=POLICY_VERSION,
        targetRef=target.ref,
        targetRevision=target.revision,
        assetId=target.asset_id,
        operationId=spec.operationId,
        before=target.value,
        after=spec.params.model_dump(),
        conditions=command.conditions or Conditions(),
        action=command.action,
        attestations=sorted(confirms),
        evidenceSignature=view.signature,
        createdAt=now,
        expiresAt=result.validUntil,
    )
    data = bundle.model_dump(mode="json")
    approval_id = uuid4().hex
    approval_digest = digest(data)
    db.execute(
        "INSERT INTO approvals_v2 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
        (
            approval_id,
            request["id"],
            request["review_version"],
            version,
            actor.user_id,
            session.reference,
            generation,
            result.simulationId,
            result.simulationDigest,
            approval_digest,
            POLICY_VERSION,
            target.revision,
            canonical(data),
            utc_text(now),
            utc_text(bundle.expiresAt),
        ),
    )
    _event(
        db,
        request,
        version,
        actor,
        command.action,
        now,
        {"approvalId": approval_id, "approvalDigest": approval_digest, "reason": command.reason},
    )


def change_review(context, db, actor, request, command, now, action):
    if action == "CANCEL":
        if request["owner_user"] != actor.user_id:
            raise CopilotError(403, "OWNER_REQUIRED", "Only the request owner can cancel")
    else:
        _reviewer(db, request, actor, allow_unassigned=action == "HANDOVER")
    _require_binding(context, db, actor, request, command)
    allowed = ("REJECTED", "DEFERRED") if action == "REOPEN" else ("REVIEW_PENDING", "APPROVED")
    if request["state"] not in allowed:
        raise CopilotError(409, "REVIEW_STATE_CHANGED", "The requested transition is unavailable")
    assign, generation = request["assignee"], request["assignee_generation"]
    if action == "HANDOVER":
        assign = command.assigneeRef
        generation = _active_approver_generation(db, request, assign)
        previous = request["assignee"]
        same_assignment = previous == assign and request["assignee_generation"] == generation
        if generation is None or assign == request["owner_user"] or same_assignment:
            raise CopilotError(409, "ASSIGNEE_UNAVAILABLE", "Choose another eligible team approver")
    approval = active_approval(db, request["id"])
    if approval is not None:
        cancel_execution_for_review = getattr(context, "cancel_execution_for_review", None)
        if cancel_execution_for_review is not None:
            cancel_execution_for_review(db, approval, now)
        db.execute(
            "UPDATE approvals_v2 SET revoked_at=? WHERE id=?", (utc_text(now), approval["id"])
        )
    state = "CANCELED" if action == "CANCEL" else "REVIEW_PENDING"
    version = _transition(db, request, state, assign, generation)
    _event(
        db, request, version, actor, action, now, {"reason": command.reason, "assigneeRef": assign}
    )


def mount_review(router, context):
    principal = context.principal

    def mutate(http, actor, request_id, body, key, action, perform):
        with context.write(http, actor) as (db, current):
            session = _live_session(db, http, current)
            request = context.request(db, current, request_id)
            signature = digest(body.model_dump(mode="json"))
            previous = idempotent_result(db, current, action, request_id, key, signature)
            if previous is None:
                perform(db, current, request, body, context.now(), session)
                record_idempotency(db, current, action, request_id, key, signature, request_id)
                request = context.request(db, current, request_id)
            return context.detail(db, current, request, http)

    @router.post("/change-requests/{request_id}/checklist")
    def checklist(
        request_id: str,
        body: AttestCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        return mutate(
            http,
            actor,
            request_id,
            body,
            idempotency_key,
            "CHECKLIST",
            lambda *args: attest_review(context, *args),
        )

    @router.post("/change-requests/{request_id}/decision")
    def decision(
        request_id: str,
        body: ReviewCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        return mutate(
            http,
            actor,
            request_id,
            body,
            idempotency_key,
            "DECISION",
            lambda *args: decide_review(context, *args),
        )

    def change_route(http, actor, request_id, body, key, action):
        return mutate(
            http,
            actor,
            request_id,
            body,
            key,
            action,
            lambda db, current, request, body, now, _: change_review(
                context, db, current, request, body, now, action
            ),
        )

    @router.post("/change-requests/{request_id}/handover")
    def handover(
        request_id: str,
        body: HandoverCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        return change_route(http, actor, request_id, body, idempotency_key, "HANDOVER")

    @router.post("/change-requests/{request_id}/cancel")
    def cancel(
        request_id: str,
        body: ChangeReviewCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        return change_route(http, actor, request_id, body, idempotency_key, "CANCEL")

    @router.post("/change-requests/{request_id}/reopen")
    def reopen(
        request_id: str,
        body: ChangeReviewCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        return change_route(http, actor, request_id, body, idempotency_key, "REOPEN")
