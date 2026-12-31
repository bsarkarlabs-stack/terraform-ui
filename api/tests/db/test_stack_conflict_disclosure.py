"""D-041 (refines F.4 and D-038): the one-open-request-per-stack 409 discloses another actor's request to no one.

Real PostgreSQL 16 through POST /requests (dashboard) and MCP create_request_from_cursor (Cursor), the same request
service on both origins. The same actor is told which request holds the stack (the code, as C02 shows it). Any other
actor gets the generic 409: same status, same error text, and no code, state, summary or origin of the holder.

- (a) same actor, both origins: the message names the holding code (unchanged behaviour);
- (b) another user in the same project: generic 409, the body has no holder code, state, summary or origin;
- (c) a Cursor agent against a dashboard holder, and a dashboard user against a Cursor holder: generic 409;
- (d) the generic body is byte-identical for two different holders, so message differences leak nothing.

Each refusal also leaves the holder unchanged: one row, still Pending, on its own origin.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, insert, select

from app.config import AppSettings
from app.db.schema import requests, stacks
from app.main import create_app
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    Clock,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)

GENERIC_DETAIL = "stack already has open request held by another actor"
HOLDER_SUMMARY = "Holder subnet SECRET-SUMMARY-7F"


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


def _config(cidr: str) -> dict[str, str]:
    return {
        "vpc_id": "vpc-mock-01",
        "subnet_name": "app-private-a",
        "cidr_block": cidr,
        "availability_zone": "mock-az-a",
        "route_table_id": "rtb-mock-private",
    }


def _stack_target(engine: Engine) -> tuple[dict[str, Any], dict[str, Any]]:
    """A project whose one target has one active stack, so every create on that target shares the stack."""
    project = make_project(engine)
    target = make_target(engine, project)
    with engine.begin() as conn:
        conn.execute(
            insert(stacks).values(
                project_id=project["id"], target_id=target["id"], source_dir="stacks/net", status="active"
            )
        )
    return project, target


def _dash(client: TestClient, slug: str, target_key: str, key: str, cidr: str, summary: str) -> Any:
    body = {
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": summary,
        "configuration": _config(cidr),
    }
    return client.post(f"/api/v1/projects/{slug}/requests", json=body, headers={"Idempotency-Key": key})


def _cursor(mcp: Any, slug: str, target_key: str, key: str, holder: str, cidr: str, summary: str) -> dict[str, Any]:
    result: dict[str, Any] = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=slug,
        holder=holder,
        target_key=target_key,
        operation="create",
        resource_type="aws_subnet",
        summary=summary,
        configuration=_config(cidr),
        idempotency_key=key,
    )
    return result


def _request_rows(engine: Engine, project_id: Any) -> list[tuple[str, str, str]]:
    """(code, state, origin) of every request of the project."""
    with engine.connect() as conn:
        return [
            (row.code, row.state, row.origin)
            for row in conn.execute(
                select(requests.c.code, requests.c.state, requests.c.origin)
                .where(requests.c.project_id == project_id)
                .order_by(requests.c.code)
            )
        ]


def _count(engine: Engine, project_id: Any) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count()).select_from(requests).where(requests.c.project_id == project_id)
            ).scalar_one()
        )


def test_t_d41_01_same_actor_is_told_the_holding_code_on_both_origins(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    # Dashboard holder, same user refused.
    project, target = _stack_target(app_engine)
    slug = project["slug"]
    user = make_user(app_engine, project, "requester")
    with _client(tmp_path, app_engine, user["login"]) as client:
        first = _dash(client, slug, target["key"], f"d41-01a-{uid()}-key", "10.10.11.0/24", HOLDER_SUMMARY)
        assert first.status_code == 201, first.text
        code = first.json()["code"]
        again = _dash(client, slug, target["key"], f"d41-01b-{uid()}-key", "10.10.12.0/24", "Second subnet")
    assert again.status_code == 409, again.text
    assert again.json() == {"detail": f"stack already has open request {code}"}
    assert _count(app_engine, project["id"]) == 1

    # Cursor holder in its own project, same agent refused.
    cproject, ctarget = _stack_target(app_engine)
    cslug = cproject["slug"]
    mcp = _mcp(app_engine, tmp_path, source, cslug)
    agent = f"agent-{uid()}"
    created = _cursor(mcp, cslug, ctarget["key"], f"d41-01c-{uid()}-key", agent, "10.10.13.0/24", HOLDER_SUMMARY)
    assert created["created"] is True
    with pytest.raises(ToolError) as refused:
        _cursor(mcp, cslug, ctarget["key"], f"d41-01d-{uid()}-key", agent, "10.10.14.0/24", "Second subnet")
    assert f"stack already has open request {created['code']}" in str(refused.value)
    assert _count(app_engine, cproject["id"]) == 1


def test_t_d41_02_another_user_in_the_same_project_gets_the_generic_409(app_engine: Engine, tmp_path: Path) -> None:
    project, target = _stack_target(app_engine)
    slug = project["slug"]
    alice = make_user(app_engine, project, "requester")
    bob = make_user(app_engine, project, "requester")
    with _client(tmp_path, app_engine, alice["login"]) as client:
        first = _dash(client, slug, target["key"], f"d41-02a-{uid()}-key", "10.10.21.0/24", HOLDER_SUMMARY)
    assert first.status_code == 201, first.text
    holder_code = first.json()["code"]
    before = _request_rows(app_engine, project["id"])

    with _client(tmp_path, app_engine, bob["login"]) as client:
        refused = _dash(client, slug, target["key"], f"d41-02b-{uid()}-key", "10.10.22.0/24", "Bob's subnet")

    assert refused.status_code == 409, refused.text
    assert refused.json() == {"detail": GENERIC_DETAIL}
    for leaked in (holder_code, HOLDER_SUMMARY, "Pending", "dashboard", alice["login"], "Bob's subnet"):
        assert leaked not in refused.text
    assert _request_rows(app_engine, project["id"]) == before
    assert before == [(holder_code, "Pending", "dashboard")]


def test_t_d41_03_a_cursor_agent_against_a_dashboard_holder_and_the_reverse_get_the_generic_409(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    # Dashboard holder, Cursor agent refused.
    project, target = _stack_target(app_engine)
    slug = project["slug"]
    alice = make_user(app_engine, project, "requester")
    with _client(tmp_path, app_engine, alice["login"]) as client:
        first = _dash(client, slug, target["key"], f"d41-03a-{uid()}-key", "10.10.31.0/24", HOLDER_SUMMARY)
    assert first.status_code == 201, first.text
    holder_code = first.json()["code"]
    mcp = _mcp(app_engine, tmp_path, source, slug)
    with pytest.raises(ToolError) as refused:
        _cursor(mcp, slug, target["key"], f"d41-03b-{uid()}-key", f"agent-{uid()}", "10.10.32.0/24", "Agent subnet")
    assert GENERIC_DETAIL in str(refused.value)
    for leaked in (holder_code, HOLDER_SUMMARY, "Pending", "dashboard"):
        assert leaked not in str(refused.value)
    assert _request_rows(app_engine, project["id"]) == [(holder_code, "Pending", "dashboard")]

    # Cursor holder, dashboard user refused.
    cproject, ctarget = _stack_target(app_engine)
    cslug = cproject["slug"]
    cmcp = _mcp(app_engine, tmp_path, source, cslug)
    created = _cursor(
        cmcp, cslug, ctarget["key"], f"d41-03c-{uid()}-key", f"agent-{uid()}", "10.10.33.0/24", HOLDER_SUMMARY
    )
    assert created["created"] is True
    carol = make_user(app_engine, cproject, "requester")
    with _client(tmp_path, app_engine, carol["login"]) as client:
        reverse = _dash(client, cslug, ctarget["key"], f"d41-03d-{uid()}-key", "10.10.34.0/24", "Carol subnet")
    assert reverse.status_code == 409, reverse.text
    assert reverse.json() == {"detail": GENERIC_DETAIL}
    for leaked in (created["code"], HOLDER_SUMMARY, "Pending", "cursor"):
        assert leaked not in reverse.text
    assert _request_rows(app_engine, cproject["id"]) == [(created["code"], "Pending", "cursor")]


def test_t_d41_04_the_generic_body_is_byte_identical_for_two_different_holders(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    # Two different holders on two stacks: a dashboard request in one project, a Cursor request in the other. The same
    # third actor type (a dashboard user who did not create either) is refused in both.
    dash_project, dash_target = _stack_target(app_engine)
    dash_slug = dash_project["slug"]
    alice = make_user(app_engine, dash_project, "requester")
    with _client(tmp_path, app_engine, alice["login"]) as client:
        held_by_dashboard = _dash(
            client, dash_slug, dash_target["key"], f"d41-04a-{uid()}-key", "10.10.41.0/24", "Alpha"
        )
    assert held_by_dashboard.status_code == 201, held_by_dashboard.text

    cur_project, cur_target = _stack_target(app_engine)
    cur_slug = cur_project["slug"]
    cur_mcp = _mcp(app_engine, tmp_path, source, cur_slug)
    held_by_cursor = _cursor(
        cur_mcp, cur_slug, cur_target["key"], f"d41-04b-{uid()}-key", f"agent-{uid()}", "10.10.42.0/24", "Beta"
    )
    assert held_by_cursor["created"] is True

    bob = make_user(app_engine, dash_project, "requester")
    carol = make_user(app_engine, cur_project, "requester")
    with _client(tmp_path, app_engine, bob["login"]) as client:
        against_dashboard = _dash(
            client, dash_slug, dash_target["key"], f"d41-04c-{uid()}-key", "10.10.43.0/24", "Gamma"
        )
    with _client(tmp_path, app_engine, carol["login"]) as client:
        against_cursor = _dash(client, cur_slug, cur_target["key"], f"d41-04d-{uid()}-key", "10.10.44.0/24", "Gamma")

    assert against_dashboard.status_code == against_cursor.status_code == 409
    assert against_dashboard.headers["content-type"] == against_cursor.headers["content-type"]
    assert against_dashboard.content == against_cursor.content
    assert against_dashboard.json() == {"detail": GENERIC_DETAIL}
