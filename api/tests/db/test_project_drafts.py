"""Create Project wizard drafts on real PostgreSQL 16 as the runtime role (migration 0032). Test-only identities.

A draft is private to its creator. Saving never creates a project. Creation needs the platform admin right and a valid
draft, and the draft then keeps the slug it created. Runs in the `tests` Compose service only."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import Engine, select

from app.auth.identity import Identity
from app.db.schema import project_drafts, projects
from app.routers import project_drafts_api as api
from tests.db.stage_b_support import uid

TAGS = {
    "Project": "payments",
    "Environment": "uat",
    "Owner": "platform-team",
    "Application": "ledger api",
    "CostCenter": "CC-1042",
    "BusinessUnit": "Finance",
    "ManagedBy": "terraform",
    "DataClassification": "confidential",
    "Criticality": "high",
}


def _request(engine: Engine) -> SimpleNamespace:
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=engine)))


def _identity(engine: Engine, *, admin: bool = False) -> Identity:
    from tests.db.stage_b_support import insert_user

    login = f"wizard-{uid()}"
    return Identity(user_id=insert_user(login, "Wizard"), login=login, platform_admin=admin)


def _valid_payload(slug: str) -> dict:
    return {
        "project": {"slug": slug, "name": "Payments UAT", "description": "", "tags": dict(TAGS), "custom_tags": []},
        "git": {
            "provider": "github",
            "repository_url": "https://github.com/example-org/payments-terraform",
            "default_branch": "main",
            "branches": ["main"],
        },
        "terraform": {"directory": "envs/uat"},
    }


def _slug() -> str:
    return f"wiz-{uid()}".lower()[:40]


def test_draft_is_saved_read_and_listed_only_by_its_creator(app_engine: Engine) -> None:
    req = _request(app_engine)
    owner = _identity(app_engine)
    other = _identity(app_engine)

    created = api.create_draft(
        api.DraftCreateIn(name="Payments", step=2, payload={"project": {"name": "draft"}}),
        req,
        owner,
    )
    draft_id = uuid.UUID(created.id)
    assert created.status == "draft" and created.step == 2

    saved = api.save_draft(draft_id, api.DraftSaveIn(step=5, payload={"project": {"name": "later"}}), req, owner)
    assert saved.step == 5 and saved.payload == {"project": {"name": "later"}}

    assert [d.id for d in api.list_drafts(req, owner)] == [created.id]
    assert api.list_drafts(req, other) == []
    for call in (
        lambda: api.read_draft(draft_id, req, other),
        lambda: api.save_draft(draft_id, api.DraftSaveIn(payload={}), req, other),
        lambda: api.validate(draft_id, req, other),
    ):
        with pytest.raises(HTTPException) as refused:
            call()
        assert refused.value.status_code == 404


def test_validate_reports_each_step_and_is_not_ready_when_invalid(app_engine: Engine) -> None:
    req = _request(app_engine)
    owner = _identity(app_engine)
    created = api.create_draft(api.DraftCreateIn(payload={"project": {"slug": "Bad Slug"}}), req, owner)
    report = api.validate(uuid.UUID(created.id), req, owner)
    assert report.ready is False
    assert report.steps[1].status == "invalid"
    assert report.steps[3].status == "not_validated"


def test_create_refused_without_platform_admin_then_creates_with_a_valid_draft(app_engine: Engine) -> None:
    req = _request(app_engine)
    slug = _slug()
    owner = _identity(app_engine)  # not a platform admin
    draft = api.create_draft(api.DraftCreateIn(payload=_valid_payload(slug)), req, owner)
    draft_id = uuid.UUID(draft.id)

    with pytest.raises(HTTPException) as refused:
        api.create(draft_id, req, owner)
    assert refused.value.status_code == 403

    admin = Identity(user_id=owner.user_id, login=owner.login, platform_admin=True)
    result = api.create(draft_id, req, admin)
    assert result["slug"] == slug

    with app_engine.connect() as conn:
        assert conn.execute(select(projects.c.slug).where(projects.c.slug == slug)).scalar_one() == slug
        row = conn.execute(select(project_drafts).where(project_drafts.c.id == draft_id)).one()
    assert row.status == "created" and row.project_slug == slug

    with pytest.raises(HTTPException) as again:
        api.create(draft_id, req, admin)
    assert again.value.status_code == 409
    assert again.value.detail == api.DRAFT_CREATED_DETAIL
    with pytest.raises(HTTPException) as locked:
        api.save_draft(draft_id, api.DraftSaveIn(payload={}), req, owner)
    assert locked.value.status_code == 409


def test_invalid_draft_cannot_create_and_writes_no_project(app_engine: Engine) -> None:
    req = _request(app_engine)
    slug = _slug()
    payload = _valid_payload(slug)
    payload["project"]["tags"]["Owner"] = ""
    admin = _identity(app_engine, admin=True)
    draft = api.create_draft(api.DraftCreateIn(payload=payload), req, admin)

    with pytest.raises(HTTPException) as refused:
        api.create(uuid.UUID(draft.id), req, admin)
    assert refused.value.status_code == 422
    assert "project.tags.Owner" in str(refused.value.detail)

    with app_engine.connect() as conn:
        assert conn.execute(select(projects.c.id).where(projects.c.slug == slug)).first() is None


def test_account_id_in_a_draft_is_refused_before_it_is_stored(app_engine: Engine) -> None:
    req = _request(app_engine)
    owner = _identity(app_engine)
    payload = _valid_payload(_slug())
    payload["project"]["tags"]["CostCenter"] = "123456789012"
    with pytest.raises(HTTPException) as refused:
        api.create_draft(api.DraftCreateIn(payload=payload), req, owner)
    assert refused.value.status_code == 400


def test_slug_already_used_is_reported_at_check_time_and_refused_at_create(app_engine: Engine) -> None:
    req = _request(app_engine)
    slug = _slug()
    admin = _identity(app_engine, admin=True)
    first = api.create_draft(api.DraftCreateIn(payload=_valid_payload(slug)), req, admin)
    api.create(uuid.UUID(first.id), req, admin)  # the short name now belongs to a project

    second = api.create_draft(api.DraftCreateIn(payload=_valid_payload(slug)), req, admin)
    report = api.validate(uuid.UUID(second.id), req, admin)
    assert report.ready is False
    assert report.steps[1].status == "invalid"
    assert any(issue["field"] == "project.slug" for issue in report.steps[1].issues)

    with pytest.raises(HTTPException) as refused:
        api.create(uuid.UUID(second.id), req, admin)
    assert refused.value.status_code == 409
    assert refused.value.detail == api.PROJECT_SLUG_TAKEN_DETAIL


def test_secret_shaped_text_is_refused_on_save_even_in_a_stored_step(app_engine: Engine) -> None:
    req = _request(app_engine)
    owner = _identity(app_engine)
    payload = _valid_payload(_slug())
    payload["cloud"] = {"account_label": "password=wizard-test-123"}
    with pytest.raises(HTTPException) as refused:
        api.create_draft(api.DraftCreateIn(payload=payload), req, owner)
    assert refused.value.status_code == 400
    assert refused.value.detail["field"] == "payload.cloud.account_label"
    assert "wizard-test-123" not in str(refused.value.detail)
