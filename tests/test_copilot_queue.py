"""The queue pages only authorized matches, including handovers beyond the first page."""

import base64
import json
import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest
from opspilot_x.auth import revoke_sessions
from opspilot_x.copilot.queue import QueueSearch, _cursor
from opspilot_x.copilot.types import CopilotError

from conftest import login
from copilot_fixtures import NOW, REQUESTS, change_spec, copilot_client, register
from test_copilot_review import add_reviewer, command, detail, requested_review, review_binding

SEARCH = f"{REQUESTS}/search"
EMPTY = {"items": [], "nextCursor": None}


def search(client, **params):
    response = client.post(SEARCH, json=params)
    assert response.status_code == 200, response.text
    assert not response.request.url.query
    return response.json()


def ids(page):
    return [item["id"] for item in page["items"]]


def legacy_cursor(item):
    pair = [item["createdAt"], item["id"]]
    return base64.urlsafe_b64encode(json.dumps(pair).encode()).decode()


def test_malformed_cursors_are_rejected_during_decoding():
    for token in (
        "q2.1",
        "q2." + "x" * 64,
        legacy_cursor({"id": "invalid", "createdAt": NOW.isoformat(timespec="microseconds")}),
        legacy_cursor({"id": "a" * 32, "createdAt": "unknown"}),
    ):
        with pytest.raises(CopilotError) as invalid:
            _cursor(QueueSearch(cursor=token))
        assert invalid.value.code == "INVALID_CURSOR"


def test_search_is_literal_read_only_and_supports_displayed_operation_names(tmp_path):
    path = tmp_path / "search.sqlite3"
    with copilot_client(path) as client:
        config = register(client, change_spec(reason="서버 기준 10%_A"))["id"]
        sql = register(client, change_spec("SQL"), key="sql")["id"]
        grant = register(client, change_spec("PERMISSION"), key="grant")["id"]
        with closing(sqlite3.connect(path)) as observer:
            before = observer.execute("PRAGMA data_version").fetchone()
            for phrase, expected in [
                ("a-103 · 점검 알림 간격", config),
                (" 10%_a ", config),
                ("서비스 등급", sql),
                ("SERVICE-TIER", sql),
                ("읽기 권한", grant),
                (grant.upper(), grant),
            ]:
                assert ids(search(client, q=phrase)) == [expected]
            assert search(client, q="10%_B") == EMPTY
            assert search(client, q="   ") == client.get(REQUESTS).json()
            assert observer.execute("PRAGMA data_version").fetchone() == before
        assert client.post(SEARCH, json={}, headers={"X-CSRF-Token": ""}).status_code == 403
        for invalid in ({"q": "a" * 201}, {"assignedToMe": "false"}, {"actor": {}}, {"limit": 0}):
            assert client.post(SEARCH, json=invalid).status_code == 422
        assert client.get(REQUESTS, params={"state": "UNKNOWN"}).status_code == 422


def test_assigned_filter_finds_a_later_handover_only_for_the_current_independent_reviewer(tmp_path):
    path = tmp_path / "handover.sqlite3"
    now = NOW
    with copilot_client(path, phase=2, clock=lambda: now) as client:
        add_reviewer(path, "approver-2")
        saved = register(client)
        now += timedelta(seconds=1)
        request_id = requested_review(client)
        login(client, "approver-1")
        handed = command(
            client,
            request_id,
            "handover",
            review_binding(detail(client, request_id)),
            assigneeRef="approver-2",
            reason="Cover the next shift",
        )
        assert handed.status_code == 200, handed.text
        filters = {"assignedToMe": True, "state": "REVIEW_PENDING", "limit": 1}
        assert search(client, **filters) == EMPTY
        login(client, "approver-2")
        assert ids(client.get(REQUESTS, params={"limit": 1}).json()) == [saved["id"]]
        mine = client.get(REQUESTS, params=filters).json()
        assert ids(mine) == [request_id] and mine["nextCursor"] is None
        assert search(client, q="알림", **filters) == mine
        assert search(client, assignedToMe=True, state="APPROVED") == EMPTY
        # Even stale or inconsistent assignment rows cannot authorize self-review.
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE change_requests_v2 SET owner_user='approver-2',assignee='approver-2',"
                "assignee_generation=0 WHERE id=?",
                (saved["id"],),
            )
        assert search(client, **filters) == mine
        revoke_sessions(path, "approver-2")
        assert client.post(SEARCH, json=filters).status_code == 401
        login(client, "approver-2")
        assert search(client, **filters) == EMPTY


def test_cursor_binds_the_visible_prefix_and_filters_but_accepts_legacy_unfiltered_pages(tmp_path):
    path = tmp_path / "pages.sqlite3"
    with copilot_client(path) as client:
        expected = sorted(register(client, key=f"task-{n}")["id"] for n in range(3))
        page = client.get(REQUESTS, params={"limit": 1}).json()
        first = page["items"][0]
        legacy = legacy_cursor(first)
        assert ids(client.get(REQUESTS, params={"cursor": legacy}).json()) == expected[1:]
        params = {"q": "Synthetic", "state": "REVIEW_PENDING", "limit": 1}
        selected = search(client, **params)
        token = selected["nextCursor"]
        assert token and "Synthetic" not in token
        remaining = search(client, q="synthetic ", state="REVIEW_PENDING", limit=2, cursor=token)
        assert ids(selected) + ids(remaining) == expected and remaining["nextCursor"] is None
        for other in (
            {"q": "impact"},
            {"state": None},
            {"assignedToMe": True},
            {"cursor": legacy},
            {"cursor": "invalid"},
            {"cursor": page["nextCursor"]},
        ):
            invalid = client.post(SEARCH, json={**params, "cursor": token, **other})
            assert (
                invalid.status_code == 422 and invalid.json()["detail"]["code"] == "INVALID_CURSOR"
            )
        login(client, "approver-1")
        assert client.post(SEARCH, json={**params, "cursor": token}).status_code == 422
        login(client, "engineer-1")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE change_requests_v2 SET state='DEFERRED' WHERE id=?", (expected[0],))
        assert client.get(REQUESTS, params={"cursor": page["nextCursor"]}).status_code == 422
        assert ids(search(client, state="REVIEW_PENDING")) == expected[1:]


def test_hidden_rows_cannot_change_page_boundaries_or_produce_an_extra_cursor(tmp_path):
    path = tmp_path / "visibility.sqlite3"
    now = NOW
    with copilot_client(path, clock=lambda: now) as client:
        expected = sorted(register(client, key=f"visible-{n}")["id"] for n in range(2))
        options = {"q": "impact", "limit": 1}
        first = search(client, **options)
        now += timedelta(seconds=1)
        hidden = register(client, change_spec("SQL"), key="restricted")["id"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""UPDATE v2_mock_nodes SET roles='["approver"]' WHERE ref='service-tier'""")
        assert search(client, **options) == first
        assert search(client, q=hidden) == EMPTY
        last = search(client, **options, cursor=first["nextCursor"])
        assert ids(first) + ids(last) == expected and last["nextCursor"] is None
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                """UPDATE v2_mock_nodes SET roles='["approver"]' WHERE ref='alert-interval'"""
            )
        assert search(client, **options) == EMPTY
        assert (
            client.post(SEARCH, json={**options, "cursor": first["nextCursor"]}).status_code == 422
        )
        login(client, "other-tenant")
        assert search(client, q=hidden) == EMPTY
        legacy = legacy_cursor(first["items"][0])
        assert client.get(REQUESTS, params={"cursor": legacy}).status_code == 422
