"""AWS and Git connection references: the test and retry routes must find the label that save stored. Host only.

No outside call. The simulated test answers unavailable and never opens a network connection.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext
from app.config import AppSettings
from app.main import create_app
from app.services.connections import reset_connections
from app.store.requests import InMemoryRequestStore

ADMIN = Identity(uuid.UUID(int=1), "test-admin", True)
PROJECT_ID = uuid.UUID(int=9)


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    reset_connections()
    yield
    reset_connections()


def _client() -> TestClient:
    base = AppSettings(
        app_env="test",
        database_url=None,
        auth_mode="none",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="memory",
    )
    settings = replace(base, features=frozenset({"connection_tests"}))
    app = create_app(store=InMemoryRequestStore(), app_settings=settings, engine=None)  # type: ignore[arg-type]
    app.dependency_overrides[current_identity] = lambda: ADMIN
    ctx = ProjectContext(project_id=PROJECT_ID, slug="demo", identity=ADMIN, role="admin")
    for route in app.routes:
        stack = [getattr(route, "dependant", None)]
        while stack:
            current = stack.pop()
            if current is None:
                continue
            for sub in current.dependencies:
                if getattr(sub.call, "__qualname__", "").startswith("require_project.<locals>.dependency"):
                    app.dependency_overrides[sub.call] = lambda: ctx
                stack.append(sub)
    return TestClient(app)


def test_save_strips_the_label_and_test_finds_it_with_the_same_spaces() -> None:
    client = _client()
    saved = client.post(
        "/api/v1/projects/demo/connection-refs",
        json={"kind": "git", "label": "  platform-repo  ", "reference": "platform-repo-ref"},
    )
    assert saved.status_code == 201
    assert saved.json()["label"] == "platform-repo"

    padded = client.post(
        "/api/v1/projects/demo/connection-refs/test",
        json={"kind": "git", "label": "  platform-repo  "},
    )
    assert padded.status_code == 200
    assert padded.json()["status"] == "unavailable"

    plain = client.post(
        "/api/v1/projects/demo/connection-refs/retry",
        json={"kind": "git", "label": "platform-repo"},
    )
    assert plain.status_code == 200


def test_test_and_retry_still_refuse_a_label_that_was_never_saved() -> None:
    client = _client()
    client.post(
        "/api/v1/projects/demo/connection-refs",
        json={"kind": "aws", "label": "uat-account", "reference": "uat-ref"},
    )
    for path in ("test", "retry"):
        response = client.post(
            f"/api/v1/projects/demo/connection-refs/{path}",
            json={"kind": "aws", "label": "  missing-account  "},
        )
        assert response.status_code == 404
        assert response.json() == {"detail": "not found"}
