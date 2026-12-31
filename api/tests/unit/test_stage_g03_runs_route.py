"""Stage G03 run timeline route (T-G03, wiring check). Simulated only.

The route is mounted on a small FastAPI app with the real router and the real `simulated_apply` feature check.
Membership (`require_project("read")`) needs the database, so its dependency is replaced in this test only.
Every other path (flag, service lookup, project scope, output shape) is the real code.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import runs_api
from app.secrets.reference import reset_references, store_reference
from app.services.approval_policy import PlanSummary
from app.services.dispatch_service import SimulatedDispatcher
from app.services.simulated_apply import ApprovalEvidence, PlanRecord, SimulatedApplyService
from app.services.simulated_apply_store import MemoryApplyStore
from app.stage_g.run_correlation import RunRegistry
from app.stage_g.source_binding import Expectation, SourceBinding
from app.stage_g.workflow_dispatch import DummyProtectedWorkflow

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
SHA = "0123456789abcdef0123456789abcdef01234567"
REFERENCE = "projects/demo/workflow-ref"
DIGEST = hashlib.sha256(b"plan-route").hexdigest()
UNKNOWN_OPERATION = "0" * 32


class _Gate:
    """Test-only approval source. Grants the one plan of this test."""

    def approval_for(self, request_id: str, plan_digest: str) -> ApprovalEvidence | None:
        return ApprovalEvidence(
            request_id=request_id,
            plan_digest=plan_digest,
            approver="approver-2",
            approval_id=str(uuid.UUID(int=7)),
        )


@pytest.fixture(autouse=True)
def _clean_references() -> None:
    reset_references()
    store_reference(REFERENCE, fingerprint="sha256:" + "a" * 64)
    yield
    reset_references()


def _app(flag_on: bool, service: SimulatedApplyService | None) -> FastAPI:
    app = FastAPI()
    app.include_router(runs_api.router)
    app.state.app_settings = SimpleNamespace(features=frozenset({"simulated_apply"}) if flag_on else frozenset())
    if service is not None:
        app.state.simulated_apply = service
    # Membership is a database check. Replace only the membership dependency for this route test.
    for dependency in runs_api.router.dependencies:
        if dependency.dependency.__qualname__.startswith("require_project"):
            app.dependency_overrides[dependency.dependency] = lambda: None
    return app


def _service_with_operation(project: str) -> tuple[SimulatedApplyService, str]:
    expected = Expectation(
        tenant_id="tenant-a",
        account_id="123456789012",
        role_ref="role/plan-benign",
        backend="backend-benign",
        branch="release/app-1",
        workflow_ref="main",
    )
    binding = SourceBinding(
        tenant_id="tenant-a",
        account_id="123456789012",
        role_ref="role/plan-benign",
        backend="backend-benign",
        branch="release/app-1",
        source_sha=SHA,
        workflow_ref="main",
    )
    service = SimulatedApplyService(
        SimulatedDispatcher(DummyProtectedWorkflow(default_ref="main"), RunRegistry()),
        _Gate(),
        MemoryApplyStore(),
        clock=lambda: NOW,
    )
    plan = PlanRecord(
        request_id="req-route",
        state_key="state-a",
        plan_digest=DIGEST,
        source_sha=SHA,
        backend="backend-benign",
        summary=PlanSummary(create=1, change=0, replace=0, destroy=0),
        requested_by="requester-1",
        created_at=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(hours=1),
    )
    service.register_plan(plan)
    op = service.submit(
        project_slug=project,
        plan=plan,
        binding=binding,
        expectation=expected,
        correlation_id="c" * 32,
        secret_reference=REFERENCE,
    )
    return service, op.operation_id


def test_route_answers_404_while_the_flag_is_off() -> None:
    service, op_id = _service_with_operation("project-a")
    client = TestClient(_app(flag_on=False, service=service))
    response = client.get(f"/api/v1/projects/project-a/runs/{op_id}/timeline")
    assert response.status_code == 404


def test_route_answers_404_without_a_service() -> None:
    client = TestClient(_app(flag_on=True, service=None))
    response = client.get(f"/api/v1/projects/project-a/runs/{UNKNOWN_OPERATION}/timeline")
    assert response.status_code == 404


def test_route_returns_the_sanitized_timeline_for_its_own_project() -> None:
    service, op_id = _service_with_operation("project-a")
    client = TestClient(_app(flag_on=True, service=service))
    response = client.get(f"/api/v1/projects/project-a/runs/{op_id}/timeline")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "dispatched"
    assert body["simulated"] is True
    assert [event["event"] for event in body["events"]] == ["submitted", "dispatched"]
    text = response.text
    assert DIGEST not in text
    assert REFERENCE not in text


def test_route_refuses_an_operation_of_another_project() -> None:
    service, op_id = _service_with_operation("project-a")
    client = TestClient(_app(flag_on=True, service=service))
    response = client.get(f"/api/v1/projects/project-b/runs/{op_id}/timeline")
    assert response.status_code == 404


def test_route_rejects_a_malformed_operation_id() -> None:
    service, _ = _service_with_operation("project-a")
    client = TestClient(_app(flag_on=True, service=service))
    response = client.get("/api/v1/projects/project-a/runs/not-an-id/timeline")
    assert response.status_code == 422
