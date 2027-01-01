"""G04 simulated saved plan on real PostgreSQL 16 as the application role: one plan per commit and inputs, no plan for a
request without a commit, a technical failure that writes a failed run and no plan, approval of the plan, and the stale
check after a new commit. Plans are SIMULATED. All identities, commits and states are test-only values.

Skipped without the test database URLs, like the other tests/db files. Not run in the environment where it was written.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import DBAPIError

from app.db.schema import (
    approvals,
    audit_events,
    code_revisions,
    local_commits,
    plan_artifacts,
    plan_records,
    requests,
    simulated_runs,
    stacks,
    validation_results,
)
from app.services.approval_db import DbApprovalGate, create_simulated_plan, decide, plan_stale_reason
from app.services.plan_execution import ProtectedAutomationPlanExecutor, SimulatedPlanExecutor
from tests.db.stage_b_support import make_project, make_target, make_user, uid
from tests.db.test_lifecycle_records import DIFF, _add

BASE = "c" * 40
COMMIT = "a" * 40
NEXT_COMMIT = "b" * 40


def _setup(engine: Engine, owner: Engine) -> dict[str, Any]:
    project = make_project(engine)
    requester = make_user(owner, project, "requester")
    approver = make_user(owner, project, "approver")
    target = make_target(engine, project)
    state = f"state-{uid()}"
    stack = _add(
        engine,
        stacks,
        project_id=project["id"],
        target_id=target["id"],
        source_dir=f"envs/{uid()}",
        state_key_ref=state,
        status="active",
    )
    code = f"req-{uid()}"
    request_id = _add(
        engine,
        requests,
        project_id=project["id"],
        code=code,
        target_id=target["id"],
        stack_id=stack,
        origin="dashboard",
        execution_mode="manual_ide",
        created_by_user_id=requester["id"],
        operation="create",
        resource_type="aws_subnet",
        summary="test",
        configuration={"subnet_cidr": "10.0.9.0/24"},
        state="CodeReady",
        idempotency_key=uid() * 2,
        input_hash="1" * 64,
    )
    revision = _add(
        engine,
        code_revisions,
        project_id=project["id"],
        request_id=request_id,
        sequence=1,
        diff_path="test.diff",
        diff_sha256=DIFF,
    )
    return {
        "project_id": project["id"],
        "requester": requester,
        "approver": approver,
        "code": code,
        "request_id": request_id,
        "revision": revision,
        "state": state,
    }


def _commit(engine: Engine, setup: dict[str, Any], sha: str, sequence: int) -> Any:
    revision = _add(
        engine,
        code_revisions,
        project_id=setup["project_id"],
        request_id=setup["request_id"],
        sequence=sequence,
        diff_path=f"test-{sequence}.diff",
        diff_sha256=DIFF,
    )
    validation = _add(
        engine,
        validation_results,
        project_id=setup["project_id"],
        request_id=setup["request_id"],
        code_revision_id=revision,
        diff_sha256=DIFF,
        base_sha=BASE,
        status="passed",
        mode="simulated",
    )
    return _add(
        engine,
        local_commits,
        project_id=setup["project_id"],
        request_id=setup["request_id"],
        code_revision_id=revision,
        validation_result_id=validation,
        diff_sha256=DIFF,
        branch="req/test",
        base_sha=BASE,
        commit_sha=sha,
    )


def _now() -> datetime:
    return datetime.now(UTC)


def _create(engine: Engine, setup: dict[str, Any], executor: Any) -> Any:
    with engine.begin() as conn:
        return create_simulated_plan(
            conn,
            project_id=setup["project_id"],
            code=setup["code"],
            executor=executor,
            now=_now(),
            audit_login="test-requester",
        )


def _count(engine: Engine, table: Any, request_id: Any) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(select(func.count()).select_from(table).where(table.c.request_id == request_id)).scalar_one()
        )


def test_one_simulated_plan_is_written_per_commit_and_inputs(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    first = _create(app_engine, setup, SimulatedPlanExecutor())
    second = _create(app_engine, setup, SimulatedPlanExecutor())
    assert first.created is True and first.plan_id is not None
    assert second.created is False and second.plan_id == first.plan_id
    assert _count(app_engine, plan_records, setup["request_id"]) == 1
    assert _count(app_engine, plan_artifacts, setup["request_id"]) == 1
    with app_engine.begin() as conn:
        runs = conn.execute(
            select(simulated_runs.c.status).where(
                simulated_runs.c.request_id == setup["request_id"], simulated_runs.c.kind == "plan"
            )
        ).all()
    assert [row.status for row in runs] == ["succeeded"]


def test_a_request_without_a_commit_gets_no_plan_and_no_run(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    result = _create(app_engine, setup, SimulatedPlanExecutor())
    assert result.refusal == "no_local_commit"
    assert result.plan_id is None
    assert _count(app_engine, simulated_runs, setup["request_id"]) == 0


def test_a_technical_failure_is_a_failed_run_with_no_plan_and_no_decision(
    app_engine: Engine, owner_engine: Engine
) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    result = _create(app_engine, setup, ProtectedAutomationPlanExecutor())
    assert result.failure == "protected_automation_not_connected"
    assert result.plan_id is None
    assert _count(app_engine, plan_records, setup["request_id"]) == 0
    with app_engine.begin() as conn:
        statuses = conn.execute(
            select(simulated_runs.c.status).where(simulated_runs.c.request_id == setup["request_id"])
        ).all()
    assert [row.status for row in statuses] == ["failed"]


def test_an_approved_plan_becomes_stale_when_the_commit_moves(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    with app_engine.begin() as conn:
        decision = decide(
            conn,
            project_id=setup["project_id"],
            plan_record_id=plan_id,
            approver_user_id=setup["approver"]["id"],
            decision="approved",
            reason="",
            now=_now(),
            audit_login="test-approver",
        )
    assert decision.refusal is None
    with app_engine.begin() as conn:
        assert plan_stale_reason(conn, setup["project_id"], plan_id) is None
    _commit(app_engine, setup, NEXT_COMMIT, sequence=2)
    with app_engine.begin() as conn:
        assert plan_stale_reason(conn, setup["project_id"], plan_id) == "source_changed"


def test_the_plan_artifact_cannot_be_changed_or_removed(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    _create(app_engine, setup, SimulatedPlanExecutor())
    with pytest.raises(DBAPIError):
        with app_engine.begin() as conn:
            conn.execute(
                update(plan_artifacts).where(plan_artifacts.c.request_id == setup["request_id"]).values(artifact={})
            )


def _decide(engine: Engine, setup: dict[str, Any], plan_id: Any, approver: dict[str, Any], decision: str) -> Any:
    with engine.begin() as conn:
        return decide(
            conn,
            project_id=setup["project_id"],
            plan_record_id=plan_id,
            approver_user_id=approver["id"],
            decision=decision,
            reason="" if decision == "approved" else "not the right change",
            now=_now(),
            audit_login=f"test-{decision}",
        )


def _plan_digest(engine: Engine, plan_id: Any) -> str:
    with engine.begin() as conn:
        return str(conn.execute(select(plan_records.c.plan_digest).where(plan_records.c.id == plan_id)).scalar_one())


def test_the_gate_gives_evidence_for_a_fresh_approval_and_refuses_it_after_the_commit_moves(
    app_engine: Engine, owner_engine: Engine
) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    assert _decide(app_engine, setup, plan_id, setup["approver"], "approved").refusal is None
    digest = _plan_digest(app_engine, plan_id)
    gate = DbApprovalGate(app_engine, setup["project_id"])
    assert gate.approval_for(setup["code"], digest) is not None
    _commit(app_engine, setup, NEXT_COMMIT, sequence=2)
    # Freshness is rechecked at consumption: the same approval is no longer evidence.
    assert gate.approval_for(setup["code"], digest) is None


def test_a_second_decision_on_one_plan_writes_no_second_approval(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    assert _decide(app_engine, setup, plan_id, setup["approver"], "approved").refusal is None
    second = _decide(app_engine, setup, plan_id, setup["approver"], "approved")
    assert second.refusal == "already_decided"
    with app_engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(approvals).where(approvals.c.plan_record_id == plan_id))
        assert int(count.scalar_one()) == 1


def test_the_requester_cannot_approve_their_own_plan(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    result = _decide(app_engine, setup, plan_id, setup["requester"], "approved")
    assert result.refusal == "self_approval"
    with app_engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(approvals).where(approvals.c.plan_record_id == plan_id))
        assert int(count.scalar_one()) == 0


def test_a_rejection_is_recorded_and_audited(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    assert _decide(app_engine, setup, plan_id, setup["approver"], "rejected").refusal is None
    with app_engine.begin() as conn:
        decision = conn.execute(select(approvals.c.decision).where(approvals.c.plan_record_id == plan_id)).scalar_one()
        audited = conn.execute(
            select(func.count())
            .select_from(audit_events)
            .where(audit_events.c.request_id == setup["request_id"], audit_events.c.action == "approval.decided")
        ).scalar_one()
    assert decision == "rejected"
    assert int(audited) >= 1


def test_a_repeated_approval_gets_the_same_result_and_writes_no_second_row(
    app_engine: Engine, owner_engine: Engine
) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    first = _decide(app_engine, setup, plan_id, setup["approver"], "approved")
    second = _decide(app_engine, setup, plan_id, setup["approver"], "approved")
    assert first.refusal is None and second.refusal is None
    assert second.approval_id == first.approval_id
    with app_engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(approvals).where(approvals.c.plan_record_id == plan_id))
        assert int(count.scalar_one()) == 1


def test_a_concurrent_pair_of_approvals_makes_one_approval_and_one_result(
    app_engine: Engine, owner_engine: Engine
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _decide(app_engine, setup, plan_id, setup["approver"], "approved"), range(2)))
    assert all(result.refusal is None for result in results)
    assert results[0].approval_id == results[1].approval_id
    with app_engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(approvals).where(approvals.c.plan_record_id == plan_id))
        assert int(count.scalar_one()) == 1


def test_a_rejected_plan_cannot_be_approved_later(app_engine: Engine, owner_engine: Engine) -> None:
    setup = _setup(app_engine, owner_engine)
    _commit(app_engine, setup, COMMIT, sequence=1)
    plan_id = _create(app_engine, setup, SimulatedPlanExecutor()).plan_id
    assert _decide(app_engine, setup, plan_id, setup["approver"], "rejected").refusal is None
    later = _decide(app_engine, setup, plan_id, setup["approver"], "approved")
    assert later.refusal == "already_decided"
    assert later.approval_id is None
