"""M4 (security): a hidden target must answer exactly like an unknown target.

A target is hidden when it is restricted (it has target memberships) and the caller is not one of its members. The
spec says hidden means 404. Today the two routes that name a target answer differently:
- POST .../requests: hidden -> 403 (after a denial audit row); unknown -> 400 "unknown target" (requests_api.py)
- POST .../discovery/runs: hidden -> 403; unknown -> 404 (services/inventory.py start_run, inventory_api.py)
so a caller can tell that a hidden target exists. These tests pin the required behaviour:
- test 1: hidden and unknown targets give the same status (404) and the same body, byte for byte;
- test 2: a target the caller can see, but whose target role lacks the permission, still gets 403 (no over-hiding);
- test 3: the hidden refusal shows nothing about the target in the body, and the denial is still audited.

Every test needs PostgreSQL 16 (runtime role sbe_app), so each one is skipped without the Compose test database.
"""

# ruff: noqa: F811 - the PostgreSQL fixtures are imported from tests/db and requested by name in the test signatures

from __future__ import annotations

import os
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext, visible_target_ids
from app.config import AppSettings
from app.db.schema import audit_events
from app.main import create_app
from app.settings import McpSettings
from tests.db.conftest import app_engine, owner_engine  # noqa: F401 - PostgreSQL fixtures, skipped without env
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user

pytestmark = pytest.mark.skipif(
    not (os.environ.get("TEST_OWNER_DATABASE_URL") and os.environ.get("TEST_APP_DATABASE_URL")),
    reason="needs PostgreSQL (owner run)",
)

# The 404 body the codebase uses for a missing or hidden resource (see requests_api.py diff, inventory_api.py).
NOT_FOUND_BODY: dict[str, str] = {"detail": "not found"}
ROUTES = ["requests", "discovery_runs"]


@pytest.fixture(autouse=True)
def _postgres_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests use the persistent store, as tests/db does (the memory store is never used here)."""
    monkeypatch.setenv("SBE_STORE", "postgres")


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


def _attempt(client: TestClient, slug: str, route: str, target_key: str) -> Any:
    """One write that names a target, on one of the two routes. Every attempt gets its own Idempotency-Key."""
    headers = {"Idempotency-Key": f"m4-{uuid.uuid4().hex}"}
    if route == "requests":
        body = {
            "target_key": target_key,
            "operation": "create",
            "resource_type": "aws_subnet",
            "summary": "Subnet for the app tier",
            "configuration": dict(GOOD_CONFIG),
        }
        return client.post(f"/api/v1/projects/{slug}/requests", json=body, headers=headers)
    assert route == "discovery_runs", route
    return client.post(f"/api/v1/projects/{slug}/discovery/runs", json={"target": target_key}, headers=headers)


def _denied_target_keys(engine: Engine, login: str) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.target_id).where(
                audit_events.c.action == "access.denied",
                audit_events.c.actor_id == login,
                audit_events.c.target_type == "target",
            )
        ).all()
    return [row.target_id for row in rows]


@pytest.mark.parametrize("route", ROUTES)
def test_m4_1_hidden_and_unknown_target_answer_identically(app_engine: Engine, tmp_path: Path, route: str) -> None:
    # Expected on main: hidden -> 403 and unknown -> 400 (requests) or 404 (discovery). Required: both 404, same body.
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    make_target(app_engine, project)  # an open target, so the project is not empty
    hidden = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    unknown_key = f"m4-no-such-target-{uuid.uuid4().hex[:12]}"

    client = _client(tmp_path, app_engine, requester["login"])
    hidden_response = _attempt(client, project["slug"], route, hidden["key"])
    unknown_response = _attempt(client, project["slug"], route, unknown_key)

    assert hidden_response.status_code == 404, hidden_response.text
    assert unknown_response.status_code == 404, unknown_response.text
    assert hidden_response.json() == NOT_FOUND_BODY
    assert unknown_response.json() == NOT_FOUND_BODY
    assert hidden_response.headers["content-type"] == unknown_response.headers["content-type"]


@pytest.mark.parametrize("route", ROUTES)
def test_m4_2_visible_target_without_permission_still_gets_403(app_engine: Engine, tmp_path: Path, route: str) -> None:
    # Guards against over-hiding: the target is visible to the caller (a viewer may read it), so a refused write is
    # 403 and not 404. Passes on main and must keep passing after the fix.
    project = make_project(app_engine)
    requester = make_user(app_engine, project, "requester")
    viewer_target = make_target(app_engine, project, restricted_to=[(requester, "viewer")])

    ctx = ProjectContext(
        project_id=project["id"],
        slug=project["slug"],
        identity=Identity(user_id=requester["id"], login=requester["login"]),
        role="requester",
    )
    with app_engine.connect() as conn:
        assert viewer_target["id"] in visible_target_ids(conn, ctx, "read")  # precondition: the target is visible

    client = _client(tmp_path, app_engine, requester["login"])
    response = _attempt(client, project["slug"], route, viewer_target["key"])
    assert response.status_code == 403, response.text
    assert response.json() != NOT_FOUND_BODY


@pytest.mark.parametrize("route", ROUTES)
def test_m4_3_hidden_refusal_body_reveals_nothing_about_the_target(
    app_engine: Engine, tmp_path: Path, route: str
) -> None:
    # Expected on main: the hidden body names the refusal ("not allowed ...") and the unknown body differs.
    # Required: the two bodies are byte-identical, neither echoes the target key or the reason, and the hidden
    # refusal is still recorded as an access.denied audit row (admins read it; callers never do).
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    requester = make_user(app_engine, project, "requester")
    hidden = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    unknown_key = f"m4-no-such-target-{uuid.uuid4().hex[:12]}"

    client = _client(tmp_path, app_engine, requester["login"])
    hidden_response = _attempt(client, project["slug"], route, hidden["key"])
    unknown_response = _attempt(client, project["slug"], route, unknown_key)

    assert hidden_response.content == unknown_response.content
    body_text = hidden_response.text.lower()
    assert hidden["key"].lower() not in body_text
    for reveal in ("restricted", "member", "permission", "role", "not allowed", "forbidden", "denied"):
        assert reveal not in body_text, reveal
    assert hidden["key"] in _denied_target_keys(app_engine, requester["login"])
