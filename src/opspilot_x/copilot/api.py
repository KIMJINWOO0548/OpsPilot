"""Authenticated Phase 1 routes for local change requests and dry runs."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from ..evidence_store import authorized_evidence
from ..schema import Actor
from .impact import (
    compare_observations,
    compute_dry_run,
    dry_run_digest,
    dry_run_expiry,
    load_impact_snapshot,
)
from .store import (
    SPEC,
    VISIBLE_NODES,
    create_change_request,
    current_target,
    idempotent_result,
    load_dry_run,
    node_from_row,
    publish_dry_run,
    record_idempotency,
    request_clocks,
    request_or_404,
    request_spec,
    scope_params,
)
from .types import (
    CLAIM_KEY,
    POLICY_VERSION,
    Clocks,
    CopilotError,
    CreateChange,
    DryRunCommand,
    DryRunResult,
    ImpactLimits,
    digest,
    utc_text,
)

IdempotencyKey = Annotated[str, Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


class CopilotRoute(APIRoute):
    def get_route_handler(self):
        existing = super().get_route_handler()

        async def handle(request):
            try:
                return await existing(request)
            except CopilotError as exc:
                return JSONResponse(
                    {"detail": {"code": exc.code, "message": exc.message}}, status_code=exc.status
                )
            except sqlite3.OperationalError as exc:
                if getattr(exc, "sqlite_errorcode", 0) & 255 not in (
                    sqlite3.SQLITE_BUSY,
                    sqlite3.SQLITE_LOCKED,
                ):
                    raise
                return JSONResponse(
                    {"detail": {"code": "WORKSPACE_BUSY", "message": "Retry with the same key"}},
                    status_code=503,
                    headers={"Retry-After": "1"},
                )

        return handle


def allowed_local_peer(request: Request, allow_test_client: bool) -> bool:
    forwarded_headers = {
        "forwarded",
        "x-forwarded-for",
        "x-forwarded-host",
        "x-forwarded-proto",
        "x-forwarded-port",
        "x-real-ip",
    }
    if request.client is None or forwarded_headers.intersection(request.headers):
        return False
    host = request.client.host
    if allow_test_client and host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class CopilotContext:
    def __init__(self, connection, principal, live_actor, clock, phase, limits):
        self.connection = connection
        self.principal = principal
        self.live_actor = live_actor
        self.clock = clock
        self.phase = phase
        self.limits = limits

    def now(self) -> datetime:
        stamp = self.clock()
        return (datetime.fromisoformat(stamp) if isinstance(stamp, str) else stamp).astimezone(
            timezone.utc
        )

    @contextmanager
    def read(self, http: Request, actor: Actor):
        with self.connection() as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            yield db, self.live_actor(db, http, actor)

    @contextmanager
    def write(self, http: Request, actor: Actor):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db, self.live_actor(db, http, actor)

    def request(self, db, actor, request_id):
        row = request_or_404(db, actor, request_id)
        spec, clocks = request_spec(row), request_clocks(row)
        self.require_target(db, actor, spec, clocks)
        return row

    def require_target(self, db, actor, spec, clocks):
        if (
            current_target(db, actor, spec, clocks.knownAsOf, effective_at=clocks.effectiveAt)
            is None
        ):
            raise CopilotError(404, "NOT_FOUND", "Change target not found")

    def visible_result(self, db, actor, request, simulation_id=None) -> DryRunResult | None:
        previous = load_dry_run(db, request["id"], simulation_id or request["latest_simulation_id"])
        if previous is None:
            return None
        spec, clocks = request_spec(request), request_clocks(request)
        snapshot = load_impact_snapshot(db, actor, spec, clocks, self.limits)
        if previous["scope_digest"] != snapshot.scope_digest:
            return None
        try:
            result = DryRunResult.model_validate_json(previous["result_json"])
            computed = utc_text(result.computedAt)
            expected_expiry = dry_run_expiry(snapshot, result.scenarioFindings, result.computedAt)
        except (OverflowError, ValueError):
            return None
        if (
            result.simulationDigest != dry_run_digest(result)
            or result.simulationId != previous["id"]
            or result.inputSnapshot != snapshot.scope_digest
            or result.requestId != request["id"]
            or result.requestRevision != request["request_revision"]
            or result.clocks != clocks
            or computed != previous["created_at"]
            or result.validUntil != expected_expiry
        ):
            return None
        return result

    def detail(self, db, actor, request, http=None):
        result = self.visible_result(db, actor, request)
        now = self.now()
        detached = request["latest_simulation_id"] is not None and result is None
        allowed = ["RUN_DRY_RUN"] if request["state"] == "REVIEW_PENDING" else []
        reasons = (
            ["REVIEW_REFRESH_REQUIRED"] if detached else list(result.reasonCodes) if result else []
        )
        if result and now >= result.validUntil:
            reasons.append("SIMULATION_EXPIRED")
        detail = {
            **request_head(request),
            "requesterRef": request["owner_user"],
            "dryRun": result,
            "dryRunStatus": "REVIEW_REFRESH_REQUIRED"
            if detached
            else result.coverage
            if result
            else "NOT_RUN",
            "reviewGate": "PENDING_REVIEW"
            if result
            and result.coverage == "COMPLETE"
            and not {"EIE_REVIEW_REQUIRED", "SIMULATION_EXPIRED"}.intersection(reasons)
            else "HOLD",
            "allowedActions": allowed,
            "reasonCodes": reasons,
        }
        if self.phase >= 2:
            from .review import review_detail

            return review_detail(self, db, actor, request, detail, now, http)
        return detail


def request_head(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "spec": request_spec(row),
        **request_clocks(row).model_dump(mode="json"),
        "createdAt": row["created_at"],
        "requestRevision": row["request_revision"],
        "reviewVersion": row["review_version"],
        "state": row["state"],
    }


def decode_cursor(cursor: str | None) -> tuple[str, str]:
    if cursor is None:
        return "", ""
    try:
        pair = json.loads(base64.urlsafe_b64decode(cursor).decode("utf-8"))
        if (
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(item, str) and item for item in pair)
        ):
            datetime.fromisoformat(pair[0])
            return pair[0], pair[1]
    except (ValueError, TypeError):
        pass
    raise CopilotError(422, "INVALID_CURSOR", "Invalid changes cursor")


def mount_copilot(
    app, *, connection, principal, live_actor, clock, phase, limits=None, allow_test_client=False
):
    if phase == 0:
        return None
    context = CopilotContext(
        connection, principal, live_actor, clock, phase, limits or ImpactLimits()
    )

    def local_only(http: Request):
        if not allowed_local_peer(http, allow_test_client):
            raise CopilotError(404, "NOT_FOUND", "Not found")

    router = APIRouter(
        prefix="/api/v2", route_class=CopilotRoute, dependencies=[Depends(local_only)]
    )

    @router.get("/capabilities")
    def capabilities(http: Request, actor: Actor = Depends(principal)):
        with context.read(http, actor) as (_, current):
            enabled = (
                ["CREATE_REQUEST", "RUN_DRY_RUN"]
                if current.role in ("engineer", "approver")
                else []
            )
            if phase >= 2 and current.role == "approver":
                enabled.append("REVIEW")
            if phase == 3 and current.role == "approver":
                enabled.append("START_EXECUTION")
            return {
                "phase": phase,
                "version": POLICY_VERSION,
                "enabledActions": enabled,
            }

    @router.get("/catalog")
    def catalog(http: Request, actor: Actor = Depends(principal)):
        with context.read(http, actor) as (db, current):
            now = context.now()
            params = scope_params(current, "A-103", Clocks(effectiveAt=now, knownAsOf=now))
            items = []
            for row in db.execute(
                "SELECT * FROM (" + VISIBLE_NODES + ") WHERE version_rank=1 "
                "AND operation_id IS NOT NULL ORDER BY ref",
                params,
            ):
                node = node_from_row(row)
                kind = {"settings": "CONFIG", "rows": "SQL", "permissions": "PERMISSION"}[node.unit]
                items.append(
                    {
                        "kind": kind,
                        "operationId": node.operation_id,
                        "targetRef": node.ref,
                        "assetId": node.asset_id,
                        "claimKeys": [CLAIM_KEY],
                        "params": node.value,
                    }
                )
            return {"items": items}

    @router.post("/change-requests", status_code=201)
    def register(
        body: CreateChange,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        spec = SPEC.validate_python(body.model_dump(exclude={"effectiveAt", "knownAsOf"}))
        clocks = Clocks(effectiveAt=body.effectiveAt, knownAsOf=body.knownAsOf)
        now = context.now()
        if clocks.knownAsOf > now:
            raise CopilotError(422, "FUTURE_OBSERVATION", "Observation cannot be in the future")
        input_digest = digest(body.model_dump(mode="json"))
        with context.write(http, actor) as (db, current):
            if current.role not in ("engineer", "approver"):
                raise CopilotError(403, "CREATE_FORBIDDEN", "Role cannot create changes")
            context.require_target(db, current, spec, clocks)
            previous = idempotent_result(db, current, "REGISTER", "", idempotency_key, input_digest)
            if previous:
                row = context.request(db, current, previous)
            else:
                row = create_change_request(db, current, spec, clocks, now)
                record_idempotency(
                    db, current, "REGISTER", "", idempotency_key, input_digest, row["id"]
                )
            return context.detail(db, current, row, http)

    @router.get("/change-requests")
    def list_changes(
        http: Request,
        cursor: str | None = Query(None, max_length=300),
        limit: int = Query(20, ge=1, le=50),
        actor: Actor = Depends(principal),
    ):
        after_time, after_id = decode_cursor(cursor)
        with context.read(http, actor) as (db, current):
            rows = db.execute(
                "SELECT * FROM change_requests_v2 WHERE tenant=? AND team=? "
                "AND (owner_user=? OR ?='approver') AND (created_at,id)>(?,?) "
                "ORDER BY created_at,id",
                (current.tenant, current.team, current.user_id, current.role, after_time, after_id),
            )
            visible = []
            for row in rows:
                spec, clocks = request_spec(row), request_clocks(row)
                if current_target(
                    db, current, spec, clocks.knownAsOf, effective_at=clocks.effectiveAt
                ):
                    visible.append(row)
                if len(visible) > limit:
                    break
            encoded = None
            if len(visible) > limit:
                boundary = visible[limit - 1]
                encoded = base64.urlsafe_b64encode(
                    json.dumps([boundary["created_at"], boundary["id"]]).encode(),
                ).decode()
            return {"items": [request_head(row) for row in visible[:limit]], "nextCursor": encoded}

    @router.get("/change-requests/{request_id}")
    def get_change(request_id: str, http: Request, actor: Actor = Depends(principal)):
        with context.read(http, actor) as (db, current):
            return context.detail(db, current, context.request(db, current, request_id), http)

    @router.post("/change-requests/{request_id}/dry-runs", status_code=201)
    def dry_run(
        request_id: str,
        body: DryRunCommand,
        http: Request,
        idempotency_key: IdempotencyKey,
        actor: Actor = Depends(principal),
    ):
        input_digest = digest(body.model_dump())

        def prior_result(db, current, row):
            previous = idempotent_result(
                db, current, "DRY_RUN", request_id, idempotency_key, input_digest
            )
            if previous:
                result = context.visible_result(db, current, row, previous)
                if result is None:
                    raise CopilotError(
                        409, "REVIEW_REFRESH_REQUIRED", "Recalculate impact for the current scope"
                    )
                return result
            return None

        with context.read(http, actor) as (db, current):
            row = context.request(db, current, request_id)
            if previous := prior_result(db, current, row):
                return previous
            if row["request_revision"] != body.requestRevision or row["state"] != "REVIEW_PENDING":
                raise CopilotError(409, "STALE_REQUEST", "Refresh the change request")
            spec, clocks = request_spec(row), request_clocks(row)
            snapshot = load_impact_snapshot(db, current, spec, clocks, context.limits)
        result = compute_dry_run(
            snapshot,
            spec,
            context.limits,
            request_id=request_id,
            request_revision=body.requestRevision,
            now=context.now(),
        )
        with context.write(http, actor) as (db, current):
            fresh = context.request(db, current, request_id)
            if previous := prior_result(db, current, fresh):
                return previous
            if (
                fresh["request_revision"] != row["request_revision"]
                or fresh["review_version"] != row["review_version"]
                or load_impact_snapshot(db, current, spec, clocks, context.limits).scope_digest
                != snapshot.scope_digest
            ):
                raise CopilotError(
                    409, "REVIEW_REFRESH_REQUIRED", "Recalculate impact for the current scope"
                )
            publish_dry_run(db, fresh, snapshot.scope_digest, result)
            record_idempotency(
                db,
                current,
                "DRY_RUN",
                request_id,
                idempotency_key,
                input_digest,
                result.simulationId,
            )
            return result

    @router.get("/change-requests/{request_id}/comparison")
    def comparison(
        request_id: str,
        http: Request,
        known_as_of: str = Query(alias="knownAsOf", min_length=1, max_length=50),
        actor: Actor = Depends(principal),
    ):
        with context.read(http, actor) as (db, current):
            row = context.request(db, current, request_id)
            clocks = request_clocks(row)
            try:
                second_cutoff = Clocks(
                    effectiveAt=clocks.effectiveAt, knownAsOf=known_as_of
                ).knownAsOf
            except ValueError as exc:
                raise CopilotError(
                    422, "INVALID_OBSERVATION", "Choose an offset-aware observation"
                ) from exc
            if not clocks.knownAsOf <= second_cutoff <= context.now():
                raise CopilotError(
                    422, "INVALID_OBSERVATION", "Choose a known observation at or after the request"
                )
            return compare_observations(db, current, request_spec(row), clocks, second_cutoff)

    @router.get("/change-requests/{request_id}/sources/{source_pin}")
    def source(request_id: str, source_pin: str, http: Request, actor: Actor = Depends(principal)):
        with context.read(http, actor) as (db, current):
            row = context.request(db, current, request_id)
            result = context.visible_result(db, current, row)
            if result is not None:
                candidates = [
                    (pin, result.clocks.knownAsOf)
                    for scenario in result.scenarioFindings
                    for pin in scenario.pins
                    if pin.pinId == source_pin
                ]
                if not candidates and phase >= 2:
                    from .review import inspect_review

                    now = context.now()
                    try:
                        view = inspect_review(context, db, current, row, result, now)
                        trace = view.policy_trace(request_spec(row))
                    except CopilotError:
                        trace = None
                    if trace is not None:
                        candidates = [
                            (pin, point.knownAsOf)
                            for point in (trace.requested, trace.reobserved, trace.current)
                            for pin in point.pins
                            if pin.pinId == source_pin
                        ]
                for pin, cutoff in candidates[:1]:
                    for item in authorized_evidence(
                        "",
                        current,
                        request_spec(row).assetId,
                        cutoff,
                        connection=db,
                        evidence_id=pin.evidenceId,
                    ):
                        if (
                            item.source_version == pin.sourceVersion
                            and item.checksum == pin.checksum
                            and hashlib.sha256(item.text.encode("utf-8")).hexdigest()
                            == pin.checksum
                        ):
                            return {**pin.model_dump(mode="json"), "text": item.text}
            raise CopilotError(404, "NOT_FOUND", "Source not found")

    if phase >= 2:
        from .review import initialize_review, mount_review

        with connection() as db:
            initialize_review(db)
        mount_review(router, context)
    if phase >= 3:
        from .execution import initialize_execution, mount_execution

        with connection() as db:
            initialize_execution(db)
        mount_execution(router, context)
    app.include_router(router)
    return context
