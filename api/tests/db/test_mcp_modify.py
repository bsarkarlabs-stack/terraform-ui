"""D-1 (D.7 owner rule) through the Cursor MCP tool: a modify needs an inventory item of its own project and target.

The same rules as the dashboard and the REST API: a modify with a valid item is accepted and stored; a modify without
one is refused and nothing is written; an item of another project is refused with the same message as an unknown one,
so a Cursor agent cannot probe other projects.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, select

from app.db.inventory import request_inventory_refs
from app.db.schema import requests
from app.services.activity import ActivityLog
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    Clock,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    queue_for,
)
from tests.db.test_inventory_modify import _item

MODIFY_CONFIG = {"resource_reference": "aws_subnet.app_a", "cidr_block": "10.10.4.0/24"}


def _mcp(engine: Engine, tmp_path: Path, slugs: list[str]) -> FastMCP:
    clock = Clock()
    queue = queue_for(engine, tmp_path / "work", make_source_repo(tmp_path), frozenset(slugs), clock)
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _modify(mcp: FastMCP, project: dict[str, Any], target: dict[str, Any], item_id: str | None) -> dict[str, Any]:
    arguments: dict[str, Any] = {
        "project_slug": project["slug"],
        "holder": "cursor-owner",
        "target_key": target["key"],
        "operation": "modify",
        "resource_type": "aws_subnet",
        "summary": "Cursor modify",
        "configuration": dict(MODIFY_CONFIG),
        "idempotency_key": f"d1-{uid()}-key",
    }
    if item_id is not None:
        arguments["existing_item_id"] = item_id
    result: dict[str, Any] = call_tool(mcp, "create_request_from_cursor", **arguments)
    return result


def _request_count(engine: Engine, project: dict[str, Any]) -> int:
    with engine.connect() as conn:
        value: int = conn.execute(
            select(func.count()).select_from(requests).where(requests.c.project_id == project["id"])
        ).scalar_one()
    return value


def test_D1_cursor_modify_with_an_item_is_accepted_and_stored(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    item, _ = _item(app_engine, project, target)  # deployed and managed: a direct modify
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])

    created = _modify(mcp, project, target, str(item))

    assert created["state"] == "Pending"
    assert created["created"] is True
    with app_engine.connect() as conn:
        stored = conn.execute(
            select(request_inventory_refs.c.item_id)
            .join(requests, requests.c.id == request_inventory_refs.c.request_id)
            .where(requests.c.code == created["code"])
        ).all()
    assert [row.item_id for row in stored] == [item]


def test_D1_cursor_modify_without_an_item_is_refused_and_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    mcp = _mcp(app_engine, tmp_path, [project["slug"]])
    before = _request_count(app_engine, project)

    with pytest.raises(ToolError, match="inventory item"):
        _modify(mcp, project, target, None)

    assert _request_count(app_engine, project) == before


def test_D1_cursor_modify_with_a_foreign_item_is_refused_like_an_unknown_one(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    other = make_project(app_engine)
    other_target = make_target(app_engine, other)
    foreign_item, _ = _item(app_engine, other, other_target)
    mcp = _mcp(app_engine, tmp_path, [project["slug"], other["slug"]])
    before = _request_count(app_engine, project)

    with pytest.raises(ToolError) as foreign:
        _modify(mcp, project, target, str(foreign_item))
    with pytest.raises(ToolError) as unknown:
        _modify(mcp, project, target, str(uuid.uuid4()))

    assert str(foreign.value) == str(unknown.value)
    assert _request_count(app_engine, project) == before
