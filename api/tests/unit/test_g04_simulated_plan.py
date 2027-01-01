"""G04 simulated saved plan: the pure rules, the executor boundary, and the route gates. Host tests, no database.

Every plan here is SIMULATED: no Terraform runs, no state is read, and no cloud is reached. The test identities and
values are placeholders.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.services.simulated_plan as simulated_plan
from app.auth.identity import Identity, current_identity
from app.config import AppSettings
from app.feature_flags import FEATURES
from app.main import create_app
from app.services.plan_execution import (
    ProtectedAutomationPlanExecutor,
    SimulatedPlanExecutor,
    select_executor,
)
from app.services.simulated_plan import (
    PLAN_POLICY_VERSION,
    STALE_REASONS,
    PlanBinding,
    PlanRunFailed,
    PlanSource,
    build_simulated_plan,
    counts_for,
    dispatch_key,
    inputs_digest,
    is_expired,
    stale_reason,
)
from app.store.requests import InMemoryRequestStore

COMMIT = "a" * 40
OTHER_COMMIT = "b" * 40
BASE = "c" * 40
STATE = "test-state-ref-1"
OTHER_STATE = "test-state-ref-2"
TARGET = str(uuid.UUID(int=10))
OTHER_TARGET = str(uuid.UUID(int=11))
CONFIG = {"instance_name": "placeholder-app", "subnet_cidr": "10.0.3.0/24"}


def _source(**changes: object) -> PlanSource:
    base = {
        "request_code": "req-test-1",
        "operation": "create",
        "resource_type": "aws_subnet",
        "configuration": dict(CONFIG),
        "target_id": TARGET,
        "state_key_ref": STATE,
        "local_commit_id": str(uuid.UUID(int=20)),
        "commit_sha": COMMIT,
        "base_sha": BASE,
    }
    base.update(changes)
    return PlanSource(**base)  # type: ignore[arg-type]


def test_counts_follow_the_operation_and_nothing_is_replaced_or_destroyed() -> None:
    assert counts_for("create") == {"create": 1, "change": 0, "replace": 0, "destroy": 0}
    assert counts_for("modify") == {"create": 0, "change": 1, "replace": 0, "destroy": 0}
    with pytest.raises(PlanRunFailed) as refused:
        counts_for("destroy")
    assert refused.value.reason == "unsupported_operation"


def test_every_bound_input_changes_the_plan_digest() -> None:
    base = build_simulated_plan(_source()).plan_digest
    changed = [
        _source(commit_sha=OTHER_COMMIT),
        _source(base_sha="d" * 40),
        _source(target_id=OTHER_TARGET),
        _source(state_key_ref=OTHER_STATE),
        _source(configuration={**CONFIG, "subnet_cidr": "10.0.4.0/24"}),
        _source(operation="modify"),
    ]
    for source in changed:
        assert build_simulated_plan(source).plan_digest != base


def test_the_plan_is_deterministic_for_the_same_source() -> None:
    first = build_simulated_plan(_source())
    second = build_simulated_plan(_source())
    assert first.plan_digest == second.plan_digest
    assert first.inputs_digest == inputs_digest("create", "aws_subnet", CONFIG)


def test_the_sanitized_summary_carries_no_commit_state_target_or_configuration_value() -> None:
    plan = build_simulated_plan(_source())
    assert set(plan.summary) == {
        "create",
        "change",
        "replace",
        "destroy",
        "resource_kinds",
        "inputs_digest",
        "policy_version",
        "simulated",
    }
    assert plan.summary["simulated"] is True
    assert plan.artifact["simulated"] is True
    rendered = str(plan.summary)
    for hidden in (COMMIT, BASE, STATE, TARGET, "placeholder-app", "10.0.3.0/24"):
        assert hidden not in rendered
    # The raw artifact is never part of the plan's text representation.
    assert COMMIT not in repr(plan)
    assert STATE not in repr(plan)


def test_stale_reasons_follow_the_bound_inputs_in_order() -> None:
    stored = PlanBinding(COMMIT, TARGET, STATE, "i" * 64)
    assert stale_reason(stored, stored, is_latest=True) is None
    assert stale_reason(stored, PlanBinding(OTHER_COMMIT, TARGET, STATE, "i" * 64), is_latest=True) == "source_changed"
    assert stale_reason(stored, PlanBinding(COMMIT, OTHER_TARGET, STATE, "i" * 64), is_latest=True) == "target_changed"
    assert stale_reason(stored, PlanBinding(COMMIT, TARGET, OTHER_STATE, "i" * 64), is_latest=True) == "state_changed"
    assert stale_reason(stored, PlanBinding(COMMIT, TARGET, STATE, "j" * 64), is_latest=True) == "inputs_changed"
    assert stale_reason(stored, None, is_latest=True) == "source_changed"
    # A newer plan supersedes first, whatever else changed.
    assert stale_reason(stored, PlanBinding(OTHER_COMMIT, TARGET, STATE, "j" * 64), is_latest=False) == "superseded"


def test_expiry_is_a_separate_check() -> None:
    now = datetime(2030, 1, 1, tzinfo=UTC)
    assert is_expired(now, now)
    assert not is_expired(now + timedelta(seconds=1), now)


def test_a_dispatch_key_is_unique_per_commit_inputs_and_attempt() -> None:
    assert dispatch_key("x", "y", 1) != dispatch_key("x", "y", 2)
    assert dispatch_key("x", "y", 1) != dispatch_key("x", "z", 1)
    assert dispatch_key("x", "y", 1) == dispatch_key("x", "y", 1)


def test_the_simulated_executor_is_the_default_and_the_protected_one_is_not_connected() -> None:
    assert select_executor(False).mode == "simulated"
    assert isinstance(select_executor(False), SimulatedPlanExecutor)
    protected = select_executor(True)
    assert protected.mode == "protected_automation"
    assert isinstance(protected, ProtectedAutomationPlanExecutor)
    with pytest.raises(PlanRunFailed) as failed:
        protected.plan(_source())
    assert failed.value.reason == "protected_automation_not_connected"


def test_the_real_planning_flag_exists_and_stays_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "real_terraform_plan" in FEATURES
    monkeypatch.delenv("SBE_FEATURE_FLAGS", raising=False)
    assert "real_terraform_plan" not in AppSettings.from_env().features


def _client(*enabled: str) -> TestClient:
    settings = replace(AppSettings.from_env(), features=frozenset(enabled))
    app = create_app(store=InMemoryRequestStore(), app_settings=settings)
    app.dependency_overrides[current_identity] = lambda: Identity(uuid.UUID(int=1), "test-member", False)
    return TestClient(app)


PLAN_PATH = "/api/v1/projects/proj-test/requests/req-test-1/plan"
SIMULATE_PATH = "/api/v1/projects/proj-test/requests/req-test-1/plan/simulate"


def test_the_plan_routes_are_registered_with_the_web_contract() -> None:
    settings = replace(AppSettings.from_env(), features=frozenset())
    app = create_app(store=InMemoryRequestStore(), app_settings=settings)
    paths = {route.path for route in app.routes if hasattr(route, "path")}
    for suffix in ("plan", "plan/simulate", "plan/approve", "plan/reject"):
        assert f"/api/v1/projects/{{slug}}/requests/{{code}}/{suffix}" in paths


def test_every_plan_route_answers_404_with_plan_and_approval_off() -> None:
    client = _client()
    assert client.get(PLAN_PATH).status_code == 404
    assert client.post(SIMULATE_PATH).status_code == 404
    assert client.post(PLAN_PATH + "/approve", json={"plan_id": str(uuid.UUID(int=5))}).status_code == 404


def test_simulate_also_answers_404_when_simulated_apply_is_off() -> None:
    client = _client("plan_and_approval")
    assert client.post(SIMULATE_PATH).status_code == 404


class _Result:
    def __init__(self, value: object) -> None:
        self._value = value

    def scalar_one_or_none(self) -> object:
        return self._value

    def scalar_one(self) -> object:
        return self._value

    def first(self) -> object:
        return self._value

    def all(self) -> list[object]:
        return []


class _Conn:
    """Answers the membership lookups of require_project in order. Any other statement gets None."""

    def __init__(self, answers: list[object]) -> None:
        self._answers = list(answers)

    def execute(self, *_args: object, **_kwargs: object) -> _Result:
        return _Result(self._answers.pop(0) if self._answers else None)


class _Engine:
    def __init__(self, conn: _Conn) -> None:
        self._conn = conn

    def begin(self):  # noqa: ANN201 - a context manager, like SQLAlchemy's engine.begin()
        from contextlib import contextmanager

        @contextmanager
        def _ctx():  # type: ignore[no-untyped-def]
            yield self._conn

        return _ctx()

    def connect(self):  # noqa: ANN201
        return self.begin()


def test_a_read_only_member_gets_403_on_simulate_approve_and_reject(monkeypatch: pytest.MonkeyPatch) -> None:
    project_id = uuid.UUID(int=99)
    monkeypatch.setattr("app.auth.rbac.runtime_engine", lambda _request: _Engine(_Conn([project_id, "viewer"])))
    client = _client("plan_and_approval", "simulated_apply")
    plan = str(uuid.UUID(int=5))
    assert client.post(SIMULATE_PATH).status_code == 403
    assert client.post(PLAN_PATH + "/approve", json={"plan_id": plan}).status_code == 403
    assert client.post(PLAN_PATH + "/reject", json={"plan_id": plan, "reason": "not fit"}).status_code == 403


def test_the_write_routes_need_create_request_and_the_read_needs_read() -> None:
    from app.auth.rbac import PERMISSIONS

    assert "viewer" not in PERMISSIONS["create_request"]
    assert "requester" in PERMISSIONS["create_request"]
    assert "viewer" in PERMISSIONS["read"]


def test_a_change_of_the_plan_rules_makes_the_plan_stale() -> None:
    current = PlanBinding(COMMIT, TARGET, STATE, "i" * 64)
    assert "policy_changed" in STALE_REASONS
    older = PlanBinding(COMMIT, TARGET, STATE, "i" * 64, policy_version="simulated-plan-v0")
    assert stale_reason(older, current, is_latest=True) == "policy_changed"
    # The policy check comes after the source, target and state checks and before the inputs check.
    assert stale_reason(older, PlanBinding(OTHER_COMMIT, TARGET, STATE, "i" * 64), is_latest=True) == "source_changed"


def test_the_plan_digest_and_the_summary_carry_the_policy_version(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = build_simulated_plan(_source())
    assert plan.artifact["policy_version"] == PLAN_POLICY_VERSION
    assert plan.summary["policy_version"] == PLAN_POLICY_VERSION
    monkeypatch.setattr(simulated_plan, "PLAN_POLICY_VERSION", "simulated-plan-v2")
    assert build_simulated_plan(_source()).plan_digest != plan.plan_digest
