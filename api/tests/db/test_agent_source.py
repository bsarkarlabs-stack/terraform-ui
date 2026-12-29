"""Agent source on real PostgreSQL 16 (A9, C9-4): the value is stored at registration, from the path and the declared
header, and it reaches the Integrations API (GET /agents). Covered:

- the MCP claim path stores the source of the session it opens: cursor_manual by default, simulated_agent only for the
  exact declared header, and any other declaration is cursor_manual;
- the claim over real MCP HTTP (the header travels with the request, through the app and the queue);
- the create-from-Cursor path registers the agent name without a session, so it has no source row to show;
- the database refuses any other value (CHECK constraint).

The database is the one from the Compose `tests` service (TEST_OWNER_DATABASE_URL / TEST_APP_DATABASE_URL).
"""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select
from sqlalchemy.exc import IntegrityError

from app.config import AppSettings
from app.db.schema import agent_sessions, agents
from app.domain.agent_source import SIMULATED_SOURCE, SOURCE_HEADER
from app.main import create_app
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.settings import McpSettings
from tests.db.helpers import new_agent, uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)
from tests.db.test_requests_api import _client

TOKEN = "test-token-not-a-secret-agent-source"  # noqa: S105 - test fixture, not a real token
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def _unique_config() -> dict[str, str]:
    """A valid subnet configuration with a CIDR no other open request uses (an identical open request is refused)."""
    n = uuid.uuid4().int
    return {**GOOD_CONFIG, "cidr_block": f"10.{n % 200 + 20}.{(n // 256) % 250}.0/24"}


def _sessions_of(engine: Engine, holder: str) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(agent_sessions.c.source, agent_sessions.c.execution_mode)
            .select_from(agent_sessions.join(agents, agents.c.id == agent_sessions.c.agent_id))
            .where(agents.c.name == holder)
        ).all()
    return [{"source": row.source, "execution_mode": row.execution_mode} for row in rows]


def _create_request(app_engine: Engine, tmp_path: Path, project: dict[str, Any], target: dict[str, Any]) -> str:
    """One Pending request, created through the Cursor-origin tool (the same path the simulated client uses)."""
    clock = Clock()
    queue = queue_for(
        app_engine, tmp_path / "work", make_source_repo(tmp_path / uid()), frozenset({project["slug"]}), clock
    )
    mcp = build_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="creator",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Agent source test",
        configuration=_unique_config(),
        idempotency_key=f"src-{uid()}-key",
    )
    code: str = created["code"]
    return code


def _mcp_http_client(app_engine: Engine, tmp_path: Path, project: dict[str, Any]) -> TestClient:
    """The real app with the MCP endpoint on the database, the way the API runs it (token set, one project in scope)."""
    mcp_settings = McpSettings(
        token=TOKEN,
        projects=frozenset({project["slug"]}),
        work_dir=tmp_path / "work-http",
        source_repo=str(make_source_repo(tmp_path / uid())),
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login="agent-source-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(
        create_app(mcp_settings, app_settings=settings, engine=app_engine), base_url="http://127.0.0.1:8000"
    )


def _rpc(client: TestClient, body: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    merged = {**MCP_HEADERS, "Authorization": f"Bearer {TOKEN}", **(headers or {})}
    response = client.post("/mcp/", json=body, headers=merged)
    assert response.status_code == 200, response.text
    payload: dict[str, Any] = response.json()
    return payload


def _claim_over_http(client: TestClient, request_code: str, holder: str, headers: dict[str, str] | None) -> None:
    _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "agent-source-test", "version": "0.0.0"},
            },
        },
        headers,
    )
    result = _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "claim_request", "arguments": {"request_id": request_code, "holder": holder}},
        },
        headers,
    )["result"]
    assert result.get("isError") is False, result
    assert "lease_token" in json.dumps(result)  # the claim happened; the token itself is not checked here


def test_the_in_process_claim_stores_the_manual_cursor_source(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = _create_request(app_engine, tmp_path, project, target)
    holder = f"cursor-{uid()}"
    queue = queue_for(
        app_engine, tmp_path / "work2", make_source_repo(tmp_path / uid()), frozenset({project["slug"]}), Clock()
    )
    mcp = build_mcp(queue, ActivityLog(tmp_path / "work2"), app_engine)

    call_tool(mcp, "claim_request", request_id=code, holder=holder)

    assert _sessions_of(app_engine, holder) == [{"source": "cursor_manual", "execution_mode": "manual_ide"}]


@pytest.mark.simulated
def test_the_claim_over_mcp_http_stores_the_declared_source_and_nothing_else(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    simulated_code = _create_request(app_engine, tmp_path, project, target)
    manual_code = _create_request(app_engine, tmp_path, project, target)
    simulated_holder = f"sim-{uid()}"
    manual_holder = f"cursor-{uid()}"
    other_holder = f"dash-{uid()}"
    other_code = _create_request(app_engine, tmp_path, project, target)

    with _mcp_http_client(app_engine, tmp_path, project) as client:
        _claim_over_http(client, simulated_code, simulated_holder, {SOURCE_HEADER: SIMULATED_SOURCE})
        _claim_over_http(client, manual_code, manual_holder, None)
        _claim_over_http(client, other_code, other_holder, {SOURCE_HEADER: "dashboard"})

    assert _sessions_of(app_engine, simulated_holder) == [{"source": "simulated_agent", "execution_mode": "manual_ide"}]
    assert _sessions_of(app_engine, manual_holder) == [{"source": "cursor_manual", "execution_mode": "manual_ide"}]
    # A declaration other than the exact simulated value is a manual Cursor session, never simulated.
    assert _sessions_of(app_engine, other_holder) == [{"source": "cursor_manual", "execution_mode": "manual_ide"}]


@pytest.mark.simulated
def test_the_agents_api_shows_the_stored_source_for_each_session(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    simulated_code = _create_request(app_engine, tmp_path, project, target)
    manual_code = _create_request(app_engine, tmp_path, project, target)
    simulated_holder = f"sim-{uid()}"
    manual_holder = f"cursor-{uid()}"
    with _mcp_http_client(app_engine, tmp_path, project) as client:
        _claim_over_http(client, simulated_code, simulated_holder, {SOURCE_HEADER: SIMULATED_SOURCE})
        _claim_over_http(client, manual_code, manual_holder, None)

    reader = make_user(app_engine, project, role="requester")
    with _client(tmp_path, app_engine, reader["login"]) as api:
        response = api.get(f"/api/v1/projects/{project['slug']}/agents")

    assert response.status_code == 200, response.text
    by_name = {row["name"]: row["source"] for row in response.json()}
    assert by_name == {simulated_holder: "simulated_agent", manual_holder: "cursor_manual"}


def test_the_create_path_registers_the_agent_name_without_a_session(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    creator = f"creator-{uid()}"
    queue = queue_for(
        app_engine, tmp_path / "work3", make_source_repo(tmp_path / uid()), frozenset({project["slug"]}), Clock()
    )
    mcp = build_mcp(queue, ActivityLog(tmp_path / "work3"), app_engine)

    call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder=creator,
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Create path",
        configuration=_unique_config(),
        idempotency_key=f"create-{uid()}-key",
    )

    with app_engine.connect() as conn:
        registered = conn.execute(select(agents.c.id).where(agents.c.name == creator)).all()
    assert len(registered) == 1
    assert _sessions_of(app_engine, creator) == []  # no session, so nothing is shown as a source


def test_the_database_refuses_a_source_outside_the_three_values(app_engine: Engine) -> None:
    project = make_project(app_engine)
    with app_engine.begin() as conn:
        agent_id = new_agent(conn, project["id"])

    for accepted in ("dashboard", "cursor_manual", "simulated_agent"):
        with app_engine.begin() as conn:
            conn.execute(
                insert(agent_sessions).values(
                    project_id=project["id"], agent_id=agent_id, execution_mode="manual_ide", source=accepted
                )
            )

    with pytest.raises(IntegrityError), app_engine.begin() as conn:
        conn.execute(
            insert(agent_sessions).values(
                project_id=project["id"], agent_id=agent_id, execution_mode="manual_ide", source="simulated"
            )
        )
