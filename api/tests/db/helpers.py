"""Small seeding helpers for database tests. Every value is unique per call, so tests never need cleanup
(append-only tables cannot be cleared anyway)."""

from __future__ import annotations

import hashlib
import os
import uuid
from functools import lru_cache
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, insert, text

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.db.schema import agent_sessions, agents, jobs, project_memberships, projects, requests, targets, users


def uid() -> str:
    return uuid.uuid4().hex[:12]


@lru_cache(maxsize=1)
def users_owner_engine() -> Engine:
    """The owner role's engine, built from TEST_OWNER_DATABASE_URL (the URL the owner_engine fixture uses).

    Migration 0007 revokes INSERT on users from the runtime role sbe_app, so every user row is written here. A helper
    cannot take the owner_engine fixture as an argument, so it reads the same URL itself."""
    url = os.environ.get("TEST_OWNER_DATABASE_URL")
    if not url:
        raise RuntimeError("TEST_OWNER_DATABASE_URL is not set (run the `tests` Compose service)")
    return create_engine(url, pool_pre_ping=True)


def insert_user(login: str, display_name: str) -> uuid.UUID:
    """Insert one users row through the owner role, in its own committed transaction."""
    with users_owner_engine().begin() as conn:
        user_id = conn.execute(
            insert(users).values(login=login, display_name=display_name).returning(users.c.id)
        ).scalar_one()
    return uuid.UUID(str(user_id))


def new_project(conn: Connection) -> uuid.UUID:
    row = conn.execute(
        insert(projects).values(slug=f"proj-{uid()}", name="Test project").returning(projects.c.id)
    ).one()
    return row.id


def new_user(conn: Connection) -> uuid.UUID:
    """A new user. The conn argument is kept so the callers do not change. The owner role commits the row in its own
    transaction, so both runtime and owner transactions can reference it."""
    del conn
    return insert_user(f"user-{uid()}", "Test user")


def new_target(conn: Connection, project_id: uuid.UUID) -> uuid.UUID:
    row = conn.execute(
        insert(targets)
        .values(
            project_id=project_id, key=f"target-{uid()}", label="Test", environment="uat", region_label="mock-region"
        )
        .returning(targets.c.id)
    ).one()
    return row.id


def new_agent(conn: Connection, project_id: uuid.UUID) -> uuid.UUID:
    row = conn.execute(
        insert(agents)
        .values(project_id=project_id, name=f"agent-{uid()}", principal_ref="mcp-principal")
        .returning(agents.c.id)
    ).one()
    return row.id


def new_session(conn: Connection, project_id: uuid.UUID, agent_id: uuid.UUID) -> uuid.UUID:
    row = conn.execute(
        insert(agent_sessions)
        .values(project_id=project_id, agent_id=agent_id, execution_mode="manual_ide")
        .returning(agent_sessions.c.id)
    ).one()
    return row.id


def new_request(
    conn: Connection,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    *,
    origin: str = "dashboard",
    user_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
    state: str = "Pending",
    idempotency_key: str | None = None,
    input_hash: str | None = None,
    **extra: Any,
) -> uuid.UUID:
    values: dict[str, Any] = {
        "code": f"req-{uid()}",
        "project_id": project_id,
        "target_id": target_id,
        "origin": origin,
        "execution_mode": "manual_ide",
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Test request",
        "state": state,
        "idempotency_key": idempotency_key or f"key-{uid()}",
        "input_hash": input_hash or hashlib.sha256(uid().encode()).hexdigest(),
        "created_by_user_id": user_id if origin == "dashboard" else None,
        "created_by_agent_id": agent_id if origin == "cursor" else None,
    }
    values.update(extra)
    row = conn.execute(insert(requests).values(**values).returning(requests.c.id)).one()
    return row.id


def new_job(conn: Connection, project_id: uuid.UUID, request_id: uuid.UUID, status: str = "queued") -> uuid.UUID:
    row = conn.execute(
        insert(jobs)
        .values(project_id=project_id, request_id=request_id, execution_mode="manual_ide", status=status)
        .returning(jobs.c.id)
    ).one()
    return row.id


def sqlstate(exc: BaseException) -> str | None:
    """SQLSTATE of a database error (23505 unique, 23503 foreign key, 23514 check, 42501 privilege, P0001 raise)."""
    return getattr(getattr(exc, "orig", None), "sqlstate", None)


def count(conn: Connection, sql: str, **params: Any) -> int:
    return int(conn.execute(text(sql), params).scalar_one())


def admin_context(engine: Engine, project_id: uuid.UUID) -> ProjectContext:
    """A project admin context for tests that read the event stream. The user is a new test user with a real admin
    membership in the project, because the stream re-reads the membership on every poll (a context with no membership
    is refused). Admins see every target, so the stream applies no target filter."""
    login = f"admin-{uid()}"
    user_id = insert_user(login, "Stream test admin")
    with engine.begin() as conn:
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role="admin"))
    return ProjectContext(
        project_id=project_id,
        slug="test-project",
        identity=Identity(user_id=user_id, login=login),
        role="admin",
    )
