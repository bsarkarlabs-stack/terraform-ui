"""K04 project activation across tenants on real PostgreSQL 16 (T-K04). Flag project_activation on, real memberships.

A project admin of one project cannot read or activate another project, even with that project's slug, its target key
and a digest from their own project. Two projects with the same display name never share configuration. The route
registration of both K04 routes on the real app is asserted here too (app.main is not imported by the unit file).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.schema import (
    audit_events,
    aws_accounts,
    project_memberships,
    projects,
    repository_connections,
    stacks,
    targets,
)
from app.main import create_app
from app.services.project_activation import ACTIVATE_ACTION
from app.settings import McpSettings
from tests.db.helpers import insert_user, uid

FLAG = "project_activation"
KEY = "unified-uat"
PREVIEW = "/api/v1/projects/{slug}/activation/preview"
ACTIVATION = "/api/v1/projects/{slug}/activation"


def _mcp(tmp_path: Path) -> McpSettings:
    return McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )


def _app(tmp_path: Path, engine: Engine, login: str) -> FastAPI:
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        features=frozenset({FLAG}),
    )
    return create_app(_mcp(tmp_path), app_settings=settings, engine=engine)


def _project(engine: Engine, name: str, tag: str, login: str) -> dict[str, Any]:
    """One project with an admin member, a verified account, an active repository connection, and one routable target
    (key unified-uat) with one active stack. Every value that differs between projects carries the tag."""
    slug = f"k04-{tag}-{uid()}"
    user_id = insert_user(login, f"K04 admin {tag}")
    with engine.begin() as conn:
        project_id = conn.execute(insert(projects).values(slug=slug, name=name).returning(projects.c.id)).scalar_one()
        conn.execute(insert(project_memberships).values(project_id=project_id, user_id=user_id, role="admin"))
        account_id = conn.execute(
            insert(aws_accounts)
            .values(
                project_id=project_id,
                label=f"acct-{tag}-{uid()}",
                environment="uat",
                account_ref=f"ref-{tag}-{uid()}",
                connection_status="verified",
                status="active",
            )
            .returning(aws_accounts.c.id)
        ).scalar_one()
        target_id = conn.execute(
            insert(targets)
            .values(
                project_id=project_id,
                aws_account_id=account_id,
                key=KEY,
                label=f"Unified UAT {tag}",
                environment="uat",
                region_label="region-1",
                status="active",
            )
            .returning(targets.c.id)
        ).scalar_one()
        repository_id = conn.execute(
            insert(repository_connections)
            .values(
                project_id=project_id,
                label=f"repo-{tag}-{uid()}",
                repo_ref=f"owner/{tag}-{uid()}",
                status="active",
            )
            .returning(repository_connections.c.id)
        ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=project_id,
                target_id=target_id,
                repository_connection_id=repository_id,
                source_dir=f"stacks/{tag}",
                status="active",
            )
        )
    return {"id": project_id, "slug": slug, "login": login}


def _audit_rows(engine: Engine, project_id: Any) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                audit_events.c.action,
                audit_events.c.outcome,
                audit_events.c.actor_id,
                audit_events.c.target_id,
                audit_events.c.detail,
            )
            .where(audit_events.c.project_id == project_id)
            .order_by(audit_events.c.id)
        ).mappings()
        return [dict(row) for row in rows]


def _target_count(engine: Engine, project_id: Any) -> int:
    with engine.connect() as conn:
        return len(conn.execute(select(targets.c.id).where(targets.c.project_id == project_id)).all())


def test_project_a_admin_cannot_read_or_activate_project_b(tmp_path: Path, app_engine: Engine) -> None:
    login_a, login_b = f"k04-a-{uid()}", f"k04-b-{uid()}"
    a = _project(app_engine, "Acme K04", "tenant-a", login_a)
    b = _project(app_engine, "Acme K04 Other", "tenant-b", login_b)
    before_targets = _target_count(app_engine, b["id"])
    before_audit = _audit_rows(app_engine, b["id"])

    with TestClient(_app(tmp_path, app_engine, login_a)) as client:
        # A legitimate digest of tenant A, sent with tenant B's slug and tenant B's target key.
        digest_a = client.get(PREVIEW.format(slug=a["slug"])).json()["digest"]
        get_b = client.get(PREVIEW.format(slug=b["slug"]))
        post_b = client.post(ACTIVATION.format(slug=b["slug"]), json={"preview_digest": digest_a, "target_keys": [KEY]})

    assert get_b.status_code == 404
    assert post_b.status_code == 404
    assert _target_count(app_engine, b["id"]) == before_targets
    new_rows = _audit_rows(app_engine, b["id"])[len(before_audit) :]
    # The only new rows in project B are the access.denied rows that require_project writes for each refused request
    # (existing behaviour, one per request). No activation row is written in project B.
    assert len(new_rows) == 2
    assert all(
        row["action"] == "access.denied"
        and row["outcome"] == "denied"
        and row["actor_id"] == login_a
        and row["detail"] == {"permission": "manage_project", "role": "none"}
        for row in new_rows
    )
    assert not [row for row in _audit_rows(app_engine, b["id"]) if row["action"] == ACTIVATE_ACTION]


def test_two_projects_with_the_same_display_name_never_share_configuration(tmp_path: Path, app_engine: Engine) -> None:
    login_a, login_b = f"k04-pa-{uid()}", f"k04-pb-{uid()}"
    a = _project(app_engine, "Acme K04 Pair", "tenant-a", login_a)
    b = _project(app_engine, "Acme K04 Pair", "tenant-b", login_b)

    with TestClient(_app(tmp_path, app_engine, login_a)) as client_a:
        preview_a = client_a.get(PREVIEW.format(slug=a["slug"])).json()
        activated = client_a.post(
            ACTIVATION.format(slug=a["slug"]),
            json={"preview_digest": preview_a["digest"], "target_keys": [KEY]},
        )
    with TestClient(_app(tmp_path, app_engine, login_b)) as client_b:
        preview_b = client_b.get(PREVIEW.format(slug=b["slug"])).json()
        stale = client_b.post(
            ACTIVATION.format(slug=b["slug"]),
            json={"preview_digest": preview_a["digest"], "target_keys": [KEY]},
        )

    # Each preview shows only its own stack, account and target.
    assert {route["stack_source_dir"] for route in preview_a["routes"]} == {"stacks/tenant-a"}
    assert {route["stack_source_dir"] for route in preview_b["routes"]} == {"stacks/tenant-b"}
    assert "tenant-b" not in str(preview_a) and "tenant-a" not in str(preview_b)
    assert preview_a["digest"] != preview_b["digest"]

    # A's activation touches A only; B has no active target and no activation row.
    assert activated.status_code == 201
    assert preview_b["active_target_keys"] == [] and preview_b["stale_activation"] is False
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_preview"
    a_activations = [r for r in _audit_rows(app_engine, a["id"]) if r["action"] == ACTIVATE_ACTION]
    b_activations = [r for r in _audit_rows(app_engine, b["id"]) if r["action"] == ACTIVATE_ACTION]
    assert [(r["outcome"], r["target_id"]) for r in a_activations] == [("allowed", KEY)]
    assert [r["outcome"] for r in b_activations] == ["denied"]  # B's refused attempt, recorded in B only


def test_both_k04_routes_are_registered_on_the_app(tmp_path: Path, app_engine: Engine) -> None:
    settings = AppSettings(app_env="local", database_url=None, auth_mode="local_test", dev_user_login="x")
    app = create_app(_mcp(tmp_path), app_settings=settings, engine=app_engine)
    registered = {(route.path, method) for route in app.routes for method in (getattr(route, "methods", None) or set())}
    assert (PREVIEW, "GET") in registered
    assert (ACTIVATION, "POST") in registered
