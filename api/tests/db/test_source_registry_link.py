"""D6 on real PostgreSQL 16: a repository connection is linked to one name in the operator's source registry.

The UI and the API see names only. The claim resolver turns the linked name into a local path. A viewer may not link.
Synthetic identifiers; a local temporary Git repository; no network, no AWS.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select

from app.db.schema import audit_events, repository_connections, requests
from app.discovery.source_registry import REGISTRY_FILE_ENV
from app.services.workspace import WorkspaceError
from app.services.workspace_binding import database_resolver
from tests.db.helpers import new_request
from tests.db.stage_b_support import make_project, make_source_repo, make_target, make_user
from tests.db.test_e02_cursor_context_view import _client


@pytest.fixture(autouse=True)
def _local_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")


def _connection(engine: Engine, project: dict[str, Any], label: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(repository_connections).values(
                project_id=project["id"],
                label=label,
                provider="github",
                repo_ref="example-org/demo-repo",
                default_branch="main",
                status="unverified",
            )
        )


def test_link_by_name_resolves_to_the_registry_path_and_stays_private(
    app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_source_repo(tmp_path)
    registry = tmp_path / "sources.json"
    registry.write_text(json.dumps({"sources": {"demo-repo": {"path": str(source)}}}), encoding="utf-8")
    monkeypatch.setenv(REGISTRY_FILE_ENV, str(registry))

    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    viewer = make_user(app_engine, project, "viewer")
    target = make_target(app_engine, project)
    _connection(app_engine, project, "demo")
    with app_engine.begin() as conn:
        request_id = new_request(conn, project["id"], target["id"], user_id=admin["id"])
        code_text = conn.execute(select(requests.c.code).where(requests.c.id == request_id)).scalar_one()
    api = f"/api/v1/projects/{project['slug']}"

    with _client(app_engine, tmp_path, project["slug"], admin["login"]) as client:
        names = client.get(f"{api}/source-registry")
        assert names.status_code == 200 and names.json() == {"names": ["demo-repo"]}
        assert str(source) not in names.text  # the path never reaches the UI

        # Before linking: the claim has no source.
        resolve = database_resolver(app_engine, {REGISTRY_FILE_ENV: str(registry), "APP_ENV": "local"})
        with pytest.raises(WorkspaceError):
            resolve(code_text)

        assert client.patch(f"{api}/repositories/demo/source", json={"source_name": "not-listed"}).status_code == 400
        # A path in the body is refused as an unknown field (the app answers validation errors with 400 or 422).
        refused = client.patch(f"{api}/repositories/demo/source", json={"path": str(source)})
        assert refused.status_code in (400, 422) and str(source) not in refused.text
        assert client.patch(f"{api}/repositories/missing/source", json={"source_name": "demo-repo"}).status_code == 404

        linked = client.patch(f"{api}/repositories/demo/source", json={"source_name": "demo-repo"})
        assert linked.status_code == 200, linked.text
        assert linked.json() == {"label": "demo", "source_name": "demo-repo"}
        assert str(source) not in linked.text

    # The claim now resolves the linked name to the registry path.
    binding = database_resolver(app_engine, {REGISTRY_FILE_ENV: str(registry), "APP_ENV": "local"})(code_text)
    assert binding.source == source

    with app_engine.begin() as conn:
        actions = conn.execute(select(audit_events.c.action)).scalars().all()
    assert "repository.link_source" in actions

    # A viewer may read the names but may not link.
    with _client(app_engine, tmp_path, project["slug"], viewer["login"]) as other:
        assert other.patch(f"{api}/repositories/demo/source", json={"source_name": None}).status_code == 403

    # Unlinking removes the source again.
    with _client(app_engine, tmp_path, project["slug"], admin["login"]) as client:
        assert client.patch(f"{api}/repositories/demo/source", json={"source_name": None}).status_code == 200
    with pytest.raises(WorkspaceError):
        database_resolver(app_engine, {REGISTRY_FILE_ENV: str(registry), "APP_ENV": "local"})(code_text)

