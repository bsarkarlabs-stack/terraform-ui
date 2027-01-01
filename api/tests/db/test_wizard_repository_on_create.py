"""Create Project wizard, step 2 on create (migration 0035 column): a GitHub repository is recorded as the project's
`primary` connection, and a chosen local source is linked by name only. Other providers are reported, not stored.
Real PostgreSQL 16 as the runtime role. Test-only identities. Runs in the `tests` Compose service only."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import Engine, select

from app.db.schema import project_drafts, repository_connections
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
    assert result["repository"] == {"status": "recorded"}
    assert result["warning"] is None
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
    assert result["repository"] == {"status": "not_recorded", "reason": "provider_not_supported_yet"}
    assert "only GitHub" in result["warning"]
    assert _connections(app_engine, slug) == []
    assert _project_rows(app_engine, slug) == 1


def test_repository_failure_rolls_back_the_project_and_the_draft_can_be_retried(
    app_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One transaction: when the repository step fails, no project row, no audit row and no 'created' draft remain,
    so the retry creates the project instead of answering 409."""
    req = _request(app_engine)
    admin = _identity(app_engine, admin=True)
    slug = _slug()
    draft = api.create_draft(api.DraftCreateIn(payload=_payload(slug)), req, admin)
    draft_id = uuid.UUID(draft.id)

    def _fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated repository failure")

    monkeypatch.setattr(api, "_record_repository", _fail)
    with pytest.raises(RuntimeError):
        api.create(draft_id, req, admin)
    assert _project_rows(app_engine, slug) == 0
    with app_engine.connect() as conn:
        status = conn.execute(select(project_drafts.c.status).where(project_drafts.c.id == draft_id)).scalar_one()
    assert status == "draft"

    monkeypatch.undo()
    result = api.create(draft_id, req, admin)
    assert result["slug"] == slug
    assert result["repository"] == {"status": "recorded"}
    assert _project_rows(app_engine, slug) == 1
    assert _connections(app_engine, slug) == [("primary", "github", "example-org/payments-terraform", "main", None)]


def test_suggested_targets_are_returned_and_none_is_created(app_engine: Engine) -> None:
    slug = _slug()
    payload = _payload(slug)
    payload["cloud"] = {"region": "ap-south-1"}
    payload["environments"] = ["uat", "production", "dev"]
    result = _create(app_engine, payload)
    assert [item["key"] for item in result["suggested_targets"]] == ["uat", "production"]
    assert result["unmapped_environments"] == ["dev"]
    assert _project_targets(app_engine, slug) == 0


def _project_rows(engine: Engine, slug: str) -> int:
    from app.db.schema import projects

    with engine.connect() as conn:
        return len(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).all())


def _project_targets(engine: Engine, slug: str) -> int:
    from app.db.schema import projects, targets

    with engine.connect() as conn:
        project_id = conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()
        return len(conn.execute(select(targets.c.id).where(targets.c.project_id == project_id)).all())
