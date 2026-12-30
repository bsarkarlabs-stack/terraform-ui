"""0010-0011 on real PostgreSQL 16 as sbe_app (T-G02, T-G03, T-F05 groundwork): approval binding, one use, one active
run per state, append-only history, frozen request identity and session-bound approver. All identities, commits and
plans are test-only values."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, Table, insert, text, update
from sqlalchemy.exc import DBAPIError

from app.db.schema import (
    agent_enrollments,
    agent_sessions,
    agents,
    approvals,
    code_revisions,
    local_commits,
    plan_records,
    requests,
    simulated_runs,
    target_memberships,
    validation_results,
)
from tests.db.stage_b_support import make_project, make_target, make_user, uid

DIFF = "d" * 64
SHA = "a" * 40
DIGEST = "e" * 64


def _add(engine: Engine, table: Table, **values: Any) -> Any:
    with engine.begin() as conn:
        return conn.execute(insert(table).values(**values).returning(table.c.id)).scalar_one()


def _refused(sqlstate: str, action: Any) -> str:
    with pytest.raises(DBAPIError) as caught:
        action()
    assert getattr(caught.value.orig, "sqlstate", None) == sqlstate, str(caught.value.orig)
    return str(caught.value.orig)


def _later(minutes: int = 30) -> datetime:
    return datetime.now(UTC) + timedelta(minutes=minutes)


class Flow:
    """One request taken as far as a recorded plan."""

    def __init__(
        self, engine: Engine, owner: Engine, project: dict[str, Any] | None = None, **request_values: Any
    ) -> None:
        self.engine = engine
        self.project = project or make_project(engine)
        self.requester = make_user(owner, self.project, "requester")
        self.approver = make_user(owner, self.project, "approver")
        target = make_target(engine, self.project)
        self.target_id = target["id"]
        self.ids = {"project_id": self.project["id"]}
        values: dict[str, Any] = {"origin": "dashboard", "created_by_user_id": self.requester["id"]}
        values.update(request_values)
        self.request_values = dict(
            **self.ids,
            target_id=self.target_id,
            execution_mode="manual_ide",
            operation="create",
            resource_type="aws_subnet",
            summary="test",
            state="CodeReady",
            input_hash="1" * 64,
            **values,
        )
        self.request_id = _add(engine, requests, code=f"req-{uid()}", idempotency_key=uid() * 2, **self.request_values)
        self.ids["request_id"] = self.request_id
        self.revision = _add(engine, code_revisions, **self.ids, sequence=1, diff_path="test.diff", diff_sha256=DIFF)
        self.state_key = f"state-{uid()}"

    def validate(self, status: str) -> Any:
        return _add(
            self.engine,
            validation_results,
            **self.ids,
            code_revision_id=self.revision,
            diff_sha256=DIFF,
            base_sha=SHA,
            status=status,
            mode="simulated",
        )

    def commit(self, validation: Any) -> Any:
        self.commit_id = _add(
            self.engine,
            local_commits,
            **self.ids,
            code_revision_id=self.revision,
            validation_result_id=validation,
            diff_sha256=DIFF,
            branch="req/test",
            base_sha=SHA,
            commit_sha=SHA,
        )
        return self.commit_id

    def run(self, kind: str, **values: Any) -> Any:
        row: dict[str, Any] = dict(
            **self.ids, local_commit_id=self.commit_id, kind=kind, state_key_ref=self.state_key, dispatch_key=uid()
        )
        row.update(values)
        return _add(self.engine, simulated_runs, **row)

    def finish(self, run_id: Any, **values: Any) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(simulated_runs)
                .where(simulated_runs.c.id == run_id)
                .values(status="succeeded", finished_at=datetime.now(UTC), **values)
            )

    def plan(self, sequence: int = 1, expires_at: datetime | None = None) -> Any:
        run_id = self.run("plan", status="running")
        plan_id = _add(
            self.engine,
            plan_records,
            **self.ids,
            sequence=sequence,
            run_id=run_id,
            local_commit_id=self.commit_id,
            commit_sha=SHA,
            plan_digest=DIGEST,
            target_id=self.target_id,
            state_key_ref=self.state_key,
            expires_at=expires_at or _later(),
        )
        self.finish(run_id)
        return plan_id

    def decide(self, plan_id: Any, **values: Any) -> Any:
        row: dict[str, Any] = dict(
            **self.ids,
            plan_record_id=plan_id,
            plan_digest=DIGEST,
            commit_sha=SHA,
            approver_user_id=self.approver["id"],
            decision="approved",
            expires_at=_later(10),
        )
        row.update(values)
        with self.engine.begin() as conn:
            conn.execute(text("SELECT set_config('sbe.user_id', :u, true)"), {"u": str(row["approver_user_id"])})
            return conn.execute(insert(approvals).values(**row).returning(approvals.c.id)).scalar_one()


@pytest.fixture
def flow(app_engine: Engine, owner_engine: Engine) -> Flow:
    made = Flow(app_engine, owner_engine)
    made.commit(made.validate("passed"))
    return made


@pytest.mark.parametrize("status", ["failed", "unavailable"])
def test_only_a_passed_validation_is_committed(app_engine: Engine, owner_engine: Engine, status: str) -> None:
    made = Flow(app_engine, owner_engine)
    bad = made.validate(status)
    assert "passed validation" in _refused("23514", lambda: made.commit(bad))


def test_one_commit_per_revision(flow: Flow) -> None:
    _refused("23505", lambda: flow.commit(flow.validate("passed")))


def test_approved_plan_applies_once(flow: Flow) -> None:
    approval = flow.decide(flow.plan())
    flow.finish(flow.run("apply", approval_id=approval))
    _refused("23505", lambda: flow.run("apply", approval_id=approval))


def test_requester_cannot_approve(flow: Flow) -> None:
    plan_id = flow.plan()
    message = _refused("23514", lambda: flow.decide(plan_id, approver_user_id=flow.requester["id"]))
    assert "self-approval" in message


def test_enroller_of_the_requesting_agent_cannot_approve(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(app_engine)
    human = make_user(owner_engine, project, "admin")
    ids = {"project_id": project["id"]}
    agent = _add(app_engine, agents, **ids, name=f"agent-{uid()}", principal_ref="mcp-enrolled")
    session = _add(app_engine, agent_sessions, **ids, agent_id=agent, execution_mode="manual_ide")
    _add(
        app_engine,
        agent_enrollments,
        **ids,
        code_digest=(uid() * 16)[:64].ljust(64, "0"),
        created_by_user_id=human["id"],
        expires_at=_later(),
        used_at=datetime.now(UTC),
        used_by_agent_session_id=session,
    )
    made = Flow(app_engine, owner_engine, project, origin="cursor", created_by_user_id=None, created_by_agent_id=agent)
    made.commit(made.validate("passed"))
    plan_id = made.plan()
    assert "self-approval" in _refused("23514", lambda: made.decide(plan_id, approver_user_id=human["id"]))


def test_stale_replaced_and_expired_plans_are_refused(flow: Flow) -> None:
    old_approval = flow.decide(flow.plan())
    new = flow.plan(sequence=2)
    assert "latest plan" in _refused("23514", lambda: flow.run("apply", approval_id=old_approval))
    _refused("23503", lambda: flow.decide(new, plan_digest="0" * 64))
    _refused("23503", lambda: flow.decide(new, commit_sha="b" * 40))
    assert "outlives" in _refused("23514", lambda: flow.decide(new, expires_at=_later(60)))
    brief = flow.plan(sequence=3, expires_at=datetime.now(UTC) + timedelta(seconds=1))
    assert "stale" in _refused("23514", lambda: flow.decide(new))
    with flow.engine.connect() as conn:
        conn.execute(text("SELECT pg_sleep(1.2)"))
    assert "expired" in _refused("23514", lambda: flow.decide(brief, expires_at=_later(1)))


def test_rejection_is_final_and_cannot_apply(flow: Flow) -> None:
    plan_id = flow.plan()
    rejected = flow.decide(plan_id, decision="rejected")
    _refused("23505", lambda: flow.decide(plan_id))
    _refused("23514", lambda: flow.run("apply", approval_id=rejected))
    _refused("23514", lambda: flow.run("apply"))


def test_one_active_run_per_state_and_one_callback(flow: Flow) -> None:
    first = flow.run("plan")
    _refused("23505", lambda: flow.run("plan"))
    callback = uid()
    flow.finish(first, callback_id=callback)
    second = flow.run("plan")
    _refused("23505", lambda: flow.finish(second, callback_id=callback))
    assert "finished run" in _refused("23514", lambda: flow.finish(first))


def test_runtime_grants_are_minimal(flow: Flow, owner_engine: Engine) -> None:
    flow.decide(flow.plan())
    for table in ("validation_results", "local_commits", "plan_records", "approvals"):
        writes = ("UPDATE {t} SET project_id = project_id", "DELETE FROM {t}", "TRUNCATE {t}")
        for sql in (w.format(t=table) for w in writes):
            _refused("42501", lambda sql=sql: _exec(flow.engine, sql))
        # The owner role is stopped by the trigger.
        _refused("P0001", lambda table=table: _exec(owner_engine, f"UPDATE {table} SET project_id = project_id"))  # noqa: S608
    _refused("42501", lambda: _exec(flow.engine, "UPDATE code_revisions SET diff_sha256 = diff_sha256"))
    for sql in ("DELETE FROM simulated_runs", "UPDATE simulated_runs SET state_key_ref = 'x'"):
        _refused("42501", lambda sql=sql: _exec(flow.engine, sql))


def test_a_request_in_flight_still_blocks_an_identical_one(flow: Flow) -> None:
    with flow.engine.begin() as conn:
        conn.execute(update(requests).where(requests.c.id == flow.request_id).values(state="AwaitingApproval"))
    _refused(
        "23505",
        lambda: _add(flow.engine, requests, code=f"req-{uid()}", idempotency_key=uid() * 2, **flow.request_values),
    )


class _Shadowed:
    """An engine whose transactions first create a temp table with the name of a real one (search path attack)."""

    def __init__(self, engine: Engine, table: str, keep: Any = None) -> None:
        self.engine, self.table, self.keep = engine, table, keep

    @contextmanager
    def begin(self) -> Iterator[Any]:
        with self.engine.begin() as conn:
            conn.execute(text(f"CREATE TEMP TABLE {self.table} (LIKE public.{self.table}) ON COMMIT DROP"))
            if self.keep is not None:
                copy = f"INSERT INTO pg_temp.{self.table} SELECT * FROM public.{self.table} WHERE id = :i"  # noqa: S608
                conn.execute(text(copy), {"i": self.keep})
            yield conn


def test_runtime_role_cannot_create_temp_tables(flow: Flow) -> None:
    for table in ("requests", "plan_records"):
        _refused("42501", lambda table=table: _exec(flow.engine, f"CREATE TEMP TABLE {table} (LIKE public.{table})"))


# The owner keeps TEMP, so these two prove the triggers themselves ignore a shadowing temp table.
def test_temp_requests_table_does_not_allow_self_approval(flow: Flow, owner_engine: Engine) -> None:
    plan_id = flow.plan()
    flow.engine = _Shadowed(owner_engine, "requests")  # type: ignore[assignment]
    assert "self-approval" in _refused("23514", lambda: flow.decide(plan_id, approver_user_id=flow.requester["id"]))


def test_temp_plan_table_does_not_allow_a_stale_approval(flow: Flow, owner_engine: Engine) -> None:
    old = flow.plan()
    flow.plan(sequence=2)
    flow.engine = _Shadowed(owner_engine, "plan_records", keep=old)  # type: ignore[assignment]
    assert "stale" in _refused("23514", lambda: flow.decide(old))


def test_every_trigger_function_that_reads_tables_pins_its_search_path(owner_engine: Engine) -> None:
    with owner_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT proname, proconfig FROM pg_proc WHERE proname LIKE 'sbe!_check!_%' ESCAPE '!'")
        ).all()
    assert len(rows) == 4
    for name, config in rows:
        assert config == ["search_path=pg_catalog, public, pg_temp"], name


def test_runtime_cannot_record_an_approval_without_the_session_user(flow: Flow) -> None:
    plan_id = flow.plan()
    message = _refused(
        "23514",
        lambda: _add(
            flow.engine,
            approvals,
            **flow.ids,
            plan_record_id=plan_id,
            plan_digest=DIGEST,
            commit_sha=SHA,
            approver_user_id=flow.approver["id"],
            decision="approved",
            expires_at=_later(10),
        ),
    )
    assert "authenticated session" in message


def test_runtime_cannot_name_a_different_session_user_as_approver(flow: Flow) -> None:
    plan_id = flow.plan()

    def mismatched() -> None:
        with flow.engine.begin() as conn:
            conn.execute(text("SELECT set_config('sbe.user_id', :u, true)"), {"u": str(flow.requester["id"])})
            conn.execute(
                insert(approvals).values(
                    **flow.ids,
                    plan_record_id=plan_id,
                    plan_digest=DIGEST,
                    commit_sha=SHA,
                    approver_user_id=flow.approver["id"],
                    decision="approved",
                    expires_at=_later(10),
                )
            )

    assert "authenticated session" in _refused("23514", mismatched)


def test_runtime_cannot_name_a_viewer_or_an_outsider_as_approver(flow: Flow, owner_engine: Engine) -> None:
    viewer = make_user(owner_engine, flow.project, "viewer")
    outsider = make_user(owner_engine)
    plan_id = flow.plan()
    assert "not authorized" in _refused("23514", lambda: flow.decide(plan_id, approver_user_id=viewer["id"]))
    other_plan = flow.plan(sequence=2)
    assert "not authorized" in _refused("23514", lambda: flow.decide(other_plan, approver_user_id=outsider["id"]))


def test_restricted_target_refuses_a_project_approver_without_a_target_grant(flow: Flow) -> None:
    with flow.engine.begin() as conn:
        conn.execute(
            insert(target_memberships).values(
                project_id=flow.project["id"],
                target_id=flow.target_id,
                user_id=flow.requester["id"],
                role="requester",
            )
        )
    plan_id = flow.plan()
    assert "not authorized" in _refused("23514", lambda: flow.decide(plan_id))


def test_who_asked_cannot_be_rewritten(flow: Flow, owner_engine: Engine) -> None:
    other = flow.approver["id"]
    agent = _add(flow.engine, agents, project_id=flow.project["id"], name=f"agent-{uid()}", principal_ref="test")
    session = _add(
        flow.engine, agent_sessions, project_id=flow.project["id"], agent_id=agent, execution_mode="manual_ide"
    )
    second = _add(flow.engine, agents, project_id=flow.project["id"], name=f"agent-{uid()}", principal_ref="test")
    enrollment = _add(
        flow.engine,
        agent_enrollments,
        project_id=flow.project["id"],
        code_digest=(uid() * 16)[:64].ljust(64, "0"),
        created_by_user_id=flow.requester["id"],
        expires_at=_later(),
    )
    other_session = _add(
        flow.engine, agent_sessions, project_id=flow.project["id"], agent_id=second, execution_mode="manual_ide"
    )
    changes: list[tuple[Table, Any, dict[str, Any]]] = [
        (requests, flow.request_id, {"created_by_user_id": other}),
        (requests, flow.request_id, {"created_by_agent_id": agent}),
        (requests, flow.request_id, {"origin": "cursor", "created_by_agent_id": agent}),
        (agent_sessions, session, {"agent_id": second}),
        (agent_enrollments, enrollment, {"created_by_user_id": other}),
        (agent_enrollments, enrollment, {"used_by_agent_session_id": other_session}),
        (agent_enrollments, enrollment, {"used_at": None, "used_by_agent_session_id": None}),
    ]
    # The first use of a code still works for the runtime role.
    _run(
        flow.engine,
        update(agent_enrollments)
        .where(agent_enrollments.c.id == enrollment)
        .values(used_at=datetime.now(UTC), used_by_agent_session_id=session),
    )
    for engine in (flow.engine, owner_engine):
        for table, row_id, values in changes:
            statement = update(table).where(table.c.id == row_id).values(**values)
            assert "identity columns" in _refused("23514", lambda s=statement, e=engine: _run(e, s))


def _run(engine: Engine, statement: Any) -> None:
    with engine.begin() as conn:
        conn.execute(statement)


def _exec(engine: Engine, sql: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(sql))
