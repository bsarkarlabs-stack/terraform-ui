"""Migration 0009 (membership delete grant): the runtime role sbe_app removes a project member on real PostgreSQL.

Skipped without PostgreSQL: the module needs TEST_OWNER_DATABASE_URL and TEST_APP_DATABASE_URL (the `tests` Compose
service sets them). The skip reason is reported by pytest; it is never a silent pass.

The member removal route runs its DELETE as sbe_app. The test proves the privilege is present for that role, that a
project admin removes a member through the route, and that a viewer cannot remove anyone. No real AWS, no credentials.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text

from app.config import AppSettings
from app.db.schema import audit_events, project_memberships, users
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_user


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


def test_0009_runtime_role_holds_delete_on_project_memberships(app_engine: Engine) -> None:
    with app_engine.connect() as conn:
        granted = conn.execute(
            text("SELECT has_table_privilege(current_user, 'project_memberships', 'DELETE')")
        ).scalar_one()
        current = conn.execute(text("SELECT current_user")).scalar_one()

    assert current == "sbe_app"
    assert granted is True


def test_0009_project_admin_removes_a_member_as_sbe_app(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    member = make_user(owner_engine, project, "requester")
    client = _client(tmp_path, app_engine, admin["login"])

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{member['login']}")

    assert response.status_code == 204, response.text
    assert _member_logins(app_engine, project["id"]) == {admin["login"]}
    with app_engine.connect() as conn:
        audited = conn.execute(
            select(audit_events.c.action).where(
                audit_events.c.project_id == project["id"],
                audit_events.c.action == "member.remove",
                audit_events.c.target_id == member["login"],
            )
        ).all()
    assert len(audited) == 1


def test_0009_viewer_cannot_remove_a_member_and_the_row_stays(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    make_user(owner_engine, project, "admin")
    viewer = make_user(owner_engine, project, "viewer")
    other = make_user(owner_engine, project, "requester")
    client = _client(tmp_path, app_engine, viewer["login"])

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{other['login']}")

    assert response.status_code == 403, response.text
    assert other["login"] in _member_logins(app_engine, project["id"])
