"""B.3 and T-B03 on real PostgreSQL 16: request idempotency is scoped to the actor (D-039, master 17.5).

Covered, with paired origins (dashboard REST and Cursor MCP through the same request service):
- same actor replays the same request on either origin, with one request row, one request.created event and one
  idempotency record;
- another actor never retrieves a request through a shared client key (no code, state, summary or origin leak);
- a changed input under the same key from the same actor is 409;
- surrounding whitespace in target_key, resource_type and summary does not create a second request;
- the stored key is a SHA-256 digest scoped to the actor, never the raw client key.

Scenario note: a dashboard request and a Cursor request are different actors, so a Cursor replay of a dashboard key is
not the same request. The same payload from another actor on the same open target is still refused by the
open-input rule (uq_requests_open_input, T-B3-03) with a generic 409 that names no request.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, select

from app.config import AppSettings
from app.db.schema import idempotency_records, platform_events, requests
from app.main import create_app
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.requests_db import Actor, create_request
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    audit_actions,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

SCOPE = "request.create"
SUMMARY = "Private subnet for the app tier"


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(app_engine: Engine, tmp_path: Path, source: Path, slug: str) -> Any:
    queue: RequestQueue = queue_for(app_engine, tmp_path / "work", source, frozenset([slug]), Clock())
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(create_app(mcp, app_settings=settings, engine=engine))


def _body(target_key: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": SUMMARY,
        "configuration": dict(GOOD_CONFIG),
    }
    body.update(overrides)
    return body


def _post(client: TestClient, slug: str, body: dict[str, Any], key: str) -> Any:
    return client.post(f"/api/v1/projects/{slug}/requests", json=body, headers={"Idempotency-Key": key})


def _cursor(mcp: Any, slug: str, target_key: str, key: str, holder: str, **overrides: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "project_slug": slug,
        "holder": holder,
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": SUMMARY,
        "configuration": dict(GOOD_CONFIG),
        "idempotency_key": key,
    }
    args.update(overrides)
    result: dict[str, Any] = call_tool(mcp, "create_request_from_cursor", **args)
    return result


def _counts(engine: Engine, project_id: Any) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            "requests": conn.execute(
                select(func.count()).select_from(requests).where(requests.c.project_id == project_id)
            ).scalar_one(),
            "request.created": conn.execute(
                select(func.count())
                .select_from(platform_events)
                .where(platform_events.c.project_id == project_id, platform_events.c.event_type == "request.created")
            ).scalar_one(),
            "idempotency": conn.execute(
                select(func.count())
                .select_from(idempotency_records)
                .where(idempotency_records.c.project_id == project_id, idempotency_records.c.scope == SCOPE)
            ).scalar_one(),
        }


def _row(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(requests.c.origin, requests.c.summary, requests.c.idempotency_key, requests.c.state).where(
                requests.c.code == code
            )
        ).one()


def test_t_b03_01_dashboard_key_is_not_replayed_to_cursor_with_the_same_input(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    key = f"b03-01-{uid()}-key"

    with _client(tmp_path, app_engine, user["login"]) as client:
        first = _post(client, project["slug"], _body(target["key"]), key)
    assert first.status_code == 201, first.text
    code = first.json()["code"]

    # Another actor (Cursor agent) with the same key and the same input: no replay of the dashboard request. The
    # identical open input is refused generically; the response names neither the code nor the state.
    with pytest.raises(ToolError, match="identical request is already open") as refused:
        _cursor(mcp, project["slug"], target["key"], key, holder=f"agent-{uid()}")
    assert code not in str(refused.value)

    assert _counts(app_engine, project["id"])["requests"] == 1
    origin, _summary, _stored, state = _row(app_engine, code)
    assert (origin, state) == ("dashboard", "Pending")


def test_t_b03_02_cursor_key_is_not_replayed_to_dashboard_with_the_same_input(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    key = f"b03-02-{uid()}-key"

    created = _cursor(mcp, project["slug"], target["key"], key, holder=f"agent-{uid()}")
    assert created["created"] is True and created["origin"] == "cursor"

    with _client(tmp_path, app_engine, user["login"]) as client:
        again = _post(client, project["slug"], _body(target["key"]), key)
    assert again.status_code == 409, again.text
    assert created["code"] not in again.text

    assert _counts(app_engine, project["id"])["requests"] == 1
    origin, _summary, _stored, _state = _row(app_engine, created["code"])
    assert origin == "cursor"


def test_t_b03_03_same_actor_replays_keep_one_row_one_event_one_record_on_both_origins(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    agent = f"agent-{uid()}"
    dash_key, cursor_key = f"b03-03d-{uid()}-key", f"b03-03c-{uid()}-key"

    with _client(tmp_path, app_engine, user["login"]) as client:
        first = _post(client, project["slug"], _body(target["key"]), dash_key)
        replay_one = _post(client, project["slug"], _body(target["key"]), dash_key)
        replay_two = _post(client, project["slug"], _body(target["key"]), dash_key)
    assert (first.status_code, replay_one.status_code, replay_two.status_code) == (201, 200, 200)
    assert replay_one.json()["code"] == replay_two.json()["code"] == first.json()["code"]
    assert _counts(app_engine, project["id"]) == {"requests": 1, "request.created": 1, "idempotency": 1}
    assert audit_actions(app_engine, first.json()["code"]) == ["request.create"]

    cursor_first = _cursor(mcp, project["slug"], target["key"], cursor_key, holder=agent, summary="Cursor subnet")
    cursor_replay = _cursor(mcp, project["slug"], target["key"], cursor_key, holder=agent, summary="Cursor subnet")
    assert cursor_first["created"] is True
    assert cursor_replay["created"] is False and cursor_replay["code"] == cursor_first["code"]
    assert _counts(app_engine, project["id"]) == {"requests": 2, "request.created": 2, "idempotency": 2}
    assert audit_actions(app_engine, cursor_first["code"]) == ["request.create"]


def test_t_b03_04_another_agent_with_the_same_key_and_payload_gets_no_replay_and_no_code(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    key = f"b03-04-{uid()}-key"
    first_agent, second_agent = f"agent-a-{uid()}", f"agent-b-{uid()}"

    first = _cursor(mcp, project["slug"], target["key"], key, holder=first_agent)
    assert first["created"] is True

    with pytest.raises(ToolError) as refused:
        _cursor(mcp, project["slug"], target["key"], key, holder=second_agent)
    assert first["code"] not in str(refused.value)
    assert "Pending" not in str(refused.value)

    # The first request is unchanged: origin, creating agent and count.
    assert _counts(app_engine, project["id"])["requests"] == 1
    origin, _summary, _stored, _state = _row(app_engine, first["code"])
    assert origin == "cursor"


def test_t_b03_05_another_user_with_the_same_key_and_other_input_gets_its_own_request(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    alice = make_user(app_engine, project, "requester")
    bob = make_user(app_engine, project, "requester")
    key = f"b03-05-{uid()}-key"

    with _client(tmp_path, app_engine, alice["login"]) as client:
        alice_first = _post(client, project["slug"], _body(target["key"], summary="Alice subnet one"), key)
    with _client(tmp_path, app_engine, bob["login"]) as client:
        bob_first = _post(client, project["slug"], _body(target["key"], summary="Bob subnet two"), key)
        bob_replay = _post(client, project["slug"], _body(target["key"], summary="Bob subnet two"), key)

    assert alice_first.status_code == 201, alice_first.text
    assert bob_first.status_code == 201, bob_first.text
    assert bob_first.json()["code"] != alice_first.json()["code"]
    assert alice_first.json()["code"] not in bob_first.text
    assert "Alice subnet one" not in bob_first.text
    assert (bob_replay.status_code, bob_replay.json()["code"]) == (200, bob_first.json()["code"])

    assert _counts(app_engine, project["id"]) == {"requests": 2, "request.created": 2, "idempotency": 2}
    origin, summary, _stored, _state = _row(app_engine, alice_first.json()["code"])
    assert (origin, summary) == ("dashboard", "Alice subnet one")


def test_t_b03_06_changed_input_with_the_same_key_from_the_same_actor_is_409_on_both_origins(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    agent = f"agent-{uid()}"
    dash_key, cursor_key = f"b03-06d-{uid()}-key", f"b03-06c-{uid()}-key"

    with _client(tmp_path, app_engine, user["login"]) as client:
        assert _post(client, project["slug"], _body(target["key"]), dash_key).status_code == 201
        changed = _post(client, project["slug"], _body(target["key"], summary="A different summary"), dash_key)
    assert changed.status_code == 409, changed.text

    # The Cursor create uses its own summary: the same input as the dashboard's open request would be refused by the
    # open-input rule (uq_requests_open_input), which is not what this test measures.
    _cursor(mcp, project["slug"], target["key"], cursor_key, holder=agent, summary="Cursor original subnet")
    with pytest.raises(ToolError, match="different input"):
        _cursor(mcp, project["slug"], target["key"], cursor_key, holder=agent, summary="A different summary")

    assert _counts(app_engine, project["id"]) == {"requests": 2, "request.created": 2, "idempotency": 2}


def test_t_b03_07_whitespace_variants_of_resource_type_and_summary_replay_the_same_request(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    mcp = _mcp(app_engine, tmp_path, source, project["slug"])
    agent = f"agent-{uid()}"
    dash_key, cursor_key = f"b03-07d-{uid()}-key", f"b03-07c-{uid()}-key"

    with _client(tmp_path, app_engine, user["login"]) as client:
        padded = _body(target["key"], summary=f"  {SUMMARY}  ", resource_type=" aws_subnet ")
        first = _post(client, project["slug"], padded, dash_key)
        replay = _post(client, project["slug"], _body(target["key"]), dash_key)
    assert (first.status_code, replay.status_code) == (201, 200), first.text
    assert replay.json()["code"] == first.json()["code"]
    assert _row(app_engine, first.json()["code"]).summary == SUMMARY

    # A distinct summary keeps the Cursor input off the dashboard's open-input row (uq_requests_open_input).
    cursor_first = _cursor(
        mcp,
        project["slug"],
        target["key"],
        cursor_key,
        holder=agent,
        summary=" Cursor padded subnet\n",
        resource_type="aws_subnet ",
    )
    cursor_replay = _cursor(
        mcp, project["slug"], target["key"], cursor_key, holder=agent, summary="Cursor padded subnet"
    )
    assert cursor_first["created"] is True
    assert cursor_replay["created"] is False and cursor_replay["code"] == cursor_first["code"]
    assert _counts(app_engine, project["id"]) == {"requests": 2, "request.created": 2, "idempotency": 2}


def test_t_b03_08_whitespace_around_target_key_is_not_part_of_the_request(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    actor = Actor(origin="dashboard", actor_type="user", actor_id=user["login"], user_id=user["id"])
    key = f"b03-08-{uid()}-key"

    with app_engine.begin() as conn:
        first = create_request(
            conn,
            project_id=project["id"],
            actor=actor,
            idempotency_key=key,
            target_key=f"  {target['key']} ",
            operation="create",
            resource_type="aws_subnet",
            summary=SUMMARY,
            configuration=dict(GOOD_CONFIG),
        )
    with app_engine.begin() as conn:
        replay = create_request(
            conn,
            project_id=project["id"],
            actor=actor,
            idempotency_key=key,
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary=SUMMARY,
            configuration=dict(GOOD_CONFIG),
        )
    assert first[2] is True and replay[2] is False and replay[1] == first[1]
    assert _counts(app_engine, project["id"]) == {"requests": 1, "request.created": 1, "idempotency": 1}


def test_t_b03_09_the_stored_key_is_an_actor_scoped_digest_and_the_client_key_is_never_stored(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    key = f"b03-09-{uid()}-key"

    with _client(tmp_path, app_engine, user["login"]) as client:
        created = _post(client, project["slug"], _body(target["key"]), key)
    assert created.status_code == 201, created.text

    expected = hashlib.sha256(f"user:{user['login']}:{key}".encode()).hexdigest()
    origin, _summary, stored, _state = _row(app_engine, created.json()["code"])
    assert stored == expected and len(stored) == 64 and stored != key
    with app_engine.connect() as conn:
        record_keys = (
            conn.execute(select(idempotency_records.c.key).where(idempotency_records.c.project_id == project["id"]))
            .scalars()
            .all()
        )
    assert record_keys == [expected] and origin == "dashboard"
