"""B.2 target-level RBAC on real PostgreSQL 16 (runtime role sbe_app).

Rules under test:
- A target with no target memberships is open: the project role applies there.
- A restricted target (it has target memberships) is open only to its members, with their target role.
- A project admin keeps access to every target.
- A refused write is audited and answered with 403; a hidden read is answered with 404 (no existence leak).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.config import AppSettings
from app.db.schema import audit_events
from app.main import create_app
from app.settings import McpSettings
from tests.db.stage_b_support import make_project, make_target, make_user

BODY = {
    "operation": "create",
    "resource_type": "aws_subnet",
    "summary": "Private subnet for the app tier",
    "configuration": {"vpc_id": "vpc-mock-01", "cidr_block": "10.10.3.0/24", "availability_zone": "mock-az-a"},
}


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


def _post(client: TestClient, slug: str, target_key: str, key: str, summary: str | None = None) -> Any:
    body = {**BODY, "target_key": target_key}
    if summary is not None:  # identical input on one target is refused (open-request rule), so vary it when needed
        body["summary"] = summary
    return client.post(f"/api/v1/projects/{slug}/requests", json=body, headers={"Idempotency-Key": key})


def _denials(engine: Engine, login: str) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.target_id).where(
                audit_events.c.action == "access.denied",
                audit_events.c.actor_id == login,
                audit_events.c.target_type == "target",
            )
        ).all()
    return [row.target_id for row in rows]


def test_t_b2_11_restricted_target_refuses_a_project_member_who_is_not_on_it(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    open_target = make_target(app_engine, project)
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])

    client = _client(tmp_path, app_engine, requester["login"])
    # M4: a restricted target the caller is not on is hidden, so it answers 404 like an unknown target (no leak).
    refused = _post(client, project["slug"], restricted["key"], "b211-key-restricted")
    assert refused.status_code == 404
    assert restricted["key"] in _denials(app_engine, requester["login"])  # the denial is committed, not rolled back

    allowed = _post(client, project["slug"], open_target["key"], "b211-key-open")
    assert allowed.status_code == 201


def test_m4_a_hidden_target_and_an_unknown_target_get_the_same_answer(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])

    client = _client(tmp_path, app_engine, requester["login"])
    hidden = _post(client, project["slug"], restricted["key"], "m4-key-hidden")
    unknown = _post(client, project["slug"], "no-such-target", "m4-key-unknown")
    assert hidden.status_code == unknown.status_code == 404
    assert hidden.json() == unknown.json() == {"detail": "not found"}
    # Both refusals are audited, so the audit trail does not tell the two cases apart either.
    assert restricted["key"] in _denials(app_engine, requester["login"])
    assert "no-such-target" in _denials(app_engine, requester["login"])


def test_m4_a_viewer_on_a_visible_target_still_gets_403(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project, restricted_to=[(requester, "viewer")])

    client = _client(tmp_path, app_engine, requester["login"])
    assert _post(client, project["slug"], target["key"], "m4-key-viewer").status_code == 403


def test_t_b2_12_target_role_is_checked_not_only_project_role(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    # The project role allows requests, but this target gives the user only the viewer role.
    target = make_target(app_engine, project, restricted_to=[(requester, "viewer")])

    client = _client(tmp_path, app_engine, requester["login"])
    assert _post(client, project["slug"], target["key"], "b212-key-viewer").status_code == 403


def test_t_b2_13_target_member_can_create_and_admin_keeps_access(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project, restricted_to=[(requester, "requester")])

    member_client = _client(tmp_path, app_engine, requester["login"])
    assert _post(member_client, project["slug"], target["key"], "b213-key-member").status_code == 201

    admin_client = _client(tmp_path, app_engine, admin["login"])
    other_summary = "Second subnet, set by the admin"
    assert _post(admin_client, project["slug"], target["key"], "b213-key-admin", other_summary).status_code == 201


def test_t_b2_14_lists_and_details_hide_restricted_targets_from_others(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    open_target = make_target(app_engine, project)
    restricted = make_target(app_engine, project, restricted_to=[(admin, "requester")])

    admin_client = _client(tmp_path, app_engine, admin["login"])
    hidden = _post(admin_client, project["slug"], restricted["key"], "b214-key-hidden")
    shown = _post(admin_client, project["slug"], open_target["key"], "b214-key-shown")
    assert hidden.status_code == 201 and shown.status_code == 201
    hidden_code = hidden.json()["code"]
    shown_code = shown.json()["code"]

    other = _client(tmp_path, app_engine, requester["login"])
    listed = {item["code"] for item in other.get(f"/api/v1/projects/{project['slug']}/requests").json()}
    assert shown_code in listed
    assert hidden_code not in listed
    assert other.get(f"/api/v1/projects/{project['slug']}/requests/{hidden_code}").status_code == 404
    assert other.get(f"/api/v1/projects/{project['slug']}/requests/{shown_code}").status_code == 200

    # The admin sees both.
    admin_listed = {item["code"] for item in admin_client.get(f"/api/v1/projects/{project['slug']}/requests").json()}
    assert {hidden_code, shown_code} <= admin_listed


def test_t_b2_15_target_of_another_project_is_not_visible(app_engine: Engine, tmp_path: Path) -> None:
    own = make_project(app_engine)
    other = make_project(app_engine)
    requester = make_user(app_engine, own, "requester")
    foreign = make_target(app_engine, other)  # a real target that exists only in the other project
    client = _client(tmp_path, app_engine, requester["login"])
    # Master 17.6: a foreign target gets the same 404 and body as a key that exists nowhere, so nothing is leaked.
    response = _post(client, own["slug"], foreign["key"], "b215-key-foreign")
    unknown = _post(client, own["slug"], "target-not-in-this-project", "b215-key-unknown")
    assert response.status_code == unknown.status_code == 404
    assert response.json() == unknown.json() == {"detail": "not found"}
    assert client.get(f"/api/v1/projects/{own['slug']}/requests").json() == []
