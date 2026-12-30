"""Stage C API on real PostgreSQL 16 (runtime role sbe_app): project create and settings, membership rules,
connection references, request paging, the diff endpoint, and audit filters.

Every permission check runs in FastAPI. Each test uses a fresh project and fresh users (tests/db/stage_b_support).
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select, update

from app.config import AppSettings
from app.db.schema import audit_events, code_revisions, projects, requests, users
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_target, make_user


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
    return f"c-{uuid.uuid4().hex[:12]}"


def test_c2_05_me_reports_login_and_platform_admin_flag(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    admin = _platform_admin(owner_engine)
    plain = make_user(app_engine)
    admin_me = _client(tmp_path, app_engine, admin["login"]).get("/api/v1/me")
    plain_me = _client(tmp_path, app_engine, plain["login"]).get("/api/v1/me")
    assert admin_me.status_code == 200
    assert admin_me.json() == {"login": admin["login"], "platform_admin": True}
    assert plain_me.json() == {"login": plain["login"], "platform_admin": False}


def _project_actions(engine: Engine, project_id: uuid.UUID) -> list[str]:
    """Audit actions recorded for one project (the test's own project, not the whole table)."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.action).where(audit_events.c.project_id == project_id).order_by(audit_events.c.id)
        ).all()
    return [row.action for row in rows]


def _target_actions(engine: Engine, target_id: str) -> list[str]:
    """Audit actions recorded against one target id (used for denials, which have no project)."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.action).where(audit_events.c.target_id == target_id).order_by(audit_events.c.id)
        ).all()
    return [row.action for row in rows]


def _project_id(engine: Engine, slug: str) -> uuid.UUID:
    with engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()))


# --- C.2: project creation and settings ---------------------------------------------------------


def test_c2_01_platform_admin_creates_a_project_and_becomes_its_admin(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    admin = _platform_admin(owner_engine)
    client = _client(tmp_path, app_engine, admin["login"])
    slug = _slug()

    created = client.post("/api/v1/projects", json={"slug": slug, "name": "Created in test"})
    assert created.status_code == 201
    assert created.json()["role"] == "admin"
    assert "project.create" in _project_actions(app_engine, _project_id(app_engine, slug))

    # The creator can read the project and its (empty) member list right away.
    assert client.get(f"/api/v1/projects/{slug}").status_code == 200


def test_c2_02_a_project_admin_without_platform_rights_cannot_create_projects(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    client = _client(tmp_path, app_engine, admin["login"])

    attempt = _slug()
    refused = client.post("/api/v1/projects", json={"slug": attempt, "name": "Nope"})
    assert refused.status_code == 403
    assert "access.denied" in _target_actions(app_engine, attempt)


def test_c2_03_bad_input_is_refused_with_field_errors_and_no_platform_flag_can_be_sent(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    admin = _platform_admin(owner_engine)
    client = _client(tmp_path, app_engine, admin["login"])
    slug = _slug()
    assert client.post("/api/v1/projects", json={"slug": slug, "name": "First"}).status_code == 201

    duplicate = client.post("/api/v1/projects", json={"slug": slug, "name": "Again"})
    assert duplicate.status_code == 409

    bad_slug = client.post("/api/v1/projects", json={"slug": "Bad_Slug", "name": "X"})
    assert bad_slug.status_code == 400  # validation errors use the app's 400 with field details

    # A client cannot grant itself or anyone else the platform flag through this route.
    smuggled = client.post("/api/v1/projects", json={"slug": _slug(), "name": "Y", "platform_admin": True})
    assert smuggled.status_code == 400


def test_c2_04_project_settings_are_saved_for_admins_and_refused_for_others(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    viewer = make_user(app_engine, project, "viewer")

    saved = _client(tmp_path, app_engine, admin["login"]).patch(
        f"/api/v1/projects/{project['slug']}",
        json={"name": "Renamed", "description": "Pilot project", "policy_label": "uat-standard"},
    )
    assert saved.status_code == 200
    assert saved.json()["description"] == "Pilot project"

    fetched = _client(tmp_path, app_engine, admin["login"]).get(f"/api/v1/projects/{project['slug']}").json()
    assert (fetched["name"], fetched["policy_label"]) == ("Renamed", "uat-standard")

    viewer_client = _client(tmp_path, app_engine, viewer["login"])
    assert viewer_client.patch(f"/api/v1/projects/{project['slug']}", json={"name": "Hijack"}).status_code == 403

    secret_text = "token " + "AKIA" + "X" * 16
    assert (
        _client(tmp_path, app_engine, admin["login"])
        .patch(f"/api/v1/projects/{project['slug']}", json={"description": secret_text})
        .status_code
        == 400
    )
    assert "project.update" in _project_actions(app_engine, project["id"])


# --- C.7: membership rules -------------------------------------------------------------------------


def test_c7_01_project_admin_adds_an_existing_user_and_changes_roles_within_the_project(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    newcomer = make_user(app_engine)  # exists, not yet a member
    client = _client(tmp_path, app_engine, admin["login"])
    path = f"/api/v1/projects/{project['slug']}/members"

    added = client.post(path, json={"login": newcomer["login"], "role": "requester"})
    assert added.status_code == 201
    assert added.json()["role"] == "requester"

    changed = client.patch(f"{path}/{newcomer['login']}", json={"role": "auditor"})
    assert changed.status_code == 200 and changed.json()["role"] == "auditor"

    members = {m["login"]: m["role"] for m in client.get(path).json()}
    assert members[newcomer["login"]] == "auditor"
    actions = _project_actions(app_engine, project["id"])
    assert "member.add" in actions and "member.role_change" in actions


def test_c7_02_membership_refusals_are_enforced_in_the_api(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    other = make_user(app_engine)
    path = f"/api/v1/projects/{project['slug']}/members"
    client = _client(tmp_path, app_engine, admin["login"])

    # Unknown login: field error, no internal detail.
    unknown = client.post(path, json={"login": "nobody-here-123", "role": "viewer"})
    assert unknown.status_code == 400

    # Platform admin is not a project role: refused by the role list itself.
    assert client.post(path, json={"login": other["login"], "role": "platform_admin"}).status_code == 400

    # No self-role change, no self-removal (no escalation).
    assert client.patch(f"{path}/{admin['login']}", json={"role": "viewer"}).status_code == 403
    assert client.delete(f"{path}/{admin['login']}").status_code == 403

    # A requester has no membership rights.
    requester_client = _client(tmp_path, app_engine, requester["login"])
    assert requester_client.post(path, json={"login": other["login"], "role": "viewer"}).status_code == 403

    # Another project's admin cannot touch this project's members (cross-project, same answer as unknown project).
    outsider_project = make_project(app_engine)
    outsider_admin = make_user(app_engine, outsider_project, "admin")
    cross = _client(tmp_path, app_engine, outsider_admin["login"]).post(
        path, json={"login": other["login"], "role": "viewer"}
    )
    assert cross.status_code == 404


def test_c7_03_last_admin_stays_protected_and_the_list_is_hidden_from_outsiders(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    first_admin = make_user(app_engine, project, "admin")
    second_admin = make_user(app_engine, project, "admin")
    path = f"/api/v1/projects/{project['slug']}/members"

    # One admin may demote the other; the caller stays an admin.
    demoted = _client(tmp_path, app_engine, first_admin["login"]).patch(
        f"{path}/{second_admin['login']}", json={"role": "viewer"}
    )
    assert demoted.status_code == 200

    # The remaining admin cannot demote or remove themselves, so the project keeps an administrator.
    remaining = _client(tmp_path, app_engine, first_admin["login"])
    assert remaining.patch(f"{path}/{first_admin['login']}", json={"role": "viewer"}).status_code == 403
    roles = {m["login"]: m["role"] for m in remaining.get(path).json()}
    assert roles[first_admin["login"]] == "admin"

    # A non-member gets 404 for the member list.
    outsider = make_user(app_engine)
    assert _client(tmp_path, app_engine, outsider["login"]).get(path).status_code == 404


# --- C.3: connection references -----------------------------------------------------------------


def test_c3_01_connections_accept_references_and_refuse_ids_arns_and_secrets(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    client = _client(tmp_path, app_engine, admin["login"])
    base = f"/api/v1/projects/{project['slug']}"

    ok = client.post(
        f"{base}/aws-accounts",
        json={"label": "uat-main", "environment": "uat", "account_ref": "acct-ref-uat", "read_role_ref": "sbe-read"},
    )
    assert ok.status_code == 201 and ok.json()["status"] == "unverified"

    assert (
        client.post(
            f"{base}/aws-accounts",
            json={"label": "bad-id", "environment": "uat", "account_ref": "123456789012"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{base}/aws-accounts",
            json={
                "label": "bad-arn",
                "environment": "uat",
                "account_ref": "acct",
                "read_role_ref": "arn:aws:iam::1:role/x",
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{base}/aws-accounts",
            json={"label": "uat-main", "environment": "uat", "account_ref": "acct-ref-2"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{base}/aws-accounts",
            json={"label": "secret-ref", "environment": "uat", "account_ref": "AKIA" + "X" * 16},
        ).status_code
        == 400
    )
    assert (
        _client(tmp_path, app_engine, requester["login"])
        .post(f"{base}/aws-accounts", json={"label": "x", "environment": "uat", "account_ref": "a"})
        .status_code
        == 403
    )

    repo = client.post(f"{base}/repositories", json={"label": "terraform-src", "repo_ref": "acme/infra"})
    assert repo.status_code == 201
    assert (
        client.post(f"{base}/repositories", json={"label": "bad", "repo_ref": "https://github.com/x"}).status_code
        == 400
    )


# --- C.4: request paging and filters ------------------------------------------------------------


def test_c4_01_request_list_pages_and_filters_by_state(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}/requests"
    for index in range(3):
        target = make_target(app_engine, project)
        created = client.post(
            base,
            json={
                "target_key": target["key"],
                "operation": "create",
                "resource_type": "aws_subnet",
                "summary": f"Paging test number {index}",
                "configuration": {},
            },
            headers={"Idempotency-Key": f"paging-key-{uuid.uuid4().hex}"},
        )
        assert created.status_code == 201

    first = client.get(base, params={"limit": 2, "offset": 0}).json()
    rest = client.get(base, params={"limit": 2, "offset": 2}).json()
    assert len(first) == 2 and len(rest) == 1
    assert {row["code"] for row in first}.isdisjoint({row["code"] for row in rest})

    pending = client.get(base, params={"state": "Pending"}).json()
    assert len(pending) == 3
    assert client.get(base, params={"state": "Released"}).json() == []
    assert client.get(base, params={"limit": 500}).status_code == 400


def test_c4_04_request_detail_returns_configuration_and_no_lease_token(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project)
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}/requests"
    created = client.post(
        base,
        json={
            "target_key": target["key"],
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": "Detail fields test",
            "configuration": {"subnet_name": "app-private-a", "cidr_block": "10.20.1.0/24"},
        },
        headers={"Idempotency-Key": f"detail-key-{uuid.uuid4().hex}"},
    )
    assert created.status_code == 201
    code = created.json()["code"]

    detail = client.get(f"{base}/{code}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["configuration"] == {"subnet_name": "app-private-a", "cidr_block": "10.20.1.0/24"}
    assert body["lease_holder"] is None  # nothing is claimed yet
    assert "lease_token" not in body
    assert body["history"]  # the creation event is present


# --- C.5: the diff endpoint ----------------------------------------------------------------------


def _request_with_revision(
    engine: Engine, tmp_path: Path, project: dict[str, Any], requester: dict[str, Any], diff_text: str | None
) -> tuple[str, Any]:
    target = make_target(engine, project)
    client = _client(tmp_path, engine, requester["login"])
    created = client.post(
        f"/api/v1/projects/{project['slug']}/requests",
        json={
            "target_key": target["key"],
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": "Diff test request",
            "configuration": {},
        },
        headers={"Idempotency-Key": f"diff-key-{uuid.uuid4().hex}"},
    )
    assert created.status_code == 201
    code = created.json()["code"]
    if diff_text is not None:
        folder = tmp_path / "_diffs"
        folder.mkdir(exist_ok=True)
        name = f"{code}-1.patch"
        (folder / name).write_text(diff_text, encoding="utf-8")
        with engine.begin() as conn:
            request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
            conn.execute(
                insert(code_revisions).values(
                    project_id=project["id"],
                    request_id=request_id,
                    sequence=1,
                    changed_files=["stack/main.tf"],
                    # The same path the workspace writes (save_diff): relative to the work folder, under _diffs/.
                    diff_path=f"_diffs/{name}",
                    diff_sha256="0" * 64,
                    validation_status="not_run",
                )
            )
    return code, target


def test_c5_01_diff_returns_the_latest_revision_with_secret_lines_removed(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    secret_line = "+ access_key = " + "AKIA" + "X" * 16
    diff_text = '--- a/stack/main.tf\n+++ b/stack/main.tf\n+resource "aws_subnet" "app" {}\n' + secret_line + "\n"
    code, _ = _request_with_revision(app_engine, tmp_path, project, requester, diff_text)

    body = (
        _client(tmp_path, app_engine, requester["login"])
        .get(f"/api/v1/projects/{project['slug']}/requests/{code}/diff")
        .json()
    )
    assert body["revision"] == 1
    assert body["changed_files"] == ["stack/main.tf"]
    assert body["redacted_lines"] == 1
    assert "AKIA" not in body["diff"]
    assert body["made_by"] == "Cursor Agent"
    assert body["truncated"] is False


def test_c5_02_no_revision_and_unsafe_paths_and_hidden_targets_are_handled(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    client = _client(tmp_path, app_engine, requester["login"])
    base = f"/api/v1/projects/{project['slug']}/requests"

    code, _ = _request_with_revision(app_engine, tmp_path, project, requester, None)
    empty = client.get(f"{base}/{code}/diff").json()
    assert empty["revision"] is None and empty["diff"] == ""

    # A revision whose file name points outside the diffs folder is refused.
    escape_code, _ = _request_with_revision(app_engine, tmp_path, project, requester, "x")
    with owner_engine.begin() as conn:  # the runtime role cannot update a revision
        escape_request_id = conn.execute(select(requests.c.id).where(requests.c.code == escape_code)).scalar_one()
        conn.execute(
            update(code_revisions)
            .where(code_revisions.c.request_id == escape_request_id)
            .values(diff_path="../escape.patch")
        )
    assert client.get(f"{base}/{escape_code}/diff").status_code == 404

    # A request on a target restricted to someone else is hidden from this requester.
    other = make_user(app_engine, project, "requester")
    restricted = make_target(app_engine, project, restricted_to=[(other, "requester")])

    def post_to(target_key: str) -> Any:
        return client.post(
            base,
            json={
                "target_key": target_key,
                "operation": "create",
                "resource_type": "aws_subnet",
                "summary": "Hidden target request",
                "configuration": {},
            },
            headers={"Idempotency-Key": f"hidden-key-{uuid.uuid4().hex}"},
        )

    # Master 17.6: a hidden target answers exactly like an unknown one (404), so its existence is not disclosed.
    hidden = post_to(restricted["key"])
    unknown = post_to("no-such-target")
    assert hidden.status_code == unknown.status_code == 404
    assert hidden.json() == unknown.json() == {"detail": "not found"}


# --- C.7: audit filters -------------------------------------------------------------------------


def test_c7_04_audit_filters_by_action_and_request_code(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    newcomer = make_user(app_engine)
    client = _client(tmp_path, app_engine, admin["login"])
    client.post(f"/api/v1/projects/{project['slug']}/members", json={"login": newcomer["login"], "role": "viewer"})

    adds = client.get(f"/api/v1/projects/{project['slug']}/audit", params={"action": "member.add"}).json()
    assert adds and all(row["action"] == "member.add" for row in adds)

    assert client.get(f"/api/v1/projects/{project['slug']}/audit", params={"request_code": "req-9999"}).json() == []

    auditor = make_user(app_engine, project, "auditor")
    assert (
        _client(tmp_path, app_engine, auditor["login"]).get(f"/api/v1/projects/{project['slug']}/audit").status_code
        == 200
    )
    viewer = make_user(app_engine, project, "viewer")
    assert (
        _client(tmp_path, app_engine, viewer["login"]).get(f"/api/v1/projects/{project['slug']}/audit").status_code
        == 403
    )
