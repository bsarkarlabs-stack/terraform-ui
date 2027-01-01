"""Create Project wizard, step 2 on create (migration 0035 column): a GitHub repository is recorded as the project's
`primary` connection, and a chosen local source is linked by name only. Other providers are reported, not stored.
Real PostgreSQL 16 as the runtime role. Test-only identities. Runs in the `tests` Compose service only."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, select

from app.db.schema import repository_connections
from app.routers import project_drafts_api as api
from tests.db.test_project_drafts import TAGS, _identity, _request, _slug


def _payload(slug: str, provider: str = "github", source: str | None = None) -> dict:
    git = {
        "provider": provider,
        "repository_url": "https://github.com/example-org/payments-terraform",
        "default_branch": "main",
        "branches": ["main"],
    }
    if source is not None:
        git["source_name"] = source
    return {
        "project": {"slug": slug, "name": "Payments UAT", "description": "", "tags": dict(TAGS), "custom_tags": []},
        "git": git,
        "terraform": {"directory": "envs/uat"},
    }


def _connections(engine: Engine, slug: str) -> list[tuple]:
    from app.db.schema import projects

    with engine.connect() as conn:
        project_id = conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()
        rows = conn.execute(
            select(
                repository_connections.c.label,
                repository_connections.c.provider,
                repository_connections.c.repo_ref,
                repository_connections.c.default_branch,
                repository_connections.c.source_name,
            ).where(repository_connections.c.project_id == project_id)
        ).all()
    return [tuple(row) for row in rows]


def _create(engine: Engine, payload: dict) -> dict:
    req = _request(engine)
    admin = _identity(engine, admin=True)
    draft = api.create_draft(api.DraftCreateIn(payload=payload), req, admin)
    return api.create(uuid.UUID(draft.id), req, admin)


def test_github_repository_is_recorded_as_primary_on_create(app_engine: Engine) -> None:
    slug = _slug()
    result = _create(app_engine, _payload(slug))
    assert result["repository"] == "recorded"
    assert _connections(app_engine, slug) == [("primary", "github", "example-org/payments-terraform", "main", None)]


def test_chosen_source_is_linked_by_name_when_the_registry_knows_it(
    app_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "load_registry", lambda environ: {"dummy-tf": "/srv/linked/dummy-tf"})
    slug = _slug()
    _create(app_engine, _payload(slug, source="dummy-tf"))
    [row] = _connections(app_engine, slug)
    assert row[4] == "dummy-tf"


def test_unknown_source_name_is_not_linked_and_no_path_is_stored(
    app_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "load_registry", lambda environ: {"dummy-tf": "/srv/linked/dummy-tf"})
    slug = _slug()
    _create(app_engine, _payload(slug, source="gone-away"))
    [row] = _connections(app_engine, slug)
    assert row[4] is None


def test_non_github_provider_is_reported_and_no_connection_is_written(app_engine: Engine) -> None:
    slug = _slug()
    payload = _payload(slug, provider="gitlab")
    payload["git"]["repository_url"] = "https://gitlab.com/example-org/payments-terraform"
    result = _create(app_engine, payload)
    assert result["repository"].startswith("not_recorded")
    assert _connections(app_engine, slug) == []
