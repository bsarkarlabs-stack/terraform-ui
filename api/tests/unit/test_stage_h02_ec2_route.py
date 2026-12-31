"""H02 eligibility route (POST /api/v1/projects/{slug}/ec2-pilot/eligibility). Synthetic facts only, no database.

The flag ec2_pilot is registered in FEATURES by the fixture below, so this file runs before the shared flag list
lists it. The router is imported only inside the fixture, after the flag is registered.
"""

from __future__ import annotations

import importlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from types import ModuleType
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.identity import Identity, current_identity
from app.config import AppSettings
from app.feature_flags import FEATURES, Feature

FLAG = "ec2_pilot"
PROJECT = uuid.UUID(int=0xC1)
MEMBER = uuid.UUID(int=0x51)
ACCOUNT = "synthetic-uat-account"
VPC = "vpc-synthetic0001"


@pytest.fixture()
def route(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setitem(FEATURES, FLAG, Feature("H02", "test registration", accepted=False))
    return importlib.import_module("app.routers.projects_ec2_pilot_api")


def _body(**changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "evidence_source": "synthetic",
        "region": "us-east-1",
        "account_ref": ACCOUNT,
        "account_verified": True,
        "stack_source_dir": "17-ec2-pilot",
        "vpc": {"vpc_id": VPC, "cidr": "10.20.0.0/16", "account_ref": ACCOUNT, "state": "available"},
        "subnet": {
            "subnet_id": "subnet-synthetic0001",
            "vpc_id": VPC,
            "cidr": "10.20.10.0/24",
            "availability_zone": "us-east-1a",
            "state": "available",
        },
        "image": {"image_id": "ami-synthetic0001", "architecture": "x86_64", "verified": True},
        "instance_type": {"name": "t3.micro", "architectures": ["x86_64", "arm64"]},
        "volumes": [{"size_gib": 20, "encrypted": True}],
        "security_groups": [{"group_id": "sg-synthetic0001", "vpc_id": VPC, "shared": False, "open_to_world": False}],
        "profile": {
            "name": "synthetic-ec2-profile",
            "account_ref": ACCOUNT,
            "verified": True,
            "wildcard_actions": False,
        },
        "dependency": {
            "state_key": "uat/01-vpc/terraform.tfstate",
            "verified": True,
            "outputs": ["vpc_id", "subnet_ids"],
        },
        "state_key": "uat/17-ec2-pilot/terraform.tfstate",
    }
    body.update(changes)
    return body


class _Result:
    def __init__(self, value: Any = None, rows: list[Any] | None = None) -> None:
        self._value = value
        self._rows = rows or []

    def scalar_one_or_none(self) -> Any:
        return self._value

    def all(self) -> list[Any]:
        return self._rows


class _Row:
    def __init__(self, source_dir: str, state_key_ref: str | None) -> None:
        self.source_dir = source_dir
        self.state_key_ref = state_key_ref


class _FakeConn:
    """Answers only the membership, project and stack statements of the request path. Any INSERT is recorded."""

    def __init__(self, role: str | None, writes: list[str]) -> None:
        self._role = role
        self._writes = writes

    def execute(self, statement: Any) -> _Result:
        text = str(statement)
        if text.startswith(("INSERT", "UPDATE", "DELETE")):
            self._writes.append(text[:20])
            return _Result()
        if "FROM project_memberships" in text:
            return _Result(self._role)
        if "FROM projects" in text:
            return _Result(PROJECT)
        if "FROM stacks" in text:
            return _Result(rows=[_Row("01-vpc", "uat/01-vpc/terraform.tfstate"), _Row("02-eks", None)])
        raise AssertionError(f"unexpected statement: {text[:80]}")


class _FakeEngine:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    @contextmanager
    def begin(self) -> Iterator[_FakeConn]:
        yield self._conn

    @contextmanager
    def connect(self) -> Iterator[_FakeConn]:
        yield self._conn


def _client(route: ModuleType, *, role: str | None, flag_on: bool, writes: list[str]) -> TestClient:
    app = FastAPI()
    features = frozenset({FLAG}) if flag_on else frozenset()
    app.state.app_settings = replace(AppSettings.from_env(), features=features)
    app.include_router(route.router)
    app.dependency_overrides[current_identity] = lambda: Identity(MEMBER, "test-member", False)
    app.state.engine = _FakeEngine(_FakeConn(role, writes))
    return TestClient(app)


def test_flag_off_answers_404_before_anything_else(route: ModuleType) -> None:
    writes: list[str] = []
    client = _client(route, role="viewer", flag_on=False, writes=writes)
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body())
    assert response.status_code == 404
    assert writes == []


@pytest.mark.parametrize("role", ["viewer", "requester", "approver", "auditor", "admin"])
def test_every_project_role_can_read_the_eligibility(route: ModuleType, role: str) -> None:
    writes: list[str] = []
    client = _client(route, role=role, flag_on=True, writes=writes)
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["next_action"] == "cursor_patch"
    assert body["simulated"] is True
    assert body["read_only"] is True
    assert writes == [], "the check is read-only: no write may happen"


def test_a_non_member_gets_404(route: ModuleType) -> None:
    client = _client(route, role=None, flag_on=True, writes=[])
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body())
    assert response.status_code == 404


def test_live_evidence_is_answered_with_a_field_error_not_a_success(route: ModuleType) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body(evidence_source="live"))
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert "evidence_source" in body["errors"]
    assert body["next_action"] == "stop"


def test_an_existing_stack_directory_and_backend_key_are_refused_server_side(route: ModuleType) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])
    response = client.post(
        "/api/v1/projects/acme/ec2-pilot/eligibility",
        json=_body(stack_source_dir="01-vpc", state_key="uat/01-vpc/terraform.tfstate"),
    )
    body = response.json()
    assert body["ok"] is False
    assert "stack_source_dir" in body["errors"]
    assert "state_key" in body["errors"]


def test_an_existing_ec2_root_in_the_project_is_refused(route: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])

    def with_ec2(conn: Any, project_id: uuid.UUID) -> tuple[frozenset[str], frozenset[str], bool]:
        return frozenset({"17-ec2-old"}), frozenset(), True

    monkeypatch.setattr(route, "load_existing_stacks", with_ec2)
    body = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body()).json()
    assert body["ok"] is False
    assert "EC2 root" in body["errors"]["stack_source_dir"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("unexpected", "x"),
        ("vpc", {"vpc_id": VPC, "cidr": "10.20.0.0/16", "account_ref": ACCOUNT, "state": "available", "extra": 1}),
        ("volumes", [{"size_gib": 20, "encrypted": True, "kms": "x"}]),
    ],
)
def test_unknown_fields_are_refused_before_any_check(route: ModuleType, field: str, value: Any) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body(**{field: value}))
    assert response.status_code == 422


def test_an_oversized_list_is_refused_before_any_check(route: ModuleType) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])
    volumes = [{"size_gib": 10, "encrypted": True} for _ in range(17)]
    response = client.post("/api/v1/projects/acme/ec2-pilot/eligibility", json=_body(volumes=volumes))
    assert response.status_code == 422


def test_unencrypted_disk_and_shared_group_are_reported_per_field(route: ModuleType) -> None:
    client = _client(route, role="admin", flag_on=True, writes=[])
    body = client.post(
        "/api/v1/projects/acme/ec2-pilot/eligibility",
        json=_body(
            volumes=[{"size_gib": 20, "encrypted": False}],
            security_groups=[{"group_id": "sg-x", "vpc_id": VPC, "shared": True, "open_to_world": False}],
        ),
    ).json()
    assert "volumes" in body["errors"]
    assert "security_group_ids" in body["errors"]
