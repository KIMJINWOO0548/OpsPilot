"""SQLite persistence and explicit provisioning for isolated synthetic data."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter

from ..schema import Actor
from .types import (
    ROLES,
    ChangeSpec,
    Clocks,
    CopilotError,
    DryRunResult,
    RegisteredSpec,
    canonical,
    utc_text,
)

SPEC = TypeAdapter(RegisteredSpec)
WORKSPACE_KIND = "opspilot-synthetic-copilot"
SEED_TIME = "2020-01-01T00:00:00.000000+00:00"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS change_requests_v2 (
    id TEXT PRIMARY KEY, tenant TEXT NOT NULL, team TEXT NOT NULL, owner_user TEXT NOT NULL,
    spec_json TEXT NOT NULL, effective_at TEXT NOT NULL, known_as_of TEXT NOT NULL,
    created_at TEXT NOT NULL, request_revision INTEGER NOT NULL DEFAULT 1,
    review_version INTEGER NOT NULL DEFAULT 1, state TEXT NOT NULL DEFAULT 'REVIEW_PENDING',
    assignee TEXT, assignee_generation INTEGER, latest_simulation_id TEXT
);
CREATE INDEX IF NOT EXISTS change_requests_v2_scope
    ON change_requests_v2(tenant,team,created_at,id);
CREATE TABLE IF NOT EXISTS dry_runs_v2 (
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES change_requests_v2(id),
    scope_digest TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS dry_runs_v2_request ON dry_runs_v2(request_id);
CREATE TABLE IF NOT EXISTS request_idempotency_v2 (
    tenant TEXT NOT NULL, team TEXT NOT NULL, actor TEXT NOT NULL, route TEXT NOT NULL,
    resource TEXT NOT NULL, key TEXT NOT NULL, input_digest TEXT NOT NULL,
    result_id TEXT NOT NULL, PRIMARY KEY(tenant,team,actor,route,resource,key)
);
CREATE TABLE IF NOT EXISTS v2_mock_nodes (
    tenant TEXT NOT NULL, team TEXT NOT NULL, ref TEXT NOT NULL, asset_id TEXT NOT NULL,
    unit TEXT NOT NULL CHECK(unit IN ('settings','jobs','rows','permissions')),
    operation_id TEXT, value_json TEXT NOT NULL,
    critical INTEGER NOT NULL CHECK(critical IN (0,1)), roles TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0), valid_from TEXT NOT NULL,
    valid_to TEXT, recorded_at TEXT NOT NULL,
    PRIMARY KEY (tenant,team,ref,revision)
);
CREATE INDEX IF NOT EXISTS v2_mock_nodes_scope
    ON v2_mock_nodes(tenant,team,asset_id,recorded_at,ref);
CREATE TABLE IF NOT EXISTS v2_mock_edges (
    tenant TEXT NOT NULL, team TEXT NOT NULL, source_ref TEXT NOT NULL, target_ref TEXT NOT NULL,
    roles TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision > 0),
    valid_from TEXT NOT NULL, valid_to TEXT, recorded_at TEXT NOT NULL,
    PRIMARY KEY (tenant,team,source_ref,target_ref,revision)
);
CREATE INDEX IF NOT EXISTS v2_mock_edges_scope
    ON v2_mock_edges(tenant,team,recorded_at,source_ref,target_ref);
CREATE TABLE IF NOT EXISTS v2_mock_history (
    tenant TEXT NOT NULL, team TEXT NOT NULL, event_id TEXT NOT NULL, ref TEXT NOT NULL,
    operation_id TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('SUCCESS','FAILURE','RECOVERED')),
    roles TEXT NOT NULL, occurred_at TEXT NOT NULL, recorded_at TEXT NOT NULL,
    PRIMARY KEY (tenant,team,event_id)
);
CREATE INDEX IF NOT EXISTS v2_mock_history_scope
    ON v2_mock_history(tenant,team,ref,operation_id,recorded_at,occurred_at);
"""

VISIBLE_NODES = """
    SELECT *, ROW_NUMBER() OVER (PARTITION BY ref ORDER BY recorded_at DESC,revision DESC) AS version_rank
    FROM v2_mock_nodes AS n
    WHERE n.tenant=:tenant AND n.team=:team AND n.asset_id=:asset
      AND n.recorded_at<=:known AND n.valid_from<=:effective
      AND (n.valid_to IS NULL OR :effective<n.valid_to)
      AND EXISTS (SELECT 1 FROM json_each(n.roles) WHERE value=:role)
      AND EXISTS (SELECT 1 FROM json_each((
          SELECT acl.roles FROM v2_mock_nodes AS acl
          WHERE acl.tenant=n.tenant AND acl.team=n.team AND acl.ref=n.ref
          ORDER BY acl.revision DESC LIMIT 1
      )) WHERE value=:role)
"""


@dataclass(frozen=True)
class Node:
    ref: str
    asset_id: str
    unit: str
    operation_id: str | None
    value: dict[str, str | int | bool]
    critical: bool
    revision: int


def node_from_row(row: sqlite3.Row) -> Node:
    return Node(
        row["ref"],
        row["asset_id"],
        row["unit"],
        row["operation_id"],
        json.loads(row["value_json"]),
        bool(row["critical"]),
        row["revision"],
    )


def scope_params(actor: Actor, asset_id: str, clocks: Clocks) -> dict:
    return {
        "tenant": actor.tenant,
        "team": actor.team,
        "role": actor.role,
        "asset": asset_id,
        "effective": utc_text(clocks.effectiveAt),
        "known": utc_text(clocks.knownAsOf),
    }


def local_workspace_path(path: str | Path) -> Path:
    path = Path(path).absolute()
    if (os.name == "nt" and path.drive.startswith("\\")) or path != path.resolve():
        raise ValueError("Copilot requires a local database path without links")
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Copilot requires a regular database file")
    return path


def workspace_identity(db: sqlite3.Connection) -> str:
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='copilot_workspace_v2'"
    ).fetchone():
        raise ValueError("Initialize a fresh synthetic copilot workspace first")
    row = db.execute("SELECT workspace_id,kind,version FROM copilot_workspace_v2").fetchall()
    if len(row) != 1 or row[0][1] != WORKSPACE_KIND or row[0][2] != 1:
        raise ValueError("Invalid synthetic copilot workspace marker")
    return row[0][0]


def verify_workspace(path: str | Path) -> None:
    target = local_workspace_path(path)
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as db:
        workspace_identity(db)
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='opspilot_workspace_metadata'"
        ).fetchone():
            raise ValueError("Copilot cannot use a managed v1 workspace")


def initialize_copilot(db: sqlite3.Connection, phase: int) -> None:
    if phase > 0:
        workspace_identity(db)
        db.executescript(_SCHEMA)


def prepare_workspace(path: str | Path) -> Path:
    target = local_workspace_path(path)
    workspace_id = uuid4().hex
    with target.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(target)) as db, db:
            db.execute(
                "CREATE TABLE copilot_workspace_v2(workspace_id TEXT PRIMARY KEY,"
                "kind TEXT NOT NULL,version INTEGER NOT NULL)"
            )
            db.execute(
                "INSERT INTO copilot_workspace_v2 VALUES (?,?,1)", (workspace_id, WORKSPACE_KIND)
            )
            initialize_copilot(db, 1)
            seed_workspace(db)
    except (OSError, sqlite3.Error, ValueError):
        target.unlink(missing_ok=True)
        raise
    return target


def seed_workspace(db: sqlite3.Connection) -> None:
    roles = canonical(ROLES)
    nodes = (
        ("alert-interval", "settings", "set_alert_interval", {"minutes": 30}, False),
        ("service-tier", "rows", "set_fixture_service_tier", {"tier": "standard"}, False),
        (
            "fixture-role-read",
            "permissions",
            "set_fixture_role_read",
            {"roleRef": "fixture-reader", "allowed": False},
            True,
        ),
        ("job-monitor", "jobs", None, {}, False),
        ("job-notify", "jobs", None, {}, False),
    )
    db.executemany(
        "INSERT INTO v2_mock_nodes VALUES ('demo','team_a',?,'A-103',?,?,?,?,?,1,?,NULL,?)",
        [
            (ref, unit, operation, canonical(value), critical, roles, SEED_TIME, SEED_TIME)
            for ref, unit, operation, value, critical in nodes
        ],
    )
    db.executemany(
        "INSERT INTO v2_mock_edges VALUES ('demo','team_a',?,?,?,1,?,NULL,?)",
        [
            (start, end, roles, SEED_TIME, SEED_TIME)
            for start, end in (
                ("alert-interval", "job-monitor"),
                ("job-monitor", "job-notify"),
                ("job-notify", "job-monitor"),
            )
        ],
    )
    past = "2026-10-15T09:00:00.000000+00:00"
    recent = utc_text(datetime.now(timezone.utc) - timedelta(days=1))
    db.executemany(
        "INSERT INTO v2_mock_history VALUES ('demo','team_a',?,?,?,?,?,?,?)",
        [
            (f"seed-{index}-{period}", ref, operation, "SUCCESS", roles, time, time)
            for index, (ref, _, operation, _, _) in enumerate(nodes)
            if operation
            for period, time in (("historical", past), ("recent", recent))
        ],
    )


def current_target(
    db: sqlite3.Connection,
    actor: Actor,
    spec: ChangeSpec,
    known_at: datetime,
    *,
    effective_at: datetime | None = None,
) -> Node | None:
    params = scope_params(
        actor, spec.assetId, Clocks(effectiveAt=effective_at or known_at, knownAsOf=known_at)
    )
    params.update(ref=spec.targetRef, operation=spec.operationId)
    row = db.execute(
        "SELECT * FROM (" + VISIBLE_NODES + ") WHERE version_rank=1 "
        "AND ref=:ref AND operation_id=:operation",
        params,
    ).fetchone()
    return node_from_row(row) if row else None


def request_spec(row: sqlite3.Row) -> ChangeSpec:
    return SPEC.validate_json(row["spec_json"])


def request_clocks(row: sqlite3.Row) -> Clocks:
    return Clocks(effectiveAt=row["effective_at"], knownAsOf=row["known_as_of"])


def request_or_404(db: sqlite3.Connection, actor: Actor, request_id: str) -> sqlite3.Row:
    row = db.execute(
        "SELECT * FROM change_requests_v2 WHERE id=? AND tenant=? AND team=? "
        "AND (owner_user=? OR ?='approver')",
        (request_id, actor.tenant, actor.team, actor.user_id, actor.role),
    ).fetchone()
    if row is None:
        raise CopilotError(404, "NOT_FOUND", "Change request not found")
    return row


def create_change_request(
    db: sqlite3.Connection, actor: Actor, spec: ChangeSpec, clocks: Clocks, now: datetime
) -> sqlite3.Row:
    request_id = uuid4().hex
    db.execute(
        "INSERT INTO change_requests_v2(id,tenant,team,owner_user,spec_json,"
        "effective_at,known_as_of,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (
            request_id,
            actor.tenant,
            actor.team,
            actor.user_id,
            canonical(spec.model_dump(mode="json")),
            utc_text(clocks.effectiveAt),
            utc_text(clocks.knownAsOf),
            utc_text(now),
        ),
    )
    return request_or_404(db, actor, request_id)


def idempotent_result(
    db: sqlite3.Connection, actor: Actor, route: str, resource: str, key: str, input_digest: str
) -> str | None:
    row = db.execute(
        "SELECT input_digest,result_id FROM request_idempotency_v2 "
        "WHERE tenant=? AND team=? AND actor=? AND route=? AND resource=? AND key=?",
        (actor.tenant, actor.team, actor.user_id, route, resource, key),
    ).fetchone()
    if row and row[0] != input_digest:
        raise CopilotError(
            409, "IDEMPOTENCY_CONFLICT", "Idempotency key already has different input"
        )
    return row[1] if row else None


def record_idempotency(
    db: sqlite3.Connection,
    actor: Actor,
    route: str,
    resource: str,
    key: str,
    input_digest: str,
    result_id: str,
) -> None:
    db.execute(
        "INSERT INTO request_idempotency_v2 VALUES(?,?,?,?,?,?,?,?)",
        (actor.tenant, actor.team, actor.user_id, route, resource, key, input_digest, result_id),
    )


def load_dry_run(db: sqlite3.Connection, request_id: str, simulation_id: str | None):
    return (
        db.execute(
            "SELECT * FROM dry_runs_v2 WHERE id=? AND request_id=?", (simulation_id, request_id)
        ).fetchone()
        if simulation_id
        else None
    )


def publish_dry_run(
    db: sqlite3.Connection, request: sqlite3.Row, scope_digest: str, result: DryRunResult
) -> None:
    if request["state"] != "REVIEW_PENDING":
        raise CopilotError(409, "REVIEW_NOT_PENDING", "Only pending reviews can adopt a dry run")
    db.execute(
        "INSERT INTO dry_runs_v2 VALUES(?,?,?,?,?)",
        (
            result.simulationId,
            request["id"],
            scope_digest,
            result.model_dump_json(),
            utc_text(result.computedAt),
        ),
    )
    db.execute(
        "UPDATE change_requests_v2 SET latest_simulation_id=?,review_version=review_version+1 "
        "WHERE id=?",
        (result.simulationId, request["id"]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare"])
    parser.add_argument("db", type=Path)
    args = parser.parse_args()
    try:
        print(prepare_workspace(args.db))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
