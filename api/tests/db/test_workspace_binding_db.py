"""T-E03 on PostgreSQL 16: source, stack and session are resolved per request."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select

from app.db.schema import leases, repository_connections, requests, stacks
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.services.workspace import WorkspaceError, Workspaces
from app.services.workspace_binding import database_resolver
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    TTL,
    Clock,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
)


def setup(app_engine: Engine, tmp_path: Path) -> tuple[RequestQueue, Workspaces, dict[str, Any], dict[str, Any], str]:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    source = make_source_repo(tmp_path)
    clock = Clock()
    environ = {"APP_ENV": "local", "SBE_SOURCE_REPO": str(source)}
    workspaces = Workspaces(tmp_path / "work", None, database_resolver(app_engine, environ))
    queue = RequestQueue(
        PostgresRequestStore(app_engine, clock=clock), workspaces, frozenset({project["slug"]}), TTL, clock
    )
    mcp = build_agent_mcp(queue, ActivityLog(tmp_path / "work"), app_engine)
    code = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Binding test",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=f"e3-{uid()}",
    )["code"]
    return queue, workspaces, project, target, code


def add_stack(engine: Engine, project: dict[str, Any], target: dict[str, Any], source_dir: str) -> None:
    with engine.begin() as conn:
        conn.execute(insert(stacks).values(project_id=project["id"], target_id=target["id"], source_dir=source_dir))


def test_claim_binds_the_target_stack_and_the_lease_session(app_engine: Engine, tmp_path: Path) -> None:
    queue, workspaces, project, target, code = setup(app_engine, tmp_path)
    add_stack(app_engine, project, target, "stack")

    queue.claim(code, "cursor-owner")

    with app_engine.connect() as conn:
        session_id = conn.execute(
            select(leases.c.agent_session_id)
            .join(requests, requests.c.id == leases.c.request_id)
            .where(requests.c.code == code, leases.c.released_at.is_(None))
        ).scalar_one()
    bound = workspaces.binding(code)
    assert bound is not None
    assert (bound["stack_dir"], bound["base_branch"]) == ("stack", "main")
    assert uuid.UUID(str(bound["session_id"])) == session_id


@pytest.mark.parametrize(
    ("directories", "connected", "message"),
    [(("stack", "other"), False, "more than one stack"), ((), True, "No Terraform source")],
)
def test_ambiguous_stack_or_connected_project_refuses_the_claim(
    app_engine: Engine, tmp_path: Path, directories: tuple[str, ...], connected: bool, message: str
) -> None:
    queue, workspaces, project, target, code = setup(app_engine, tmp_path)
    for directory in directories:
        add_stack(app_engine, project, target, directory)
    if connected:
        with app_engine.begin() as conn:
            conn.execute(
                insert(repository_connections).values(
                    project_id=project["id"], label=f"repo-{uid()}", repo_ref="example/infra", default_branch="main"
                )
            )

    with pytest.raises(WorkspaceError, match=message):
        queue.claim(code, "cursor-owner")

    with app_engine.connect() as conn:
        state = conn.execute(select(requests.c.state).where(requests.c.code == code)).scalar_one()
    assert state == "Pending"
    assert workspaces.list_request_folders() == []
