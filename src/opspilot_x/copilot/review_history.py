"""A bounded projection of review transitions for the currently visible dry run."""

from __future__ import annotations

import json
import re
from datetime import datetime

from ..schema import Actor
from .impact import ImpactSnapshot
from .review import (
    APPROVAL_ACTIONS,
    _active_approver_generation,
    eligible_reviewer,
    load_verified_bundle,
)
from .store import workspace_identity
from .types import CopilotError, DryRunResult, canonical, digest, utc_text

_LIMIT = 20
_BINDING = {"workspaceId", "simulationId", "simulationDigest", "reviewScope", "reason"}
_CHANGES = ("HANDOVER", "REOPEN", "CANCEL")


def review_scope(snapshot: ImpactSnapshot) -> str:
    """Bind private notes to visible inputs at review time, independent of clock ticks."""
    return digest(
        {
            "topology": snapshot.topology_digest,
            "history": snapshot.history.model_dump(mode="json"),
            "evidence": sorted(
                (item.evidence_id, item.source_version, item.checksum) for item in snapshot.evidence
            ),
        }
    )


def _stamp(value: str) -> bool:
    try:
        return utc_text(datetime.fromisoformat(value)) == value
    except (TypeError, ValueError, OverflowError):
        return False


def _bound_detail(row, result, workspace):
    """Require the writer's canonical encoding, including unique keys and exact field types."""
    raw = row["event_detail"]
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or canonical(data).encode("utf-8") != raw:
            return None
    except (ValueError, TypeError, RecursionError, OverflowError):
        return None
    if (
        data.get("workspaceId") != workspace
        or data.get("simulationId") != result.simulationId
        or data.get("simulationDigest") != result.simulationDigest
        or not _stamp(row["occurred_at"])
    ):
        return None
    scope = data.get("reviewScope")
    if scope is not None and (
        not isinstance(scope, str) or not re.fullmatch("[0-9a-f]{64}", scope)
    ):
        return None
    kind = row["kind"]
    reason = data.get("reason")
    if reason is not None or kind not in APPROVAL_ACTIONS:
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            return None
    expected = _BINDING
    if kind in APPROVAL_ACTIONS:
        expected = expected | {"approvalId", "approvalDigest"}
        if not row["id"] or (
            row["id"] != data.get("approvalId")
            or row["approval_digest"] != data.get("approvalDigest")
        ):
            return None
    elif kind in _CHANGES:
        expected = expected | {"assigneeRef", "approvalRevoked"}
        if data.get("approvalRevoked") is not bool(row["was_revoked"]):
            return None
        assigned = data.get("assigneeRef")
        if kind == "HANDOVER" and assigned is None:
            return None
        if assigned is not None and (not isinstance(assigned, str) or not 1 <= len(assigned) <= 80):
            return None
    return data if data.keys() == expected else None


def _approval_snapshot(row, result):
    if (
        row["approver_ref"] != row["actor_ref"]
        or row["created_at"] != row["occurred_at"]
        or (
            row["revoked_at"] is not None
            and (not _stamp(row["revoked_at"]) or row["revoked_at"] < row["created_at"])
        )
    ):
        return None
    try:
        bundle = load_verified_bundle(row, allow_revoked=True)
    except CopilotError:
        return None
    if (
        bundle.action != row["kind"]
        or bundle.reviewedVersion + 1 != bundle.reviewVersion
        or bundle.requestRevision != result.requestRevision
        or bundle.simulationId != result.simulationId
        or bundle.simulationDigest != result.simulationDigest
        or bundle.expiresAt != result.validUntil
    ):
        return None
    return {
        "action": bundle.action,
        "conditions": bundle.conditions.model_dump(),
        "createdAt": row["created_at"],
        "expiresAt": row["expires_at"],
        "revokedAt": row["revoked_at"],
    }


def review_history(
    db, actor: Actor, request, result: DryRunResult | None, current: ImpactSnapshot | None
) -> dict:
    """Called inside the same authorized transaction as request and visible_result."""
    reviewer = eligible_reviewer(request, actor)
    if (
        result is None
        or result.requestId != request["id"]
        or result.requestRevision != request["request_revision"]
        or result.simulationId != request["latest_simulation_id"]
        or (actor.tenant, actor.team) != (request["tenant"], request["team"])
        or (actor.user_id != request["owner_user"] and not reviewer)
    ):
        return {"items": [], "truncated": False}
    scope = None
    if (
        reviewer
        and current is not None
        and not current.truncated
        and current.actor == actor
        and actor.user_id == request["assignee"]
        and request["assignee_generation"] is not None
        and request["assignee_generation"]
        == _active_approver_generation(db, request, actor.user_id)
    ):
        scope = review_scope(current)

    # Limit candidate rows before decoding JSON. The public projection never includes raw
    # details, session identifiers, source pins or the internal approval bundle.
    rows = db.execute(
        """
        SELECT e.review_version AS version, e.kind, e.actor_ref, e.occurred_at,
               CASE WHEN typeof(e.detail_json)='text' AND length(CAST(e.detail_json AS BLOB)) <= 8192
                    THEN CAST(e.detail_json AS BLOB) END AS event_detail,
               prior.id IS NOT NULL AS was_revoked, a.id, a.request_id,
               a.reviewed_version, a.review_version, a.approver_ref, a.account_generation,
               a.simulation_id, a.simulation_digest, a.approval_digest, a.policy_version,
               a.target_revision, CAST(a.bundle_json AS BLOB) AS bundle_json,
               a.created_at, a.expires_at, a.revoked_at
        FROM review_events_v2 e
        JOIN users u ON u.user_id=e.actor_ref AND u.tenant=? AND u.team=? AND u.disabled=0
        LEFT JOIN approvals_v2 a ON a.request_id=e.request_id AND a.review_version=e.review_version
            AND length(CAST(a.bundle_json AS BLOB)) <= 65536
        LEFT JOIN approvals_v2 prior ON prior.request_id=e.request_id
            AND prior.review_version=e.review_version-1 AND prior.revoked_at=e.occurred_at
        WHERE e.request_id=? AND e.review_version BETWEEN 2 AND ?
          AND typeof(e.review_version)='integer'
          AND ((e.kind='CANCEL' AND e.actor_ref=?) OR
               (u.role='approver' AND e.actor_ref<>? AND e.kind IN
                ('HANDOVER','REOPEN','DEFER','REJECT','APPROVE','APPROVE_WITH_CONDITIONS')))
        ORDER BY e.review_version DESC, e.rowid DESC LIMIT ?
        """,
        (
            actor.tenant,
            actor.team,
            request["id"],
            request["review_version"],
            request["owner_user"],
            request["owner_user"],
            _LIMIT + 1,
        ),
    )
    workspace = workspace_identity(db)
    bound = [(row, data) for row in rows if (data := _bound_detail(row, result, workspace))]
    assignees = [
        data["assigneeRef"]
        for row, data in bound
        if row["kind"] == "HANDOVER" and scope is not None and data["reviewScope"] == scope
    ]
    active = set()
    if assignees:
        active = {
            user[0]
            for user in db.execute(
                "SELECT user_id FROM users WHERE user_id IN (SELECT value FROM json_each(?)) "
                "AND tenant=? AND team=? AND role='approver' AND disabled=0 AND user_id<>?",
                (canonical(assignees), actor.tenant, actor.team, request["owner_user"]),
            )
        }
    items = []
    for row, data in bound:
        kind = row["kind"]
        item = {"reviewVersion": row["version"], "kind": kind, "occurredAt": row["occurred_at"]}
        if scope is not None and data["reviewScope"] == scope:
            if kind == "HANDOVER":
                assignee = data["assigneeRef"]
                if assignee not in active:
                    continue
                item["assigneeRef"] = assignee
            if kind in APPROVAL_ACTIONS:
                snapshot = _approval_snapshot(row, result)
                if snapshot is None:
                    continue
                item["approval"] = snapshot
            if kind in _CHANGES:
                item["approvalRevoked"] = data["approvalRevoked"]
            if data["reason"]:
                item["reason"] = data["reason"]
            item["actorRef"] = row["actor_ref"]
        items.append(item)
    return {"items": items[:_LIMIT], "truncated": len(items) > _LIMIT}
