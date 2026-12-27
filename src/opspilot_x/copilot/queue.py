"""Read-only, actor-scoped pagination for the local change queue."""

import base64
import json
import re
import sqlite3
from datetime import datetime
from typing import Literal
from unicodedata import normalize

from pydantic import Field

from ..schema import Actor
from .store import current_target, request_clocks, request_spec, workspace_identity
from .types import ChangeSpec, CopilotError, Input, digest, utc_text

QueueState = Literal["REVIEW_PENDING", "APPROVED", "DEFERRED", "REJECTED", "CANCELED"]
_OPERATIONS = {
    "set_alert_interval": "점검 알림 간격",
    "set_fixture_service_tier": "서비스 등급",
    "set_fixture_role_read": "읽기 권한",
}
_STATES = {
    "REVIEW_PENDING": "검토 대기",
    "APPROVED": "승인 완료",
    "DEFERRED": "담당자 보류",
    "REJECTED": "반려",
    "CANCELED": "요청 취소",
}


class QueueSearch(Input):
    q: str = Field(default="", max_length=200)
    state: QueueState | None = None
    assignedToMe: bool = Field(default=False, strict=True)
    cursor: str | None = Field(default=None, max_length=300)
    limit: int = Field(default=20, ge=1, le=50, strict=True)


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


def _matches(row: sqlite3.Row, spec: ChangeSpec, term: str) -> bool:
    fields = (
        row["id"],
        spec.targetRef,
        spec.operationId,
        f"{spec.assetId} · {_OPERATIONS[spec.operationId]}",
        spec.reason,
        _STATES[row["state"]],
    )
    return any(term in normalize("NFC", value.casefold()) for value in fields)


def _invalid_cursor() -> CopilotError:
    return CopilotError(422, "INVALID_CURSOR", "Invalid changes cursor")


def _cursor(options: QueueSearch) -> str | list[str] | None:
    cursor = options.cursor
    if cursor is None or re.fullmatch(r"q2\.[0-9a-f]{64}", cursor):
        return cursor
    # The previous GET returned a base64 JSON pair without a filter binding.
    if not (options.q or options.state or options.assignedToMe):
        try:
            pair = json.loads(base64.b64decode(cursor, altchars=b"-_", validate=True))
            if (
                isinstance(pair, list)
                and len(pair) == 2
                and all(isinstance(v, str) for v in pair)
                and re.fullmatch(r"[0-9a-f]{32}", pair[1])
                and utc_text(datetime.fromisoformat(pair[0])) == pair[0]
            ):
                return pair
        except (ValueError, OverflowError):
            pass
    raise _invalid_cursor()


def list_queue(db: sqlite3.Connection, actor: Actor, options: QueueSearch) -> dict:
    """Run in the same query-only transaction that authenticated the actor."""
    cursor = _cursor(options)
    user = db.execute(
        "SELECT session_version FROM users WHERE user_id=? AND tenant=? AND team=? "
        "AND role=? AND disabled=0",
        (actor.user_id, actor.tenant, actor.team, actor.role),
    ).fetchone()
    if user is None:
        raise CopilotError(403, "ACCOUNT_UNAVAILABLE", "Account scope changed")
    term = normalize("NFC", options.q.casefold())
    prefix = digest(
        [
            workspace_identity(db),
            actor.model_dump(),
            user[0],
            term,
            options.state,
            options.assignedToMe,
        ]
    )
    rows = db.execute(
        """SELECT * FROM change_requests_v2
           WHERE tenant=:tenant AND team=:team AND (owner_user=:user_id OR :role='approver')
             AND (:state IS NULL OR state=:state)
             AND (:mine=0 OR (:role='approver' AND owner_user!=:user_id
                  AND assignee=:user_id AND assignee_generation=:generation))
           ORDER BY created_at,id""",
        {
            **actor.model_dump(),
            "state": options.state,
            "mine": options.assignedToMe,
            "generation": user[0],
        },
    )
    items = []
    for row in rows:
        spec, clocks = request_spec(row), request_clocks(row)
        if not current_target(db, actor, spec, clocks.knownAsOf, effective_at=clocks.effectiveAt):
            continue
        if term and not _matches(row, spec, term):
            continue
        if cursor is None and len(items) == options.limit:
            return {"items": items, "nextCursor": "q2." + prefix}

        # Recheck the visible prefix, so an earlier reassignment, state change or
        # revoked target cannot silently skip rows. Never bind a hidden row or a page size.
        boundary = [row["created_at"], row["id"]]
        prefix = digest(
            [prefix, boundary, row["state"], row["request_revision"], row["review_version"]]
        )
        if cursor is not None:
            if cursor == "q2." + prefix or cursor == boundary:
                cursor = None
            continue
        items.append(request_head(row))
    if cursor is not None:
        raise _invalid_cursor()
    return {"items": items, "nextCursor": None}
