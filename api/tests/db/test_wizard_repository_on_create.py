"""Create Project wizard, step 2 on create (migration 0035 column): a GitHub repository is recorded as the project's
`primary` connection, and a chosen local source is linked by name only. Other providers are reported, not stored.
Real PostgreSQL 16 as the runtime role. Test-only identities. Runs in the `tests` Compose service only."""

from __future__ import annotations

import threading
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import Engine, select, update

from app.db.schema import project_drafts, projects, repository_connections
from app.routers import project_drafts_api as api
from app.routers.project_admin_api import check_project_create, insert_project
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
    assert [item["key"] for item in result["suggested_targets"]] == ["uat", "production", "dev"]
    assert [item["environment"] for item in result["suggested_targets"]] == ["uat", "production", "dev"]
    assert result["unmapped_environments"] == []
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


# Concurrency and races on real PostgreSQL. Each test holds the draft row lock from a second connection, so the request
# under test is blocked on the lock, and the outcome after the holder commits is what PostgreSQL decides.
# NOT YET RUN: status is "implemented, not verified" until run in the tests container on PostgreSQL 16.


def _draft(engine: Engine, payload: dict, admin: object) -> uuid.UUID:
    draft = api.create_draft(api.DraftCreateIn(payload=payload), _request(engine), admin)
    return uuid.UUID(draft.id)


def _project_rows(engine: Engine, slug: str) -> int:
    with engine.connect() as conn:
        return len(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).all())


def _draft_row(engine: Engine, draft_id: uuid.UUID) -> tuple[str, dict]:
    with engine.connect() as conn:
        row = conn.execute(
            select(project_drafts.c.status, project_drafts.c.payload).where(project_drafts.c.id == draft_id)
        ).one()
    return row.status, row.payload


def _run_in_thread(call) -> tuple[threading.Thread, dict]:
    outcome: dict = {}

    def _target() -> None:
        try:
            outcome["result"] = call()
        except HTTPException as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()
    return thread, outcome


def test_a_second_concurrent_create_waits_for_the_first_and_gets_the_409(app_engine: Engine) -> None:
    slug = _slug()
    req = _request(app_engine)
    admin = _identity(app_engine, admin=True)
    draft_id = _draft(app_engine, _payload(slug), admin)
    body = check_project_create({"slug": slug, "name": "Payments UAT", "description": ""})

    first = app_engine.connect()
    tx = first.begin()
    try:
        # The first create, up to its commit: the draft lock, the project, and the draft marked created.
        first.execute(select(project_drafts.c.status).where(project_drafts.c.id == draft_id).with_for_update()).first()
        insert_project(first, admin, body)
        thread, outcome = _run_in_thread(lambda: api.create(draft_id, req, admin))
        thread.join(timeout=1.0)
        assert thread.is_alive(), "the second create must block on the draft row lock"
        first.execute(
            update(project_drafts).where(project_drafts.c.id == draft_id).values(status="created", project_slug=slug)
        )
        tx.commit()
    finally:
        if tx.is_active:
            tx.rollback()
        first.close()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert outcome["error"].status_code == 409
    assert outcome["error"].detail == api.DRAFT_CREATED_DETAIL
    assert _project_rows(app_engine, slug) == 1


def test_a_slug_taken_by_another_project_is_refused_and_the_draft_stays_a_draft(app_engine: Engine) -> None:
    slug = _slug()
    req = _request(app_engine)
    admin = _identity(app_engine, admin=True)
    api.create(_draft(app_engine, _payload(slug), admin), req, admin)
    second = _draft(app_engine, _payload(slug), admin)
    with pytest.raises(HTTPException) as refused:
        api.create(second, req, admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.PROJECT_SLUG_TAKEN_DETAIL
    assert _draft_row(app_engine, second)[0] == "draft"
    assert _project_rows(app_engine, slug) == 1


def test_a_save_that_waits_behind_a_create_is_refused_and_keeps_the_created_payload(app_engine: Engine) -> None:
    slug = _slug()
    req = _request(app_engine)
    admin = _identity(app_engine, admin=True)
    draft_id = _draft(app_engine, _payload(slug), admin)
    changed = _payload(slug)
    changed["project"]["name"] = "Changed while creating"

    creator = app_engine.connect()
    tx = creator.begin()
    try:
        # A create holds the draft row lock and has not committed yet. The save reads the draft as still a draft, and
        # its UPDATE waits on the same row.
        creator.execute(
            select(project_drafts.c.status).where(project_drafts.c.id == draft_id).with_for_update()
        ).first()
        thread, outcome = _run_in_thread(lambda: api.save_draft(draft_id, api.DraftSaveIn(payload=changed), req, admin))
        thread.join(timeout=1.0)
        assert thread.is_alive(), "the save's UPDATE must wait on the draft row lock"
        creator.execute(
            update(project_drafts).where(project_drafts.c.id == draft_id).values(status="created", project_slug=slug)
        )
        tx.commit()
    finally:
        if tx.is_active:
            tx.rollback()
        creator.close()
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert outcome["error"].status_code == 409
    assert outcome["error"].detail == api.DRAFT_CREATED_DETAIL
    assert _draft_row(app_engine, draft_id)[1]["project"]["name"] == "Payments UAT"
