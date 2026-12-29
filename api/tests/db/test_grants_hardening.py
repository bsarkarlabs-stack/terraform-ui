"""Runtime role grants after migration 0007 (review must-fix M5 and M6), on real PostgreSQL 16 as sbe_app.

M5: the member removal route deletes a membership as the runtime role. It succeeds, and the audit row is written.
M6: sbe_app cannot set platform_admin on a user. It can still update display_name and status, and it has no
    DELETE on users. Identities are test-only users. No credentials, no real AWS.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, update
from sqlalchemy.exc import DBAPIError

from app.config import AppSettings
from app.db.schema import audit_events, project_memberships, users
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_user

PRIVILEGE = "42501"


def _sqlstate(error: DBAPIError) -> str | None:
    orig = error.orig
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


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


def _member_logins(engine: Engine, project_id: Any) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(users.c.login)
            .join(project_memberships, project_memberships.c.user_id == users.c.id)
            .where(project_memberships.c.project_id == project_id)
        ).all()
    return {row.login for row in rows}


# --- M5: membership removal succeeds as the runtime role -----------------------------------------------------------


def test_m5_project_admin_removes_a_member_as_the_runtime_role(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    viewer = make_user(owner_engine, project, "viewer")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{viewer['login']}")

    assert response.status_code == 204, response.text
    assert _member_logins(app_engine, project["id"]) == {admin["login"]}
    with app_engine.connect() as conn:
        audited = conn.execute(
            select(audit_events.c.action).where(
                audit_events.c.project_id == project["id"],
                audit_events.c.action == "member.remove",
                audit_events.c.target_id == viewer["login"],
            )
        ).all()
    assert len(audited) == 1


def test_m5_runtime_role_deletes_a_membership_row(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(app_engine)
    make_user(owner_engine, project, "admin")
    viewer = make_user(owner_engine, project, "viewer")
    with app_engine.begin() as conn:
        conn.execute(
            delete(project_memberships).where(
                project_memberships.c.project_id == project["id"],
                project_memberships.c.user_id == viewer["id"],
            )
        )
    assert viewer["login"] not in _member_logins(app_engine, project["id"])


# --- M6: the runtime role cannot set platform_admin -------------------------------------------------------------


def test_m6_runtime_role_cannot_set_platform_admin(app_engine: Engine, owner_engine: Engine) -> None:
    target = make_user(owner_engine)

    with pytest.raises(DBAPIError) as refused, app_engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == target["id"]).values(platform_admin=True))
    assert _sqlstate(refused.value) == PRIVILEGE

    with app_engine.connect() as conn:
        is_admin = conn.execute(select(users.c.platform_admin).where(users.c.id == target["id"])).scalar_one()
    assert is_admin is False


def test_m6_runtime_role_still_updates_display_name_and_status(app_engine: Engine, owner_engine: Engine) -> None:
    target = make_user(owner_engine)
    with app_engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == target["id"]).values(display_name="Renamed user"))
        conn.execute(update(users).where(users.c.id == target["id"]).values(status="active"))
    with app_engine.connect() as conn:
        row = conn.execute(select(users.c.display_name, users.c.status).where(users.c.id == target["id"])).one()
    assert row.display_name == "Renamed user"
    assert row.status == "active"


def test_m6_runtime_role_cannot_delete_users(app_engine: Engine, owner_engine: Engine) -> None:
    target = make_user(owner_engine)
    with pytest.raises(DBAPIError) as refused, app_engine.begin() as conn:
        conn.execute(delete(users).where(users.c.id == target["id"]))
    assert _sqlstate(refused.value) == PRIVILEGE
