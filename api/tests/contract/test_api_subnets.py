import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.auth.identity import Identity, current_identity
from app.main import create_app
from app.store.requests import InMemoryRequestStore

# These contract tests check the mock registry rules, not authentication. The identity is supplied by an
# override; the 401 for an unidentified caller is checked separately below. The store is injected explicitly,
# because this module builds the app at import time, before the test environment fixture runs.
_app = create_app(store=InMemoryRequestStore())
_app.dependency_overrides[current_identity] = lambda: Identity(user_id=uuid.UUID(int=1), login="contract-test")
client = TestClient(_app)


def test_t_b2_10_unauthenticated_caller_gets_401_on_mock_registry() -> None:
    anonymous = TestClient(create_app())
    assert anonymous.get("/api/v1/targets").status_code == 401
    assert anonymous.get("/api/v1/targets/unified-uat/vpcs").status_code == 401
    assert anonymous.post("/api/v1/subnets/validate", json=GOOD).status_code == 401


GOOD = {
    "target_id": "unified-uat",
    "vpc_id": "vpc-mock-01",
    "subnet_name": "pt-test-private-a",
    "cidr": "10.10.3.0/24",
    "az": "mock-az-a",
    "route_table_id": "rtb-mock-private",
}


def test_docs_are_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # Production settings: persistent store with a database URL. create_engine does not connect, so no server
    # is needed to build the app; the docs routes never touch the database.
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("SBE_STORE", "postgres")
    engine = create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unused")
    client_without_docs = TestClient(create_app(engine=engine))
    assert client_without_docs.get("/docs").status_code == 404
    assert client_without_docs.get("/openapi.json").status_code == 404


def test_docs_are_on_only_for_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    client_local = TestClient(create_app())
    assert client_local.get("/docs").status_code == 200


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_targets_list_has_no_account_ids() -> None:
    response = client.get("/api/v1/targets")
    assert response.status_code == 200
    body = response.text
    assert "account" not in body.lower()
    assert "arn:" not in body


def test_vpcs_for_known_target() -> None:
    response = client.get("/api/v1/targets/unified-uat/vpcs")
    assert response.status_code == 200
    assert response.json()[0]["id"] == "vpc-mock-01"


def test_unknown_target_is_404() -> None:
    assert client.get("/api/v1/targets/nope/vpcs").status_code == 404


def test_t1_01_target_without_vpcs_lists_none() -> None:
    # Only the UAT target has a mock VPC; staging must not leak UAT VPCs into its list.
    response = client.get("/api/v1/targets/client-staging/vpcs")
    assert response.status_code == 200
    assert response.json() == []


def test_t1_05_unknown_target_on_validate_is_404() -> None:
    # The browser cannot choose an account by sending a made-up target; the registry decides.
    response = client.post("/api/v1/subnets/validate", json=GOOD | {"target_id": "made-up-target"})
    assert response.status_code == 404


def test_valid_subnet_returns_200() -> None:
    response = client.post("/api/v1/subnets/validate", json=GOOD)
    assert response.status_code == 200
    assert response.json() == {"valid": True, "errors": {}}


def test_t1_02_invalid_cidr_returns_400_with_field_error() -> None:
    response = client.post("/api/v1/subnets/validate", json=GOOD | {"cidr": "10.11.0.0/24"})
    assert response.status_code == 400
    assert "cidr" in response.json()["errors"]


def test_t1_05_vpc_is_resolved_from_registry_and_unknown_vpc_is_404() -> None:
    response = client.post("/api/v1/subnets/validate", json=GOOD | {"vpc_id": "vpc-unknown"})
    assert response.status_code == 404


def test_s05_unknown_field_is_400_not_500() -> None:
    response = client.post("/api/v1/subnets/validate", json=GOOD | {"account_id": "123"})
    assert response.status_code == 400
    assert response.status_code != 500


def test_s05_missing_field_is_400_not_500() -> None:
    body = {k: v for k, v in GOOD.items() if k != "cidr"}
    response = client.post("/api/v1/subnets/validate", json=body)
    assert response.status_code == 400
    assert "cidr" in response.json()["errors"]


def test_s05_overlong_name_is_400() -> None:
    response = client.post("/api/v1/subnets/validate", json=GOOD | {"subnet_name": "x" * 500})
    assert response.status_code == 400
