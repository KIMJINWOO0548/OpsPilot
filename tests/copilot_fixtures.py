"""Shared data builders for the local copilot API contract tests."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from opspilot_x.api import create_app

from conftest import login, seed_users

REQUESTS = "/api/v2/change-requests"
EFFECTIVE = "2026-11-25T12:00:00Z"
KNOWN = "2026-11-25T12:00:00Z"
NOW = datetime(2026, 11, 25, 12, 1, tzinfo=timezone.utc)
FIXTURE_OPERATIONS = {
    "CONFIG": ("set_alert_interval", "alert-interval", {"minutes": 20}),
    "SQL": ("set_fixture_service_tier", "service-tier", {"tier": "enhanced"}),
    "PERMISSION": (
        "set_fixture_role_read",
        "fixture-role-read",
        {"roleRef": "fixture-reader", "allowed": True},
    ),
}


@contextmanager
def copilot_client(path, *, phase=1, user="engineer-1", clock=lambda: NOW, **options):
    from opspilot_x.copilot.store import prepare_workspace

    prepare_workspace(path)
    seed_users(path)
    with TestClient(
        create_app(path, copilot_phase=phase, copilot_clock=clock, **options)
    ) as client:
        if user is not None:
            login(client, user)
        yield client


def change_spec(kind="CONFIG", **updates):
    operation, target, params = FIXTURE_OPERATIONS[kind]
    return {
        "kind": kind,
        "operationId": operation,
        "targetRef": target,
        "assetId": "A-103",
        "params": params,
        "claimKeys": ["inspection_priority"],
        "reason": "Synthetic impact review",
        "effectiveAt": EFFECTIVE,
        "knownAsOf": KNOWN,
        **updates,
    }


def register(client, spec=None, *, key="register-copilot-test"):
    response = client.post(
        REQUESTS,
        json=spec if spec is not None else change_spec(),
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


def dry_run(client, request_id, *, key="calculate-copilot-test", revision=1):
    response = client.post(
        f"{REQUESTS}/{request_id}/dry-runs",
        json={"requestRevision": revision},
        headers={"Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


def recorded_rows(path, *names):
    with closing(sqlite3.connect(path)) as db:
        return {
            name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall() for name in names
        }


def effect_rows(path):
    with closing(sqlite3.connect(path)) as db:
        tables = db.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' "
            "AND (name LIKE 'v2_mock_%' OR name IN ('proposals', 'work_orders', 'audit', "
            "'proposal_reports', 'users', 'evidence_documents', 'evidence_acl'))"
        ).fetchall()
    return recorded_rows(path, *(name for (name,) in tables))
