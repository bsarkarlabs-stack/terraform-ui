"""Stage E, first half (E.2 and E.3) on real PostgreSQL 16: the dashboard request that goes to Cursor, and the Cursor
request that appears on the dashboard. The tools are called through the MCP interface, as Cursor would call them.

- E2-1: a dashboard request writes a `requests` row (origin dashboard) and a queued `jobs` row (manual_ide).
- E3-1 and T-E3-01: a request created by the Cursor agent has origin cursor and is listed for its own project only.
- E3-2 and T-E3-02: the dashboard list shows origin cursor, the creating agent is recorded, and the same idempotency
  key returns the same request.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.db.schema import jobs, platform_events, requests
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.requests_db import create_request, dashboard_actor, list_requests
from tests.db.helpers import uid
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


def _mcp(engine: Engine, tmp_path: Path, slugs: list[str]) -> FastMCP:
    source = make_source_repo(tmp_path)
    queue = queue_for(engine, tmp_path / "work", source, frozenset(slugs), Clock())
    return build_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _cursor_create(mcp: FastMCP, project_slug: str, target_key: str, key: str) -> dict[str, Any]:
    result: dict[str, Any] = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project_slug,
        holder="cursor-owner",
        target_key=target_key,
        operation="create",
        resource_type="aws_subnet",
        summary="Subnet requested from Cursor",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=key,
    )
    return result


def _listed(engine: Engine, project_id: Any) -> list[dict[str, Any]]:
    with engine.begin() as conn:
        return list_requests(conn, project_id)


def test_e2_1_dashboard_request_writes_a_request_row_and_a_queued_manual_ide_job(app_engine: Engine) -> None:
    """E2-1: a dashboard request starts as a `requests` row with origin dashboard, and one `jobs` row is queued with
    execution mode manual_ide. The Cursor agent claims it from there."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")

    with app_engine.begin() as conn:
        request_id, code, created = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"e21-{uid()}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Subnet from the dashboard",
            configuration=dict(GOOD_CONFIG),
        )
    assert created is True

    with app_engine.connect() as conn:
        request_row = conn.execute(select(requests.c.origin, requests.c.state).where(requests.c.id == request_id)).one()
        job_rows = conn.execute(
            select(jobs.c.status, jobs.c.execution_mode).where(jobs.c.request_id == request_id)
        ).all()
    assert (request_row.origin, request_row.state) == ("dashboard", "Pending")
    assert [tuple(row) for row in job_rows] == [("queued", "manual_ide")]
    assert code.startswith("req-")


def test_e3_1_and_t_e3_01_cursor_request_is_listed_for_its_own_project_only(app_engine: Engine, tmp_path: Path) -> None:
    """E3-1 and T-E3-01: create_request_from_cursor stores origin cursor. The request is listed for the project that
    created it, and not for another project."""
    project = make_project(app_engine)
    other = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])

    created = _cursor_create(mcp, project["slug"], target["key"], f"e31-{uid()}")
    assert created["origin"] == "cursor"
    assert created["state"] == "Pending"

    own = [row for row in _listed(app_engine, project["id"]) if row["code"] == created["code"]]
    assert len(own) == 1 and own[0]["origin"] == "cursor"
    assert [row["code"] for row in _listed(app_engine, other["id"])] == []


def test_e3_2_dashboard_list_shows_cursor_origin_and_the_creating_agent(app_engine: Engine, tmp_path: Path) -> None:
    """E3-2: the dashboard list shows the request with origin cursor. The request's creation event names the
    creating agent (actor type agent, actor id = the agent name)."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    created = _cursor_create(mcp, project["slug"], target["key"], f"e32-{uid()}")

    listed = [row for row in _listed(app_engine, project["id"]) if row["code"] == created["code"]]
    assert listed[0]["origin"] == "cursor"

    with app_engine.connect() as conn:
        creator = conn.execute(
            select(platform_events.c.actor_type, platform_events.c.actor_id).where(
                platform_events.c.event_type == "request.created",
                platform_events.c.request_id
                == select(requests.c.id).where(requests.c.code == created["code"]).scalar_subquery(),
            )
        ).one()
    assert (creator.actor_type, creator.actor_id) == ("agent", "cursor-owner")


def test_t_e3_02_same_idempotency_key_returns_the_same_request(app_engine: Engine, tmp_path: Path) -> None:
    """T-E3-02: a duplicate create with the same idempotency key returns the same request (created false) and writes
    no second row."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    key = f"t-e3-02-{uid()}"

    first = _cursor_create(mcp, project["slug"], target["key"], key)
    second = _cursor_create(mcp, project["slug"], target["key"], key)

    assert first["created"] is True
    assert second["created"] is False
    assert second["code"] == first["code"]
    assert len([row for row in _listed(app_engine, project["id"]) if row["code"] == first["code"]]) == 1
