"""Prove that a pause was a reviewer decision in this workspace before reopening it."""

from .impact import load_impact_snapshot
from .store import current_target, request_clocks, request_spec, workspace_identity


def has_execution(db, request):
    """A Phase 3 workspace may be reopened with only Phase 2 routes enabled."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='executions_v2'"
    ).fetchone():
        return False
    return (
        db.execute(
            "SELECT 1 FROM executions_v2 WHERE request_id=? AND state<>'CANCELED' LIMIT 1",
            (request["id"],),
        ).fetchone()
        is not None
    )


def reopen_action(db, actor, request, result, now, limits):
    """Called only after matching the active reviewer and assignment generation."""
    kind = {"DEFERRED": "DEFER", "REJECTED": "REJECT"}.get(request["state"])
    if not kind or actor.user_id != request["assignee"]:
        return None
    # Restore rotates the workspace identity and can itself set DEFERRED. It
    # must not be possible to reclassify quarantine as an ordinary decision.
    # Select only the binding, never a comment or previously visible evidence.
    binding = db.execute(
        """
        SELECT d.scope_digest
        FROM review_events_v2 e
        JOIN dry_runs_v2 d ON d.request_id=e.request_id AND d.id=?
        WHERE e.request_id=? AND e.review_version=? AND e.kind=? AND e.actor_ref=?
          AND CASE WHEN json_valid(e.detail_json) AND json_valid(d.result_json) THEN
              json_extract(e.detail_json,'$.workspaceId')=?
              AND json_extract(e.detail_json,'$.simulationId')=d.id
              AND json_extract(e.detail_json,'$.simulationDigest')=
                  json_extract(d.result_json,'$.simulationDigest')
              AND json_extract(d.result_json,'$.inputSnapshot')=d.scope_digest
              AND json_extract(d.result_json,'$.requestRevision')=?
          END
          AND NOT EXISTS (
              SELECT 1 FROM approvals_v2 WHERE request_id=e.request_id AND revoked_at IS NULL
          )
        LIMIT 2
        """,
        (
            request["latest_simulation_id"],
            request["id"],
            request["review_version"],
            kind,
            actor.user_id,
            workspace_identity(db),
            request["request_revision"],
        ),
    ).fetchall()
    if len(binding) != 1:
        return None
    if has_execution(db, request):
        return None
    spec = request_spec(request)
    if current_target(db, actor, spec, now, effective_at=now) is None:
        return None
    if result is not None:
        return "REOPEN"
    snapshot = load_impact_snapshot(db, actor, spec, request_clocks(request), limits)
    # An unreadable result in the *same* scope is not an ACL change.
    if snapshot.scope_digest == binding[0][0]:
        return None
    return "RESTART_REVIEW"
