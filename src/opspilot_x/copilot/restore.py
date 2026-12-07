"""Quarantine cross-snapshot execution ambiguity before publishing a restored file."""

from datetime import UTC, datetime
from uuid import uuid4

from .store import workspace_identity
from .types import utc_text

_PHASE1 = {
    "copilot_workspace_v2",
    "change_requests_v2",
    "dry_runs_v2",
    "request_idempotency_v2",
    "v2_mock_nodes",
    "v2_mock_edges",
    "v2_mock_history",
}
_PHASE2 = {"review_attestations_v2", "approvals_v2", "review_events_v2"}
_PHASE3 = {
    "executions_v2",
    "outbox_v2",
    "operation_receipts_v2",
    "execution_events_v2",
    "receipt_reports_v2",
}


def quarantine_restored_copilot(db) -> None:
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables.intersection(_PHASE1 | _PHASE2 | _PHASE3):
        return
    if (
        not _PHASE1 <= tables
        or (tables & _PHASE2 and not _PHASE2 <= tables)
        or (tables & _PHASE3 and not (_PHASE2 | _PHASE3) <= tables)
    ):
        raise ValueError("Restore requires complete copilot tables for the saved phase")
    workspace_identity(db)
    db.execute("UPDATE copilot_workspace_v2 SET workspace_id=?", (uuid4().hex,))
    now = utc_text(datetime.now(UTC))
    if _PHASE2 <= tables:
        db.execute("UPDATE approvals_v2 SET revoked_at=? WHERE revoked_at IS NULL", (now,))
        db.execute(
            "UPDATE change_requests_v2 SET state='DEFERRED',review_version=review_version+1 "
            "WHERE state IN ('REVIEW_PENDING','APPROVED')"
        )
    if _PHASE3 <= tables:
        db.execute(
            "UPDATE outbox_v2 SET status='BLOCKED',lease_generation=lease_generation+1,"
            "lease_owner=NULL,lease_until=NULL WHERE status NOT IN ('DONE','CANCELED')"
        )
        db.execute(
            "UPDATE executions_v2 SET state=CASE "
            "WHEN state IN ('APPLY_QUEUED','APPLYING','APPLY_UNKNOWN') THEN 'APPLY_UNKNOWN' "
            "WHEN state IN ('ROLLBACK_PENDING','ROLLING_BACK','ROLLBACK_UNKNOWN') THEN 'ROLLBACK_UNKNOWN' "
            "ELSE 'NEEDS_REVIEW' END, reason='RESTORE_QUARANTINED',revision=revision+1 "
            "WHERE state NOT IN ('ROLLED_BACK','CANCELED','NEEDS_REVIEW')"
        )
