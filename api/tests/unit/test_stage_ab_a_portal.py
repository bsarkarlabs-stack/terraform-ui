"""Stage A (phase 02-portal-form) tests: S-05 and T1-01 to T1-07. No PostgreSQL needed.

The routes and the request rules run for real. Only the database is replaced by a scripted fake: every SELECT returns
the next value in the script, and every INSERT is recorded, so the tests can check what would have been written.
T1-08 (browser form) is a web check and is not covered here.

This module also holds the fakes that tests/unit/test_stage_ab_b_backend.py imports.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.auth.rbac import ProjectContext
from app.config import AppSettings
from app.main import create_app
from app.services.requests_db import create_request, dashboard_actor
from app.store.requests import InMemoryRequestStore

PROJECT_ID = uuid.UUID(int=10)
TARGET_UUID = uuid.UUID(int=20)
IDENTITY = Identity(user_id=uuid.UUID(int=1), login="tester")
BASE = "/api/v1/projects/demo"
VALIDATE = f"{BASE}/subnets/validate"

VALID_BODY: dict[str, str] = {
    "target_key": "unified-uat",
    "vpc_id": "vpc-mock-01",
    "subnet_name": "demo-private-c",
    "cidr": "10.10.3.0/24",
    "az": "mock-az-a",
    "route_table_id": "rtb-mock-private",
}


class FakeResult:
    def __init__(self, value: Any) -> None:
        self.value = value

    def first(self) -> Any:
        return self.value

    def scalar(self) -> Any:
        return self.value

    def scalar_one(self) -> Any:
        return self.value

    def scalar_one_or_none(self) -> Any:
        return self.value

    def all(self) -> list[Any]:
        if self.value is None:
            return []
        return list(self.value) if isinstance(self.value, list) else [self.value]

    def scalars(self) -> list[Any]:
        return self.all()


@dataclass
class FakeConn:
    """Scripted connection. SELECTs pop the next scripted value; INSERTs are recorded in `inserts`."""

    script: list[Any] = field(default_factory=list)
    inserts: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def execute(self, statement: Any) -> FakeResult:
        if getattr(statement, "is_insert", False):
            self.inserts.append((statement.table.name, dict(statement.compile().params)))
            return FakeResult(uuid.uuid4())  # an INSERT ... RETURNING id
        if "FROM inventory_items" in str(statement):
            return FakeResult([])  # no inventory: the mock VPC fixture stands in, and its rules still run
        if "FROM stacks" in str(statement):
            return FakeResult([])  # no active stack: create leaves stack_id NULL in these scripted tests
        if not self.script:
            raise AssertionError(f"unscripted query: {str(statement)[:200]}")
        return FakeResult(self.script.pop(0))

    @contextmanager
    def begin_nested(self) -> Iterator[None]:
        yield

    def rows(self, table: str) -> list[dict[str, Any]]:
        return [params for name, params in self.inserts if name == table]


@dataclass
class FakeEngine:
    conn: FakeConn

    @contextmanager
    def begin(self) -> Iterator[FakeConn]:
        yield self.conn

    @contextmanager
    def connect(self) -> Iterator[FakeConn]:
        yield self.conn


def settings(auth_mode: str = "none", app_env: str = "test") -> AppSettings:
    return AppSettings(
        app_env=app_env,
        database_url=None,
        auth_mode=auth_mode,
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="memory",
    )


def make_app(conn: FakeConn | None = None, app_settings: AppSettings | None = None) -> FastAPI:
    return create_app(
        store=InMemoryRequestStore(),
        engine=FakeEngine(conn or FakeConn()),  # type: ignore[arg-type]
        app_settings=app_settings or settings(),
    )


def as_identity(app: FastAPI, identity: Identity = IDENTITY) -> None:
    app.dependency_overrides[current_identity] = lambda: identity


def project_dependencies(app: FastAPI) -> set[Callable[..., Any]]:
    """The require_project(...) closures used by the routes, so a test can give a fixed project role."""
    found: set[Callable[..., Any]] = set()
    for route in app.routes:
        stack = [getattr(route, "dependant", None)]
        while stack:
            current = stack.pop()
            if current is None:
                continue
            for sub in current.dependencies:
                qualname = getattr(sub.call, "__qualname__", "")
                if qualname.startswith("require_project.<locals>.dependency"):
                    found.add(sub.call)
                stack.append(sub)
    return found


def with_role(app: FastAPI, role: str) -> None:
    ctx = ProjectContext(project_id=PROJECT_ID, slug="demo", identity=IDENTITY, role=role)
    for dependency in project_dependencies(app):
        app.dependency_overrides[dependency] = lambda: ctx


def admin_client(conn: FakeConn) -> TestClient:
    """Admin role skips the target-membership query, so the only SELECT is the target lookup.

    APP_ENV=local, where the mock VPC fixture applies (GAP-27)."""
    app = make_app(conn, settings(app_env="local"))
    as_identity(app)
    with_role(app, "admin")
    return TestClient(app)


def target_row() -> SimpleNamespace:
    return SimpleNamespace(id=TARGET_UUID)


# --- S-05: bad input is a 400 with field names, never a 500 -----------------------------------------------------


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda b: b.update(cidr=12345), id="wrong-type"),
        pytest.param(lambda b: b.update(subnet_name="x" * 200), id="long-string"),
        pytest.param(lambda b: b.update(cidr="10.10.3.0/24" + "9" * 300), id="very-long-cidr"),
        pytest.param(lambda b: b.update(account_id="123456789012"), id="unknown-field"),
        pytest.param(lambda b: b.pop("az"), id="missing-field"),
    ],
)
def test_s05_bad_form_input_is_400_not_500(mutate: Callable[[dict[str, Any]], None]) -> None:
    client = admin_client(FakeConn())
    body: dict[str, Any] = dict(VALID_BODY)
    mutate(body)
    response = client.post(VALIDATE, json=body)
    assert response.status_code == 400
    assert response.json()["valid"] is False
    assert response.json()["errors"]


def test_s05_invalid_json_is_400_not_500() -> None:
    client = admin_client(FakeConn())
    response = client.post(VALIDATE, content=b"{not json", headers={"content-type": "application/json"})
    assert response.status_code == 400


def test_s05_error_names_the_bad_field() -> None:
    client = admin_client(FakeConn())
    response = client.post(VALIDATE, json={**VALID_BODY, "subnet_name": "x" * 200})
    assert response.status_code == 400
    assert "subnet_name" in response.json()["errors"]


# --- T1-01: the form lists only live UAT VPCs ---------------------------------------------------------------


def test_t1_01_uat_target_lists_only_its_live_vpc() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.get(f"{BASE}/targets/unified-uat/vpcs")
    assert response.status_code == 200
    assert [vpc["id"] for vpc in response.json()] == ["vpc-mock-01"]


def test_t1_01_staging_target_lists_no_uat_vpcs() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.get(f"{BASE}/targets/client-staging/vpcs")
    assert response.status_code == 200
    assert response.json() == []


def test_t1_01_unknown_target_is_404() -> None:
    client = admin_client(FakeConn(script=[None]))
    assert client.get(f"{BASE}/targets/ghost/vpcs").status_code == 404


# --- T1-02, T1-03, T1-04: subnet rules at the API ------------------------------------------------------------


def test_t1_02_cidr_outside_vpc_is_400() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.post(VALIDATE, json={**VALID_BODY, "cidr": "192.168.0.0/24"})
    assert response.status_code == 400
    assert "inside the VPC range" in response.json()["errors"]["cidr"]


def test_t1_03_cidr_overlapping_existing_subnet_is_400() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.post(VALIDATE, json={**VALID_BODY, "cidr": "10.10.1.128/25"})
    assert response.status_code == 400
    assert "Overlaps existing subnet" in response.json()["errors"]["cidr"]


def test_t1_04_az_outside_region_is_400() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.post(VALIDATE, json={**VALID_BODY, "az": "mock-az-z"})
    assert response.status_code == 400
    assert "not in this VPC's region" in response.json()["errors"]["az"]


def test_valid_subnet_passes_validation() -> None:
    client = admin_client(FakeConn(script=[target_row()]))
    response = client.post(VALIDATE, json=VALID_BODY)
    assert response.status_code == 200
    assert response.json() == {"valid": True, "errors": {}}


# --- T1-05: the backend resolves the account from the registry, the browser never sends it ------------------


def test_t1_05_body_cannot_carry_account_or_region() -> None:
    client = admin_client(FakeConn())
    response = client.post(VALIDATE, json={**VALID_BODY, "account_id": "123456789012", "region": "mock-region"})
    assert response.status_code == 400
    errors = response.json()["errors"]
    assert "account_id" in errors and "region" in errors
    assert "123456789012" not in response.text  # the refused value is not echoed back


def test_t1_05_validate_accepts_vpc_id() -> None:
    # Current contract: validate and create take vpc_id. The VPC name is display-only.
    client = admin_client(FakeConn(script=[target_row(), target_row()]))
    accepted = client.post(VALIDATE, json=VALID_BODY)
    assert accepted.status_code == 200
    assert accepted.json() == {"valid": True, "errors": {}}

    named = client.post(VALIDATE, json={**VALID_BODY, "vpc_id": "mock-main-vpc"})
    assert named.status_code == 404

    extra = client.post(VALIDATE, json={**VALID_BODY, "vpc_name": "mock-main-vpc"})
    assert extra.status_code == 400
    assert "vpc_name" in extra.json()["errors"]


# --- T1-06: a valid request is stored as Pending, with an audit event ----------------------------------------

CONFIG: dict[str, Any] = {
    "vpc_id": "vpc-mock-01",
    "cidr_block": "10.10.3.0/24",
    "availability_zone": "mock-az-a",
    "route_table_id": "rtb-mock-private",
    "subnet_name": "demo-private-c",
}


def _create(conn: FakeConn, key: str, configuration: dict[str, Any] | None = None) -> tuple[uuid.UUID, str, bool]:
    return create_request(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT_ID,
        actor=dashboard_actor(IDENTITY),
        idempotency_key=key,
        target_key="unified-uat",
        operation="create",
        resource_type="aws_subnet",
        summary="Private subnet in the mock VPC",
        configuration=configuration or CONFIG,
    )


def test_t1_06_new_request_is_stored_pending_with_audit_event() -> None:
    conn = FakeConn(script=[target_row(), None])  # target lookup, no earlier idempotency record
    _, code, created = _create(conn, "key-t1-06")
    assert created is True
    (request_row,) = conn.rows("requests")
    assert request_row["state"] == "Pending"
    assert request_row["origin"] == "dashboard"
    (audit_row,) = conn.rows("audit_events")
    assert audit_row["action"] == "request.create"
    assert audit_row["outcome"] == "allowed"
    assert audit_row["target_id"] == code


# --- T1-07: unauthorised callers are refused on every endpoint --------------------------------------------------


def test_t1_07_viewer_gets_403_on_validate_and_the_denial_is_audited() -> None:
    conn = FakeConn(script=[PROJECT_ID, "viewer"])  # project lookup, then the caller's role
    app = make_app(conn)
    as_identity(app)
    client = TestClient(app)
    response = client.post(VALIDATE, json=VALID_BODY)
    assert response.status_code == 403
    (audit_row,) = conn.rows("audit_events")
    assert audit_row["action"] == "access.denied"
    assert audit_row["outcome"] == "denied"


def test_t1_07_non_member_gets_404_not_403() -> None:
    # Current contract (Stage B, B.2): an unknown project or a non-member gets the same 404, so existence is not leaked.
    conn = FakeConn(script=[PROJECT_ID, None])
    app = make_app(conn)
    as_identity(app)
    response = TestClient(app).get(f"{BASE}/targets/unified-uat/vpcs")
    assert response.status_code == 404


def test_auth_refusal_is_raised_before_any_body_check() -> None:
    # A refused caller never reaches the form rules (no 400 detail leaks to a non-member).
    conn = FakeConn(script=[PROJECT_ID, None])
    app = make_app(conn)
    as_identity(app)
    response = TestClient(app).post(VALIDATE, json={"not": "a form"})
    assert response.status_code == 404
