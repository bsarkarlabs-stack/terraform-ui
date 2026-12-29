"""Stage K, K-3 (target and stack API): unit-tier checks for T-K-04 and T-K-05.

K-3 waits on owner items (docs/planning/02k-stage-k-onboarding.md, section 2). Both tests are strict xfail: they fail
today because the behaviour is not built, and they must start passing (and be unmarked) when K-3 lands.

- T-K-04 waits on OWN-1 (the target environment rule). Today add_target has no environment check.
- T-K-05 waits on OWN-2 (the K-3 gate). Today there is no read-only stack list route.

T-K-06 (a duplicate state key gets 409 in the same project, is allowed in another project, and every write is audited)
needs PostgreSQL for the per-project uniqueness, so it belongs to the database tier, not here.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from app.routers import project_admin_api as api
from app.routers import projects_api
from tests.unit.test_stage_k_support import FakeEngine, project_context, request_for, spy_audit


@pytest.fixture
def audit_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    return spy_audit(monkeypatch)


@pytest.mark.xfail(strict=True, reason="K-3 waits on OWN-1 owner item")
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


@pytest.mark.xfail(strict=True, reason="K-3 waits on OWN-2 owner item")
def test_stage_k_03_t_k_05_a_read_only_stack_list_route_exists_under_the_project_path() -> None:
    routes = {
        (route.path, method) for route in projects_api.router.routes for method in getattr(route, "methods", set())
    }

    assert ("/api/v1/projects/{slug}/stacks", "GET") in routes
