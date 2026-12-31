"""Stage E.12 HTTP routes on real PostgreSQL 16: enrollment code creation and session revocation.

Only a project admin (manage_project) may create an enrollment code or revoke a session. The code is returned once
and stored only as a digest. A session of another project cannot be revoked through this project's path (404).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text, update

from app.config import AppSettings
from app.db.schema import agent_enrollments, agent_sessions, audit_events, projects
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


def _session(engine: Engine, project_id: Any, name: str) -> uuid.UUID:
    """A registered-looking session of the project, created directly (the revoke route is what is under test)."""
    with engine.begin() as conn:
        agent_id = conn.execute(
            text(
                "INSERT INTO agents (project_id, name, principal_ref) VALUES (:p, :n, 'mcp-test') "
                "ON CONFLICT (project_id, name) DO UPDATE SET name = EXCLUDED.name RETURNING id"
            ),
            {"p": project_id, "n": name},
        ).scalar_one()
        session_id = conn.execute(
            text(
                "INSERT INTO agent_sessions (project_id, agent_id, execution_mode, expires_at) "
                "VALUES (:p, :a, 'manual_ide', now() + interval '1 hour') RETURNING id"
            ),
            {"p": project_id, "a": agent_id},
        ).scalar_one()
    return uuid.UUID(str(session_id))



def _enable_mcp(engine: Engine, project: dict[str, Any]) -> None:
    """Turn on the project's MCP switch, as a project admin would (migration 0031, default off)."""
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(mcp_enabled=True))

def test_t_e12_01_admin_creates_a_single_code_shown_once_and_stored_as_digest(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    _enable_mcp(app_engine, project)  # the MCP switch is off by default; these tests need it on
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    created = client.post(f"/api/v1/projects/{project['slug']}/agent-enrollments")
    assert created.status_code == 201
    code = created.json()["code"]
    assert len(code) >= 32

    with app_engine.connect() as conn:
        rows = conn.execute(select(agent_enrollments).where(agent_enrollments.c.project_id == project["id"])).all()
    assert len(rows) == 1
    assert rows[0].code_digest == hashlib.sha256(code.encode()).hexdigest()
    assert all(code not in str(value) for value in rows[0])

    # A second read of the same project does not show the code again.
    listed = client.get(f"/api/v1/projects/{project['slug']}/members")
    assert code not in listed.text


def test_t_e12_01_a_requester_cannot_create_a_code_and_the_denial_is_audited(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    client = _client(tmp_path, app_engine, requester["login"])

    refused = client.post(f"/api/v1/projects/{project['slug']}/agent-enrollments")
    assert refused.status_code == 403
    assert "code" not in refused.json()
    with app_engine.connect() as conn:
        count = conn.execute(
            select(agent_enrollments.c.id).where(agent_enrollments.c.project_id == project["id"])
        ).all()
        denied = conn.execute(
            select(audit_events.c.action).where(
                audit_events.c.project_id == project["id"], audit_events.c.outcome == "denied"
            )
        ).all()
    assert count == []
    assert any(row.action == "access.denied" for row in denied)


def test_t_e12_03_admin_revokes_a_session_of_the_project_and_the_route_is_scoped(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    own_session = _session(app_engine, project["id"], "agent-own")
    foreign_session = _session(app_engine, other["id"], "agent-foreign")

    revoked = client.post(
        f"/api/v1/projects/{project['slug']}/agent-sessions/{own_session}/revoke",
        json={"reason": "operator revoked"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "closed"

    with app_engine.connect() as conn:
        row = conn.execute(select(agent_sessions).where(agent_sessions.c.id == own_session)).one()
    assert row.status == "closed" and row.revoked_reason == "operator revoked" and row.revoked_at is not None

    wrong_project = client.post(
        f"/api/v1/projects/{project['slug']}/agent-sessions/{foreign_session}/revoke",
        json={"reason": "not mine"},
    )
    assert wrong_project.status_code == 404
    with app_engine.connect() as conn:
        status = conn.execute(
            select(agent_sessions.c.status).where(agent_sessions.c.id == foreign_session)
        ).scalar_one()
    assert status == "active"

    extra_field = client.post(
        f"/api/v1/projects/{project['slug']}/agent-sessions/{own_session}/revoke",
        json={"reason": "x", "status": "active"},
    )
    assert extra_field.status_code == 400  # request validation errors are 400 with field errors (main.py)


def test_t_e12_03_a_viewer_cannot_revoke_and_nothing_changes(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    viewer = make_user(app_engine, project, "viewer")
    session_id = _session(app_engine, project["id"], "agent-kept")
    client = _client(tmp_path, app_engine, viewer["login"])

    refused = client.post(
        f"/api/v1/projects/{project['slug']}/agent-sessions/{session_id}/revoke", json={"reason": "no rights"}
    )
    assert refused.status_code == 403
    with app_engine.connect() as conn:
        status = conn.execute(select(agent_sessions.c.status).where(agent_sessions.c.id == session_id)).scalar_one()
    assert status == "active"
