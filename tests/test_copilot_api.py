from contextlib import closing
import sqlite3

from fastapi.testclient import TestClient
from opspilot_x.api import create_app

from conftest import login, seed_users
from copilot_fixtures import (
    NOW,
    REQUESTS,
    change_spec,
    copilot_client,
    dry_run,
    effect_rows,
    register,
)
from test_api import approve, draft


def test_copilot_routes_default_off(tmp_path, monkeypatch):
    monkeypatch.delenv("OPSPILOT_V2_PHASE", raising=False)
    path = tmp_path / "disabled.sqlite3"
    with TestClient(create_app(path)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v2/capabilities").status_code == 404
        assert client.get(REQUESTS).status_code == 404
    with closing(sqlite3.connect(path)) as db:
        names = {name for (name,) in db.execute("SELECT name FROM sqlite_schema")}
    assert "change_requests_v2" not in names
    assert not names.intersection({"v2_mock_nodes", "v2_mock_edges", "dry_runs_v2"})


def test_additive_migration_preserves_v1(tmp_path):
    path = tmp_path / "migration.sqlite3"
    with copilot_client(path) as client:
        saved = register(client)
        dry_run(client, saved["id"])
    before = effect_rows(path)

    for phase in (0, 1, 1):
        with TestClient(
            create_app(path, copilot_phase=phase, copilot_clock=lambda: NOW)
        ) as restarted:
            assert restarted.get("/health").status_code == 200
            if phase:
                login(restarted, "engineer-1")
                response = restarted.get(f"{REQUESTS}/{saved['id']}")
                assert response.status_code == 200, response.text
                assert response.json()["id"] == saved["id"]
        assert effect_rows(path) == before


def test_unprovisioned_database_cannot_enable_copilot(tmp_path):
    path = tmp_path / "existing-v1.sqlite3"
    seed_users(path)
    with TestClient(create_app(path, copilot_phase=1)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v2/capabilities").status_code == 404
        assert client.get(REQUESTS).status_code == 404
    with closing(sqlite3.connect(path)) as db:
        assert (
            db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'change_requests_v2'").fetchone()
            is None
        )


def test_create_request_idempotency_and_cross_scope_list(tmp_path):
    path = tmp_path / "scopes.sqlite3"
    with copilot_client(path, user=None) as client:
        assert client.get("/api/v2/capabilities").status_code == 401
        login(client, "engineer-1")
        assert client.get("/api/v2/capabilities").json()["phase"] == 1
        assert (
            client.get("/api/v2/capabilities", headers={"Forwarded": "for=192.0.2.1"}).status_code
            == 404
        )
        first = register(client)
        assert first["requestRevision"] == first["reviewVersion"] == 1
        assert first["state"] == "REVIEW_PENDING"
        assert register(client)["id"] == first["id"]
        assert (
            client.post(
                REQUESTS,
                json=change_spec(reason="Changed body"),
                headers={"Idempotency-Key": "register-copilot-test"},
            ).status_code
            == 409
        )

        second = register(client, key="another-intent")
        expected_ids = {first["id"], second["id"]}
        items = client.get(REQUESTS).json()["items"]
        assert {item["id"] for item in items} == expected_ids
        page_one = client.get(REQUESTS, params={"limit": 1}).json()
        assert page_one["nextCursor"]
        page_two = client.get(
            REQUESTS, params={"limit": 1, "cursor": page_one["nextCursor"]}
        ).json()
        assert page_two["nextCursor"] is None
        assert {item["id"] for item in page_one["items"] + page_two["items"]} == expected_ids

        login(client, "approver-1")
        assert {item["id"] for item in client.get(REQUESTS).json()["items"]} == expected_ids
        assert client.get(f"{REQUESTS}/{first['id']}").status_code == 200

        for user in ("other-approver", "other-tenant"):
            login(client, user)
            assert client.get(REQUESTS).json()["items"] == []
            hidden = client.get(f"{REQUESTS}/{first['id']}")
            absent = client.get(f"{REQUESTS}/unknown-id")
            assert hidden.status_code == absent.status_code == 404
            assert hidden.json() == absent.json()


def test_reject_unregistered_operation_and_actor_override(tmp_path):
    invalid = (
        {"operationId": "SELECT * FROM users"},
        {"actor": {"role": "approver"}},
        {"tenant": "elsewhere"},
        {"params": {"minutes": True}},
        {"params": {"minutes": 20, "sql": "DROP TABLE users"}},
        {"effectiveAt": "2026-11-25T12:00:00"},
    )
    path = tmp_path / "bad-input.sqlite3"
    with copilot_client(path) as client:
        before = effect_rows(path)
        for updates in invalid:
            response = client.post(
                REQUESTS,
                json=change_spec(**updates),
                headers={"Idempotency-Key": "bad-input"},
            )
            assert response.status_code == 422, response.text
        assert client.post(REQUESTS, json=change_spec()).status_code == 422
        assert (
            client.post(
                REQUESTS,
                json=change_spec(),
                headers={"Idempotency-Key": "bad-csrf", "X-CSRF-Token": ""},
            ).status_code
            == 403
        )
        assert client.get(REQUESTS).json()["items"] == []
    assert effect_rows(path) == before


def test_phase_one_has_no_approval_execute_or_v1_write_path(tmp_path, engineer, approver):
    path = tmp_path / "v1-regression.sqlite3"
    with copilot_client(path) as client:
        v1 = draft(client, engineer)
        assert approve(client, v1, approver).status_code == 200
        v1_url = f"/api/v1/proposals/{v1['proposal_id']}"
        approved = client.get(v1_url).json()
        lost = client.post(
            v1_url + "/execute",
            json={
                "output": "pdf",
                "simulate_response_loss": True,
                "expected_hash": v1["fingerprint"],
                "expected_version": approved["review_version"],
            },
        )
        assert lost.json()["state"] == "UNKNOWN_RECONCILE"
        before = effect_rows(path)

        login(client, "engineer-1")
        v2 = register(client)
        result = dry_run(client, v2["id"])
        assert result["simulationId"]
        v2_url = f"{REQUESTS}/{v2['id']}"
        for route in ("checklist", "decision", "executions"):
            result = client.post(
                f"{v2_url}/{route}",
                json={},
                headers={"Idempotency-Key": f"phase-one-{route}"},
            )
            assert result.status_code == 404
        hidden = client.post(
            f"/api/v1/proposals/{v2['id']}/decision",
            json={"decision": "approve", "expected_hash": v1["fingerprint"]},
        )
        assert hidden.status_code == 404
        assert effect_rows(path) == before

        login(client, "approver-1")
        recovered = client.post(v1_url + "/reconcile", json={})
        assert recovered.status_code == 200, recovered.text
        assert recovered.json()["state"] == "SUCCEEDED"
        pdf = client.get(v1_url + "/report")
        assert pdf.status_code == 200, pdf.text
        assert pdf.content.startswith(b"%PDF")
        assert client.get(v1_url + "/report").content == pdf.content
