"""Security M5: removing a project member works as the runtime role sbe_app.

DELETE /api/v1/projects/{slug}/members/{login} (api/app/routers/project_admin_api.py) deletes a row in
project_memberships. The runtime role sbe_app only has SELECT, INSERT and UPDATE on that table
(api/migrations/versions/0002_stage_b_schema.py), so the delete fails with "permission denied" until a
migration grants DELETE. These tests run the route with the sbe_app engine (app_engine fixture, TEST_APP_DATABASE_URL)
and fail on main until that grant exists.

- M5-1: an owner (project role `admin`, the only role with manage_project) can remove a member: 204.
- M5-2: after that call the membership row is gone and the user row is kept.
- M5-3: a viewer cannot remove anyone: 403, and the membership is unchanged.

Real PostgreSQL 16 only (tests/db conftest). Each test uses a fresh project and fresh users (tests/db/stage_b_support).
"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.config import AppSettings
from app.db.schema import project_memberships, users
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_user

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_APP_DATABASE_URL"),
    reason="needs PostgreSQL (owner run)",
)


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


def _membership_count(engine: Engine, project_id: object, user_id: object) -> int:
    with engine.connect() as conn:
        rows = conn.execute(
            select(project_memberships.c.id).where(
                project_memberships.c.project_id == project_id,
                project_memberships.c.user_id == user_id,
            )
        ).all()
    return len(rows)


def _user_exists(engine: Engine, user_id: object) -> bool:
    with engine.connect() as conn:
        return conn.execute(select(users.c.id).where(users.c.id == user_id)).first() is not None


def test_m5_1_owner_can_remove_a_member_as_the_app_role(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    owner = make_user(app_engine, project, "admin")
    member = make_user(app_engine, project, "viewer")
    client = _client(tmp_path, app_engine, owner["login"])

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{member['login']}")

    assert response.status_code in (200, 204), response.text


def test_m5_2_the_membership_row_is_gone_and_the_user_is_kept(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    owner = make_user(app_engine, project, "admin")
    member = make_user(app_engine, project, "viewer")
    client = _client(tmp_path, app_engine, owner["login"])
    assert _membership_count(app_engine, project["id"], member["id"]) == 1

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{member['login']}")

    assert response.status_code in (200, 204), response.text
    assert _membership_count(app_engine, project["id"], member["id"]) == 0
    assert _user_exists(app_engine, member["id"])


def test_m5_3_a_viewer_cannot_remove_anyone(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    viewer = make_user(app_engine, project, "viewer")
    member = make_user(app_engine, project, "requester")
    client = _client(tmp_path, app_engine, viewer["login"])

    response = client.delete(f"/api/v1/projects/{project['slug']}/members/{member['login']}")

    assert response.status_code == 403, response.text
    assert _membership_count(app_engine, project["id"], member["id"]) == 1
