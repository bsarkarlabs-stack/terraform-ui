"""Stage K, K-3 (target and stack API): unit-tier checks for T-K-04 and T-K-05.

- T-K-04 (D-031 / OWN-1): a target environment must match its AWS account. A mismatch is 400 on field
  `environment`, with no target row and no audit entry.
- T-K-05 (D-031 / OWN-2): project members get a read-only GET /api/v1/projects/{slug}/stacks on projects_api.

T-K-06 (a duplicate state key gets 409 in the same project, is allowed in another project, and every write is audited)
needs PostgreSQL for the per-project uniqueness, so it belongs to the database tier, not here.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from app.discovery.config import ConnectionDetailError
from app.routers import project_admin_api as api
from app.routers import projects_api
from app.services.stack_admin import (
    check_depends_on,
    check_target_matches_account_environment,
    dependency_creates_cycle,
)
from tests.unit.test_stage_k_support import FakeEngine, project_context, request_for, spy_audit


@pytest.fixture
def audit_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    return spy_audit(monkeypatch)


def test_stage_k_03_t_k_04_target_environment_must_match_its_account_and_is_refused_with_400(
    audit_calls: list[dict[str, object]],
) -> None:
    # The account "uat-main" is a uat account; the target asks for production. Under OWN-1 proposal (a), refused.
    account_row = SimpleNamespace(id=uuid.uuid4(), environment="uat")
    engine = FakeEngine(scalar=account_row.id, row=account_row)
    body = api.TargetIn(
        key="prod-main",
        label="Production main",
        aws_account_label="uat-main",
        environment="production",
        region_label="eu-west-1",
    )

    with pytest.raises(HTTPException) as refused:
        api.add_target(body=body, request=request_for(engine), ctx=project_context())

    assert refused.value.status_code == 400
    assert refused.value.detail["field"] == "environment"
    assert audit_calls == []  # no target row and no audit row


def test_stage_k_03_t_k_05_a_read_only_stack_list_route_exists_under_the_project_path() -> None:
    routes = {
        (route.path, method) for route in projects_api.router.routes for method in getattr(route, "methods", set())
    }

    assert ("/api/v1/projects/{slug}/stacks", "GET") in routes


def test_stage_k_03_matching_target_environment_is_accepted_by_the_helper() -> None:
    check_target_matches_account_environment("uat", "uat")
    check_target_matches_account_environment("production", "production")


def test_stage_k_03_mismatched_target_environment_is_refused_by_the_helper() -> None:
    with pytest.raises(ConnectionDetailError) as refused:
        check_target_matches_account_environment("production", "uat")

    assert refused.value.field == "environment"


def test_stage_k_03_matching_target_environment_is_accepted_on_add_target(
    audit_calls: list[dict[str, object]],
) -> None:
    account_row = SimpleNamespace(id=uuid.uuid4(), environment="uat")
    engine = FakeEngine(scalar=account_row.id, row=account_row)
    body = api.TargetIn(
        key="uat-main",
        label="UAT main",
        aws_account_label="uat-main",
        environment="uat",
        region_label="eu-west-1",
    )

    created = api.add_target(body=body, request=request_for(engine), ctx=project_context())

    assert created.environment == "uat"
    assert created.key == "uat-main"
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "target.create"


def test_stage_k_03_stack_in_accepts_an_optional_dependency() -> None:
    body = api.StackIn(target_key="uat-main", source_dir="stacks/app", depends_on="uat-main:stacks/network")
    assert body.depends_on == "uat-main:stacks/network"
    assert check_depends_on("uat-main:stacks/network") == "uat-main:stacks/network"


def test_stage_k_03_a_cyclic_stack_dependency_is_refused() -> None:
    edges = {"uat-main:stacks/network": "uat-main:stacks/app"}
    assert dependency_creates_cycle(edges, "uat-main:stacks/app", "uat-main:stacks/network") is True
    assert dependency_creates_cycle(edges, "uat-main:stacks/db", "uat-main:stacks/network") is False
    assert dependency_creates_cycle({}, "uat-main:stacks/app", "uat-main:stacks/app") is True
