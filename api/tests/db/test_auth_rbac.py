"""B.2 authorization on real PostgreSQL 16 (runtime role sbe_app): identity sources, project and target roles,
cross-project isolation, audited denials, and the audit read permission."""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings, ConfigError
from app.db.schema import audit_events, project_memberships, projects
from app.main import create_app
from app.services.audit import clean_detail
from app.settings import McpSettings
from tests.db.helpers import insert_user, new_target, uid

LOCAL = "local"


def _mcp(tmp_path: Path) -> McpSettings:
    return McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )


def _app_settings(login: str | None, auth_mode: str = "local_test", app_env: str = LOCAL) -> AppSettings:
    return AppSettings(
        app_env=app_env,
        database_url=None,
        auth_mode=auth_mode,
        dev_user_login=login or "nobody",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )


def _client(tmp_path: Path, engine: Engine, login: str | None) -> TestClient:
    app = create_app(_mcp(tmp_path), app_settings=_app_settings(login), engine=engine)
    return TestClient(app)


def _project_with_member(engine: Engine, role: str) -> dict[str, Any]:
    """A fresh project with one member (role) and one target. Returns slug, ids and login."""
    slug = f"proj-{uid()}"
    login = f"user-{uid()}"
    user_id = insert_user(login, "RBAC test user")
    with engine.begin() as conn:
        project_id = conn.execute(
            insert(projects).values(slug=slug, name="RBAC test project").returning(projects.c.id)
        ).scalar_one()
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role=role))
        new_target(conn, project_id)
    return {"slug": slug, "login": login, "project_id": project_id, "user_id": user_id}


def _audit_rows(
    engine: Engine,
    *,
    project_id: uuid.UUID | None = None,
    outcome: str | None = None,
    target_id: str | None = None,
) -> list[Any]:
    stmt = select(audit_events.c.outcome, audit_events.c.action, audit_events.c.project_id, audit_events.c.target_id)
    if project_id is not None:
        stmt = stmt.where(audit_events.c.project_id == project_id)
    if outcome is not None:
        stmt = stmt.where(audit_events.c.outcome == outcome)
    if target_id is not None:
        stmt = stmt.where(audit_events.c.target_id == target_id)
    with engine.connect() as conn:
        return list(conn.execute(stmt).all())


# --- identity sources --------------------------------------------------------------------------


def test_t_b2_01_no_identity_is_401(tmp_path: Path, app_engine: Engine) -> None:
    client = TestClient(
        create_app(_mcp(tmp_path), app_settings=_app_settings(None, auth_mode="none"), engine=app_engine)
    )
    with client:
        assert client.get("/api/v1/projects").status_code == 401


def test_t_b2_02_local_test_identity_fails_closed_outside_local(tmp_path: Path, app_engine: Engine) -> None:
    with pytest.raises(ConfigError, match="APP_ENV=local"):
        create_app(_mcp(tmp_path), app_settings=_app_settings("local-owner", app_env="production"), engine=app_engine)


def test_t_b2_03_identity_cannot_come_from_headers(tmp_path: Path, app_engine: Engine) -> None:
    member = _project_with_member(app_engine, "admin")
    # A login that is not in the database gets 401, even when a header claims to be a member.
    with _client(tmp_path, app_engine, "nobody-" + uid()) as client:
        response = client.get("/api/v1/projects", headers={"X-User": member["login"], "X-Dev-User": member["login"]})
        assert response.status_code == 401


# --- project and target roles -----------------------------------------------------------------


def test_t_b2_04_member_reads_project_and_targets(tmp_path: Path, app_engine: Engine) -> None:
    member = _project_with_member(app_engine, "viewer")
    with _client(tmp_path, app_engine, member["login"]) as client:
        project = client.get(f"/api/v1/projects/{member['slug']}")
        assert project.status_code == 200
        assert project.json()["role"] == "viewer"
        targets = client.get(f"/api/v1/projects/{member['slug']}/targets")
        assert targets.status_code == 200
        assert len(targets.json()) == 1


def test_t_b2_05_non_member_gets_404_and_denial_is_audited(tmp_path: Path, app_engine: Engine) -> None:
    owner = _project_with_member(app_engine, "admin")
    outsider = _project_with_member(app_engine, "admin")
    with _client(tmp_path, app_engine, outsider["login"]) as client:
        response = client.get(f"/api/v1/projects/{owner['slug']}/targets")
        assert response.status_code == 404
    rows = _audit_rows(app_engine, project_id=owner["project_id"], outcome="denied")
    assert rows, "the denial must be recorded in the audit log"


def test_t_b2_06_unknown_project_is_404_and_audited_without_project(tmp_path: Path, app_engine: Engine) -> None:
    member = _project_with_member(app_engine, "admin")
    missing = f"proj-missing-{uid()}"
    with _client(tmp_path, app_engine, member["login"]) as client:
        assert client.get(f"/api/v1/projects/{missing}").status_code == 404
    assert _audit_rows(app_engine, target_id=missing, outcome="denied")


def test_t_b2_07_viewer_cannot_read_audit_but_auditor_can(tmp_path: Path, app_engine: Engine) -> None:
    viewer = _project_with_member(app_engine, "viewer")
    with _client(tmp_path, app_engine, viewer["login"]) as client:
        assert client.get(f"/api/v1/projects/{viewer['slug']}/audit").status_code == 403

    # Give the same project an auditor as well.
    auditor_login = f"auditor-{uid()}"
    user_id = insert_user(auditor_login, "Auditor")
    with app_engine.begin() as conn:
        conn.execute(
            insert(project_memberships).values(project_id=viewer["project_id"], user_id=user_id, role="auditor")
        )
    with _client(tmp_path, app_engine, auditor_login) as client:
        response = client.get(f"/api/v1/projects/{viewer['slug']}/audit")
        assert response.status_code == 200
        outcomes = {row["outcome"] for row in response.json()}
        assert "denied" in outcomes  # the viewer's refused audit read is in the history


def test_t_b2_08_cross_project_access_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    alpha = _project_with_member(app_engine, "admin")
    beta = _project_with_member(app_engine, "admin")
    with _client(tmp_path, app_engine, alpha["login"]) as client:
        assert client.get(f"/api/v1/projects/{beta['slug']}").status_code == 404
        listed = {item["slug"] for item in client.get("/api/v1/projects").json()}
    assert alpha["slug"] in listed
    assert beta["slug"] not in listed


# --- audit detail allow-list ------------------------------------------------------------------


def test_t_b2_09_audit_detail_keeps_only_allowed_keys() -> None:
    cleaned = clean_detail({"permission": "read", "token": "secret-value", "reason": "x" * 500, "count": 3})
    assert set(cleaned) == {"permission", "reason", "count"}
    assert len(cleaned["reason"]) == 120
    assert "secret-value" not in str(cleaned)


# --- B02 default deny: revoked, target-only and disabled users; latent target grants ---------------


def _denials(engine: Engine, project_id: uuid.UUID) -> int:
    return len(_audit_rows(engine, project_id=project_id, outcome="denied"))


def _target_only_user(engine: Engine, project: dict[str, Any]) -> dict[str, Any]:
    """A user with a target grant on the project and no project membership."""
    from app.db.schema import target_memberships, targets

    login = f"target-only-{uid()}"
    user_id = insert_user(login, "Target-only user")
    with engine.begin() as conn:
        target_id = conn.execute(select(targets.c.id).where(targets.c.project_id == project["project_id"])).scalar_one()
        conn.execute(
            insert(target_memberships).values(
                project_id=project["project_id"], target_id=target_id, user_id=user_id, role="requester"
            )
        )
    return {"login": login, "user_id": user_id}


def test_t_b2_10_revoked_membership_is_404_on_the_next_call(
    tmp_path: Path, app_engine: Engine, owner_engine: Engine
) -> None:
    member = _project_with_member(app_engine, "viewer")
    with _client(tmp_path, app_engine, member["login"]) as client:
        assert client.get(f"/api/v1/projects/{member['slug']}").status_code == 200
        # The membership row is deleted with the same statement remove_member runs, through the owner role.
        with owner_engine.begin() as conn:
            conn.execute(
                project_memberships.delete().where(
                    project_memberships.c.project_id == member["project_id"],
                    project_memberships.c.user_id == member["user_id"],
                )
            )
        before = _denials(app_engine, member["project_id"])
        assert client.get(f"/api/v1/projects/{member['slug']}").status_code == 404
    assert _denials(app_engine, member["project_id"]) == before + 1


def test_t_b2_11_target_only_user_gets_404_on_project_routes(tmp_path: Path, app_engine: Engine) -> None:
    project = _project_with_member(app_engine, "admin")
    grant = _target_only_user(app_engine, project)
    with _client(tmp_path, app_engine, grant["login"]) as client:
        # Membership is checked first, so the target grant never opens the project.
        assert client.get(f"/api/v1/projects/{project['slug']}").status_code == 404
        assert client.get(f"/api/v1/projects/{project['slug']}/targets").status_code == 404
    assert _denials(app_engine, project["project_id"]) == 2


def test_t_b2_12_disabled_user_gets_401_on_the_next_request(
    tmp_path: Path, app_engine: Engine, owner_engine: Engine
) -> None:
    from app.db.schema import users

    member = _project_with_member(app_engine, "admin")
    with _client(tmp_path, app_engine, member["login"]) as client:
        assert client.get(f"/api/v1/projects/{member['slug']}").status_code == 200
        with owner_engine.begin() as conn:
            conn.execute(users.update().where(users.c.login == member["login"]).values(status="disabled"))
        assert client.get(f"/api/v1/projects/{member['slug']}").status_code == 401


def test_t_b2_13_latent_target_grants_survive_member_removal(tmp_path: Path, app_engine: Engine) -> None:
    """LATENT (B02 gap 10, PM decision). Nothing in app/ writes target_memberships, so removing a project member
    leaves that member's target grants in place. This test fails when a writer appears: add the revoke-on-removal
    path in the same change and then update this test."""
    import re

    from app.db.schema import target_memberships

    writes = re.compile(
        r"(?:insert|update|delete)\(\s*target_memberships\b"
        r"|target_memberships\.(?:insert|update|delete)\("
        r"|(?i:insert\s+into|update|delete\s+from)\s+target_memberships\b"
    )
    app_root = Path(__file__).resolve().parents[2] / "app"
    writers = sorted(
        str(path.relative_to(app_root))
        for path in app_root.rglob("*.py")
        if writes.search(path.read_text(encoding="utf-8"))
    )
    assert writers == [], f"target_memberships now has a writer ({writers}): add the revoke-on-removal path"

    admin = _project_with_member(app_engine, "admin")
    grant = _target_only_user(app_engine, admin)
    with app_engine.begin() as conn:
        conn.execute(
            insert(project_memberships).values(
                project_id=admin["project_id"], user_id=grant["user_id"], role="requester"
            )
        )
    with _client(tmp_path, app_engine, admin["login"]) as client:
        removed = client.delete(f"/api/v1/projects/{admin['slug']}/members/{grant['login']}")
        assert removed.status_code == 204
    with app_engine.connect() as conn:
        grants = conn.execute(
            select(target_memberships.c.id).where(target_memberships.c.user_id == grant["user_id"])
        ).all()
    assert len(grants) == 1
