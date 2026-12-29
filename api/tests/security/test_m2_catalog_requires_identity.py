"""M2 (security): the catalog routes require a caller identity.

/api/v1/catalog/resources and /api/v1/catalog/resources/{type}/form read the pinned provider catalog. They must refuse
an anonymous caller (401 or 403) and keep answering an authenticated caller (200). The authenticated case uses the
same test identity as the contract tests (dependency override of current_identity), so it needs no PostgreSQL.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.main import create_app
from app.store.requests import InMemoryRequestStore

RESOURCES_PATH = "/api/v1/catalog/resources"
FORM_PATH = "/api/v1/catalog/resources/aws_instance/form"
REFUSED = (401, 403)


def _anonymous_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # Default auth mode: no identity source is configured, so no caller is authenticated.
    monkeypatch.setenv("SBE_AUTH_MODE", "none")
    return TestClient(create_app(store=InMemoryRequestStore()))


def _authenticated_client() -> TestClient:
    app = create_app(store=InMemoryRequestStore())
    app.dependency_overrides[current_identity] = lambda: Identity(user_id=uuid.UUID(int=1), login="contract-test")
    return TestClient(app)


def test_m2_anonymous_get_catalog_resources_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _anonymous_client(monkeypatch).get(RESOURCES_PATH)
    assert response.status_code in REFUSED, response.text


def test_m2_anonymous_get_catalog_form_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    response = _anonymous_client(monkeypatch).get(FORM_PATH)
    assert response.status_code in REFUSED, response.text


@pytest.mark.parametrize("path", [RESOURCES_PATH, FORM_PATH], ids=["resources", "form"])
def test_m2_authenticated_caller_still_gets_catalog(path: str) -> None:
    response = _authenticated_client().get(path)
    assert response.status_code == 200, response.text
