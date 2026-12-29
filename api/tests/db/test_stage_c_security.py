"""Stage C acceptance T-C17 and T-C18 on real PostgreSQL 16.

T-C17: a signed-in user who is not a member of project B gets the same 404 on every REST route for project B, and the
MCP tools refuse B's data when the agent's scope is only project A. A request code from B used inside A's URL is also
not found. Every test uses fresh projects and users.

T-C18: a diff larger than the display limit is cut at the limit, and the response stays under it.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine

from app.mcp_server import build_mcp
from app.routers.requests_api import DIFF_LIMIT_BYTES
from app.services.activity import ActivityLog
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
from tests.db.test_stage_c_api import _client, _request_with_revision


def _other_project_with_request(engine: Engine, tmp_path: Path) -> dict[str, Any]:
    """Project B, with a target, a member of B who is not in project A, and one request with a diff."""
    other = make_project(engine)
    owner = make_user(engine, other, "requester")
    target = make_target(engine, other)
    code, _ = _request_with_revision(engine, tmp_path, other, owner, '+resource "aws_subnet" "b" {}\n')
    return {"project": other, "target": target, "code": code}


def _mine(engine: Engine) -> tuple[dict[str, Any], dict[str, Any]]:
    project = make_project(engine)
    member = make_user(engine, project, "requester")
    make_target(engine, project)
    return project, member


def test_t_c17_every_rest_route_for_another_project_is_not_found(app_engine: Engine, tmp_path: Path) -> None:
    mine, member = _mine(app_engine)
    other = _other_project_with_request(app_engine, tmp_path)
    slug = other["project"]["slug"]
    code = other["code"]
    target_key = other["target"]["key"]
    client = _client(tmp_path, app_engine, member["login"])
    base = f"/api/v1/projects/{slug}"
    idem = {"Idempotency-Key": f"cross-{uuid.uuid4().hex}"}
    body = {
        "target_key": target_key,
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Cross project attempt",
        "configuration": dict(GOOD_CONFIG),
    }

    probes = [
        ("GET", base),
        ("PATCH", base),
        ("GET", f"{base}/targets"),
        ("GET", f"{base}/targets/{target_key}/vpcs"),
        ("POST", f"{base}/subnets/validate"),
        ("GET", f"{base}/requests"),
        ("POST", f"{base}/requests"),
        ("GET", f"{base}/requests/{code}"),
        ("GET", f"{base}/requests/{code}/diff"),
        ("GET", f"{base}/members"),
        ("POST", f"{base}/members"),
        ("PATCH", f"{base}/members/{member['login']}"),
        ("DELETE", f"{base}/members/{member['login']}"),
        ("POST", f"{base}/aws-accounts"),
        ("POST", f"{base}/repositories"),
        ("GET", f"{base}/agents"),
        ("GET", f"{base}/connections"),
        ("GET", f"{base}/audit"),
    ]
    for method, url in probes:
        kwargs: dict[str, Any] = {}
        if method == "POST" and url.endswith("/requests"):
            kwargs = {"json": body, "headers": idem}
        response = client.request(method, url, **kwargs)
        assert response.status_code == 404, f"{method} {url} -> {response.status_code}"

    # The SSE stream is refused before it opens (a 404 body is finite, so the context closes at once).
    with client.stream("GET", f"{base}/events/stream") as stream:
        assert stream.status_code == 404


def test_t_c17_a_request_code_from_another_project_is_not_found_in_my_url(app_engine: Engine, tmp_path: Path) -> None:
    mine, member = _mine(app_engine)
    other = _other_project_with_request(app_engine, tmp_path)
    client = _client(tmp_path, app_engine, member["login"])
    mine_base = f"/api/v1/projects/{mine['slug']}/requests"
    assert client.get(f"{mine_base}/{other['code']}").status_code == 404
    assert client.get(f"{mine_base}/{other['code']}/diff").status_code == 404


def test_t_c17_a_target_key_from_another_project_is_unknown_here(app_engine: Engine, tmp_path: Path) -> None:
    mine, member = _mine(app_engine)
    other = _other_project_with_request(app_engine, tmp_path)
    client = _client(tmp_path, app_engine, member["login"])
    response = client.post(
        f"/api/v1/projects/{mine['slug']}/requests",
        json={
            "target_key": other["target"]["key"],
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": "Target from another project",
            "configuration": dict(GOOD_CONFIG),
        },
        headers={"Idempotency-Key": f"xtarget-{uuid.uuid4().hex}"},
    )
    # M4: a target of another project is unknown here, so it is 404 "not found", the same as any unknown key.
    assert response.status_code == 404
    assert response.json()["detail"] == "not found"


def test_t_c17_mcp_tools_refuse_data_outside_the_agent_scope(app_engine: Engine, tmp_path: Path) -> None:
    mine, _member = _mine(app_engine)
    other = _other_project_with_request(app_engine, tmp_path)
    (tmp_path / "source").mkdir(exist_ok=True)
    source = make_source_repo(tmp_path / "source")
    mcp = build_mcp(
        queue_for(app_engine, tmp_path / "work", source, frozenset([mine["slug"]]), Clock()),
        ActivityLog(tmp_path / "work"),
        app_engine,
    )
    with pytest.raises(ToolError):
        call_tool(mcp, "get_project_context", project_slug=other["project"]["slug"])
    with pytest.raises(ToolError):
        call_tool(
            mcp,
            "create_request_from_cursor",
            project_slug=other["project"]["slug"],
            holder="cursor-owner",
            target_key=other["target"]["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Cross project from Cursor",
            configuration=dict(GOOD_CONFIG),
            idempotency_key=f"xmcp-{uuid.uuid4().hex}",
        )
    with pytest.raises(ToolError):
        call_tool(mcp, "claim_request", request_id=other["code"], holder="cursor-owner")


def test_t_c18_a_diff_over_the_limit_is_cut_and_stays_under_it(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    line = "+ plain text that is safe to show\n"
    big = line * (DIFF_LIMIT_BYTES // len(line) + 200)
    code, _ = _request_with_revision(app_engine, tmp_path, project, requester, big)
    body = (
        _client(tmp_path, app_engine, requester["login"])
        .get(f"/api/v1/projects/{project['slug']}/requests/{code}/diff")
        .json()
    )
    assert body["truncated"] is True
    assert len(body["diff"].encode()) <= DIFF_LIMIT_BYTES
    assert body["diff"].startswith("+ plain text")
