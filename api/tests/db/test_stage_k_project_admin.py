"""Stage K, K-1: audit of the project admin routes (api/app/routers/project_admin_api.py).

T-K-01: a non-admin write and a cross-project write are refused with 403 or 404, and each refusal is audited.
T-K-02: nobody adds or changes their own membership, and a role can only come from the fixed list.

Real PostgreSQL 16 (tests/db conftest). Each test uses a fresh project and fresh users (tests/db/stage_b_support).
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update

from app.config import AppSettings
from app.db.schema import audit_events, aws_accounts, project_memberships, repository_connections, users
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_user

NON_ADMIN_ROLES = ("viewer", "requester", "approver", "auditor")
FIXED_ROLE_LIST = ("viewer", "requester", "approver", "auditor", "admin")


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


def _platform_admin(owner: Engine) -> dict[str, Any]:
    # platform_admin is set by the owner role only: the runtime role may not update it (migration 0007, M6).
    user = make_user(owner)
    with owner.begin() as conn:
        conn.execute(update(users).where(users.c.login == user["login"]).values(platform_admin=True))
    return user


def _slug() -> str:
    return f"k-{uuid.uuid4().hex[:12]}"


def _writes(slug: str, target_login: str) -> list[tuple[str, str, dict[str, Any] | None]]:
    """Every write route under one project: (method, path, body)."""
    base = f"/api/v1/projects/{slug}"
    return [
        ("patch", base, {"name": "Renamed by a non-admin"}),
        ("post", f"{base}/members", {"login": target_login, "role": "viewer"}),
        ("patch", f"{base}/members/{target_login}", {"role": "viewer"}),
        ("delete", f"{base}/members/{target_login}", None),
        (
            "post",
            f"{base}/aws-accounts",
            {"label": "uat-main", "environment": "uat", "account_ref": "uat-account-ref"},
        ),
        (
            "post",
            f"{base}/repositories",
            {"label": "infra", "repo_ref": "owner/infra", "default_branch": "main"},
        ),
    ]


def _denials(engine: Engine, slug: str) -> int:
    """access.denied rows recorded against this project slug (the denial target is the slug)."""
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count())
                .select_from(audit_events)
                .where(audit_events.c.action == "access.denied", audit_events.c.target_id == slug)
            ).scalar_one()
        )


def _member_roles(engine: Engine, project_id: uuid.UUID) -> dict[str, str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(users.c.login, project_memberships.c.role)
            .join(project_memberships, project_memberships.c.user_id == users.c.id)
            .where(project_memberships.c.project_id == project_id)
        ).all()
    return {row.login: row.role for row in rows}


def _connection_rows(engine: Engine, project_id: uuid.UUID) -> int:
    with engine.connect() as conn:
        accounts = conn.execute(
            select(func.count()).select_from(aws_accounts).where(aws_accounts.c.project_id == project_id)
        ).scalar_one()
        repos = conn.execute(
            select(func.count())
            .select_from(repository_connections)
            .where(repository_connections.c.project_id == project_id)
        ).scalar_one()
    return int(accounts) + int(repos)


# --- T-K-01: non-admin and cross-project writes are refused and audited -------------------------


@pytest.mark.parametrize("role", NON_ADMIN_ROLES)
def test_stage_k_01_non_admin_writes_are_refused_and_each_one_is_audited(
    app_engine: Engine, tmp_path: Path, role: str
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, role)
    target = make_user(app_engine)  # an existing user who is not a member
    client = _client(tmp_path, app_engine, member["login"])
    roles_before = _member_roles(app_engine, project["id"])

    for method, path, body in _writes(project["slug"], target["login"]):
        denials_before = _denials(app_engine, project["slug"])
        response = client.request(method, path, json=body)
        assert response.status_code == 403, (method, path, response.text)
        assert _denials(app_engine, project["slug"]) == denials_before + 1, (method, path)

    # The refused writes changed nothing.
    assert _member_roles(app_engine, project["id"]) == roles_before
    assert _connection_rows(app_engine, project["id"]) == 0


def test_stage_k_01_cross_project_writes_are_refused_as_not_found_and_each_is_audited(
    app_engine: Engine, tmp_path: Path
) -> None:
    own = make_project(app_engine)
    other = make_project(app_engine)
    admin_of_own = make_user(app_engine, own, "admin")  # admin of a different project
    target = make_user(app_engine)
    client = _client(tmp_path, app_engine, admin_of_own["login"])

    for method, path, body in _writes(other["slug"], target["login"]):
        denials_before = _denials(app_engine, other["slug"])
        response = client.request(method, path, json=body)
        assert response.status_code == 404, (method, path, response.text)
        assert _denials(app_engine, other["slug"]) == denials_before + 1, (method, path)

    assert _member_roles(app_engine, other["id"]) == {}
    assert _connection_rows(app_engine, other["id"]) == 0


@pytest.mark.parametrize("body_kind", ["valid", "invalid"])
def test_stage_k_01_project_creation_by_a_non_platform_admin_is_403_and_audited(
    app_engine: Engine, tmp_path: Path, body_kind: str
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")  # a project admin is not a platform admin
    client = _client(tmp_path, app_engine, admin["login"])
    slug = _slug()
    body: dict[str, Any] = {"slug": slug, "name": "Nope"}
    if body_kind == "invalid":
        body = {"slug": slug, "name": ""}  # the permission answer must not depend on the body being valid

    response = client.post("/api/v1/projects", json=body)

    assert response.status_code == 403, response.text
    assert _denials(app_engine, slug) == 1


# --- T-K-02: no self-add, and roles come only from the fixed list -------------------------------


@pytest.mark.parametrize("role", ["viewer", "admin"])
def test_stage_k_02_a_project_admin_cannot_add_or_change_their_own_membership(
    app_engine: Engine, tmp_path: Path, role: str
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/members"
    denials_before = _denials(app_engine, project["slug"])

    added = client.post(path, json={"login": admin["login"], "role": role})

    assert added.status_code == 403
    assert _member_roles(app_engine, project["id"]) == {admin["login"]: "admin"}
    assert _denials(app_engine, project["slug"]) == denials_before + 1


def test_stage_k_02_a_platform_admin_who_is_not_a_member_cannot_add_themselves(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    make_user(app_engine, project, "admin")
    platform = _platform_admin(owner_engine)
    client = _client(tmp_path, app_engine, platform["login"])
    path = f"/api/v1/projects/{project['slug']}/members"

    response = client.post(path, json={"login": platform["login"], "role": "admin"})

    assert response.status_code == 404
    assert platform["login"] not in _member_roles(app_engine, project["id"])


@pytest.mark.parametrize(
    "role",
    ["platform_admin", "owner", "superuser", "Admin", "ADMIN", "", " admin", "member", None, 1],
)
def test_stage_k_02_roles_outside_the_fixed_list_are_refused_on_add_and_change(
    app_engine: Engine, tmp_path: Path, role: Any
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    newcomer = make_user(app_engine)
    existing = make_user(app_engine, project, "viewer")
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/members"
    roles_before = _member_roles(app_engine, project["id"])

    added = client.post(path, json={"login": newcomer["login"], "role": role})
    changed = client.patch(f"{path}/{existing['login']}", json={"role": role})

    assert added.status_code == 400, added.text
    assert changed.status_code == 400, changed.text
    assert _member_roles(app_engine, project["id"]) == roles_before


def test_stage_k_02_the_role_list_is_exactly_the_project_roles(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/members"

    for role in FIXED_ROLE_LIST:
        newcomer = make_user(app_engine)
        assert client.post(path, json={"login": newcomer["login"], "role": role}).status_code == 201, role


def test_stage_k_02_extra_fields_cannot_smuggle_a_platform_flag_or_another_project(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    newcomer = make_user(app_engine)
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/members"

    smuggled_flag = client.post(path, json={"login": newcomer["login"], "role": "viewer", "platform_admin": True})
    smuggled_project = client.post(
        path, json={"login": newcomer["login"], "role": "viewer", "project_slug": other["slug"]}
    )

    assert smuggled_flag.status_code == 400
    assert smuggled_project.status_code == 400
    assert newcomer["login"] not in _member_roles(app_engine, project["id"])
    assert newcomer["login"] not in _member_roles(app_engine, other["id"])
    with app_engine.connect() as conn:
        flag = conn.execute(select(users.c.platform_admin).where(users.c.login == newcomer["login"])).scalar_one()
    assert flag is False


def test_stage_k_02_a_key_shaped_default_branch_is_refused(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])
    value = "ASIA" + "FAKEFORTESTONLY1"

    response = client.post(
        f"/api/v1/projects/{project['slug']}/repositories",
        json={"label": "infra", "repo_ref": "owner/infra", "default_branch": value},
    )

    assert response.status_code == 400, response.text
    assert response.json()["detail"]["field"] == "default_branch"
    assert value not in response.text
