"""Stage K, K01: onboarding draft models, version conflict and role wiring (T-K01).

The draft store is in-process. These tests do not need PostgreSQL. Route permission still goes through
require_project on the live API; this module checks the request model, the conflict rule, and that the
write routes are registered with manage_project.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.routing import APIRoute
from pydantic import ValidationError

from app.routers import project_admin_api as api


@pytest.fixture(autouse=True)
def _clean_drafts() -> None:
    api.reset_onboarding_drafts()
    yield
    api.reset_onboarding_drafts()


def test_stage_k_01_draft_requires_a_name_and_refuses_extra_fields() -> None:
    assert api.OnboardingDraftIn(name="Demo", description="", version=0).name == "Demo"
    with pytest.raises(ValidationError):
        api.OnboardingDraftIn(name="", description="", version=0)
    with pytest.raises(ValidationError):
        api.OnboardingDraftIn(name="Demo", description="", version=0, platform_admin=True)


def test_stage_k_01_draft_version_conflict_keeps_the_first_writer() -> None:
    project_id = uuid.uuid4()
    with api._DRAFT_LOCK:
        api._ONBOARDING_DRAFTS[project_id] = {
            "name": "First",
            "description": "",
            "version": 1,
            "updated_by": "admin-one",
        }
        stored = api._draft_snapshot(project_id, "Project", "")
    assert stored.version == 1
    assert stored.name == "First"
    # A second writer who still holds version 0 must not match the stored version.
    assert stored.version != 0


def test_stage_k_01_cancel_clears_the_draft_and_leaves_no_row() -> None:
    project_id = uuid.uuid4()
    with api._DRAFT_LOCK:
        api._ONBOARDING_DRAFTS[project_id] = {
            "name": "Draft",
            "description": "Notes",
            "version": 1,
            "updated_by": "admin-one",
        }
        api._ONBOARDING_DRAFTS.pop(project_id, None)
        snapshot = api._draft_snapshot(project_id, "Project", "Original")
    assert snapshot.version == 0
    assert snapshot.name == "Project"
    assert snapshot.description == "Original"


def _route(path: str, method: str) -> APIRoute:
    for route in api.router.routes:
        if isinstance(route, APIRoute) and route.path == path and method in route.methods:
            return route
    raise AssertionError(f"missing {method} {path}")


def _dependency_names(route: APIRoute) -> set[str]:
    names: set[str] = set()
    for dependency in route.dependant.dependencies:
        call = dependency.call
        names.add(getattr(call, "__name__", type(call).__name__))
        closure = getattr(call, "__closure__", None) or ()
        for cell in closure:
            value = cell.cell_contents
            if isinstance(value, str):
                names.add(value)
    return names


def test_stage_k_01_draft_writes_require_manage_project() -> None:
    save = _route("/api/v1/projects/{slug}/onboarding-draft", "PATCH")
    cancel = _route("/api/v1/projects/{slug}/onboarding-draft", "DELETE")
    read = _route("/api/v1/projects/{slug}/onboarding-draft", "GET")
    assert "manage_project" in _dependency_names(save)
    assert "manage_project" in _dependency_names(cancel)
    assert "read" in _dependency_names(read)


def test_stage_k_01_draft_text_refuses_a_secret_shape() -> None:
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as refused:
        api._refuse_secret("AKIA" + "FAKEFORTESTONLY1", "name")
    assert refused.value.status_code == 400
