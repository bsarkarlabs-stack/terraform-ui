"""Shared builders for the Stage B acceptance tests on real PostgreSQL 16. Every value is unique per call.

The source repository is a local Git repository created by the test (no network, no real source).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.schema import audit_events, project_memberships, projects, target_memberships, targets, users
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.postgres_requests import PostgresRequestStore
from tests.db.helpers import uid

TTL = timedelta(minutes=15)
STACK_FILE = "stack/main.tf"
BASE_TF = 'resource "aws_subnet" "app" {\n  cidr_block = "10.10.3.0/24"\n}\n'
GOOD_CONFIG = {"vpc_id": "vpc-mock-01", "cidr_block": "10.10.3.0/24", "availability_zone": "mock-az-a"}


class Clock:
    """A test clock. The queue and the store both read it, so expiry decisions always agree."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now = self.now + delta


def git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "sbe-test",
        "GIT_AUTHOR_EMAIL": "sbe-test@example.invalid",
        "GIT_COMMITTER_NAME": "sbe-test",
        "GIT_COMMITTER_EMAIL": "sbe-test@example.invalid",
    }
    # Test-only helper: fixed "git" with arguments written in these tests, never user input.
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)  # noqa: S603, S607
    return result.stdout


def make_source_repo(root: Path) -> Path:
    repo = root / "source"
    (repo / "stack").mkdir(parents=True)
    (repo / STACK_FILE).write_text(BASE_TF, encoding="utf-8")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def make_project(engine: Engine) -> dict[str, Any]:
    slug = f"proj-{uid()}"
    with engine.begin() as conn:
        project_id = conn.execute(
            insert(projects).values(slug=slug, name="Stage B").returning(projects.c.id)
        ).scalar_one()
    return {"id": uuid.UUID(str(project_id)), "slug": slug}


def make_user(engine: Engine, project: dict[str, Any] | None = None, role: str | None = None) -> dict[str, Any]:
    """A user. When project and role are given, the user is a member of the project with that role."""
    login = f"user-{uid()}"
    with engine.begin() as conn:
        user_id = conn.execute(
            insert(users).values(login=login, display_name="Stage B").returning(users.c.id)
        ).scalar_one()
        if project is not None and role is not None:
            conn.execute(insert(project_memberships).values(project_id=project["id"], user_id=user_id, role=role))
    return {"id": uuid.UUID(str(user_id)), "login": login}


def make_target(
    engine: Engine,
    project: dict[str, Any],
    restricted_to: list[tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """A target. With restricted_to, only those users (with their target role) may use it."""
    key = f"target-{uid()}"
    with engine.begin() as conn:
        target_id = conn.execute(
            insert(targets)
            .values(project_id=project["id"], key=key, label="Stage B", environment="uat", region_label="mock-region")
            .returning(targets.c.id)
        ).scalar_one()
        for user, role in restricted_to or []:
            conn.execute(
                insert(target_memberships).values(
                    project_id=project["id"], target_id=target_id, user_id=user["id"], role=role
                )
            )
    return {"id": uuid.UUID(str(target_id)), "key": key}


def queue_for(
    engine: Engine,
    work: Path,
    source: Path,
    slugs: frozenset[str],
    clock: Clock,
    max_attempts: int = 3,
    heartbeat_timeout: timedelta = timedelta(seconds=120),
) -> RequestQueue:
    return RequestQueue(
        store=PostgresRequestStore(engine, clock=clock),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=slugs,
        lease_ttl=TTL,
        clock=clock,
        max_attempts=max_attempts,
        heartbeat_timeout=heartbeat_timeout,
    )


def audit_actions(engine: Engine, request_code: str) -> list[str]:
    """Audit actions recorded for one request, oldest first."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.action)
            .where(audit_events.c.target_type == "request", audit_events.c.target_id == request_code)
            .order_by(audit_events.c.id)
        ).all()
    return [row.action for row in rows]


def call_tool(mcp: Any, name: str, **arguments: Any) -> Any:
    """Call an MCP tool through the MCP tool interface and return its decoded JSON result.

    Errors raised by the tool surface as mcp.server.fastmcp.exceptions.ToolError, as they would for Cursor."""
    raw = asyncio.run(mcp.call_tool(name, arguments))
    return _decode(raw)


def _decode(raw: Any) -> Any:
    if isinstance(raw, tuple):  # (content blocks, structured result)
        raw = raw[1] if raw[1] is not None else raw[0]
    if isinstance(raw, dict):
        return raw.get("result", raw) if set(raw) == {"result"} else raw
    if isinstance(raw, list) and raw and hasattr(raw[0], "text"):
        texts = [block.text for block in raw]
        decoded = [json.loads(text) for text in texts]
        return decoded[0] if len(decoded) == 1 else decoded
    return raw


def project_ids_for(engine: Engine, slug: str) -> uuid.UUID:
    with engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()))
