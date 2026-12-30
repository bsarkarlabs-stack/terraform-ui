"""Catalog HTTP endpoints (T1-09 to T1-13 over HTTP). Every catalog route needs an identity (M2): an anonymous call is
refused with 401, and the rules below run as an authenticated user."""

import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.main import create_app


def _app_as_user() -> FastAPI:
    """The app with the identity dependency answered by a test user. No database and no auth bypass in the app."""
    app = create_app()
    app.dependency_overrides[current_identity] = lambda: Identity(user_id=uuid.uuid4(), login="catalog-test")
    return app


def test_anonymous_catalog_calls_are_401() -> None:
    # The default auth mode is "none": no identity, so every catalog route refuses the call.
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/catalog/resources").status_code == 401
        assert client.get("/api/v1/catalog/resources", params={"state": "enabled"}).status_code == 401
        assert client.get("/api/v1/catalog/resources/aws_instance/form").status_code == 401


def test_list_enabled_returns_only_enabled_types() -> None:
    with TestClient(_app_as_user()) as client:
        response = client.get("/api/v1/catalog/resources", params={"state": "enabled"})
    assert response.status_code == 200
    body = response.json()
    types = {item["resource_type"] for item in body["items"]}
    assert types == {"aws_subnet", "aws_instance", "aws_security_group", "aws_eks_cluster", "aws_vpc"}
    assert all(item["state"] == "enabled" for item in body["items"])
    assert body["provider_version"] == "5.100.0"


def test_list_all_includes_discovered_and_blocked_states() -> None:
    with TestClient(_app_as_user()) as client:
        body = client.get("/api/v1/catalog/resources").json()
    states = {item["state"] for item in body["items"]}
    assert states == {"discovered", "enabled", "blocked"}
    blocked = [i["resource_type"] for i in body["items"] if i["state"] == "blocked"]
    assert blocked and all(
        name.startswith(("aws_iam_", "aws_kms_", "aws_organizations_", "aws_sts_")) for name in blocked
    )


def test_unknown_state_filter_is_a_400() -> None:
    with TestClient(_app_as_user()) as client:
        response = client.get("/api/v1/catalog/resources", params={"state": "live"})
    assert response.status_code == 400


def test_form_for_enabled_type_is_200() -> None:
    with TestClient(_app_as_user()) as client:
        response = client.get("/api/v1/catalog/resources/aws_instance/form")
    assert response.status_code == 200
    assert {f["name"] for f in response.json()["fields"]} >= {"ami", "instance_type", "subnet_id"}


def test_form_for_blocked_or_discovered_type_is_403() -> None:
    with TestClient(_app_as_user()) as client:
        blocked = client.get("/api/v1/catalog/resources/aws_iam_role/form")
        discovered = client.get("/api/v1/catalog/resources/aws_s3_bucket/form")
    assert blocked.status_code == 403
    assert discovered.status_code == 403


def test_form_for_unknown_type_is_404() -> None:
    with TestClient(_app_as_user()) as client:
        response = client.get("/api/v1/catalog/resources/aws_not_a_thing/form")
    assert response.status_code == 404
