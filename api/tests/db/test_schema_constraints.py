"""T-B1-01, T-B1-02, T-B1-03, T-B1-04, T-B1-06 and the partial unique indexes: schema constraints on real
PostgreSQL 16. Each violating write runs in a savepoint, so the setup data stays for the other tests.

Run: `docker compose --profile test run --rm tests`.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, insert, text
from sqlalchemy.exc import DBAPIError

from app.db.schema import audit_events, job_attempts, leases, platform_events, request_events
from tests.db.helpers import (
    count,
    new_agent,
    new_job,
    new_project,
    new_request,
    new_session,
    new_target,
    new_user,
    sqlstate,
)

UNIQUE = "23505"
FOREIGN_KEY = "23503"
CHECK = "23514"
PRIVILEGE = "42501"
RAISED = "P0001"  # RAISE EXCEPTION in the append-only trigger


def digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def expect_sqlstate(engine: Engine, codes: set[str], action: Callable[[Connection], Any]) -> None:
    """Run one write that must fail with one of `codes`. The failure is rolled back to a savepoint."""
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            with pytest.raises(DBAPIError) as info:
                with conn.begin_nested():
                    action(conn)
            assert sqlstate(info.value) in codes, f"expected {codes}, got {sqlstate(info.value)}: {info.value}"
        finally:
            outer.rollback()


def _lease_chain(conn: Connection, project: uuid.UUID, target: uuid.UUID, user: uuid.UUID) -> dict[str, uuid.UUID]:
    """A request with one queued job, one claimed attempt and one agent session (no lease yet)."""
    request = new_request(conn, project, target, user_id=user)
    agent = new_agent(conn, project)
    session = new_session(conn, project, agent)
    job = new_job(conn, project, request)
    attempt = conn.execute(
        insert(job_attempts)
        .values(
            project_id=project,
            job_id=job,
            request_id=request,
            attempt_no=1,
            agent_session_id=session,
            lease_epoch=1,
            status="claimed",
        )
        .returning(job_attempts.c.id)
    ).scalar_one()
    return {"project": project, "request": request, "job": job, "attempt": attempt, "session": session}


def _lease_values(chain: dict[str, uuid.UUID], *, epoch: int, token_digest: str) -> dict[str, Any]:
    return {
        "project_id": chain["project"],
        "job_attempt_id": chain["attempt"],
        "request_id": chain["request"],
        "agent_session_id": chain["session"],
        "fencing_epoch": epoch,
        "token_digest": token_digest,
        "expires_at": datetime.now(UTC) + timedelta(minutes=15),
    }


# --- T-B1-01: composite foreign keys keep every row inside one project ----------------------------


def test_t_b1_01_cross_project_references_are_rejected(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        project_a = new_project(conn)
        project_b = new_project(conn)
        user_a = new_user(conn)
        target_b = new_target(conn, project_b)
        request_b = new_request(conn, project_b, target_b, user_id=new_user(conn))

    # A request in project A cannot point at project B's target.
    expect_sqlstate(owner_engine, {FOREIGN_KEY}, lambda c: new_request(c, project_a, target_b, user_id=user_a))
    # A job in project A cannot point at project B's request.
    expect_sqlstate(owner_engine, {FOREIGN_KEY}, lambda c: new_job(c, project_a, request_b))


# --- T-B1-02: idempotency and open-input uniqueness ------------------------------------------------


def test_t_b1_02_idempotency_and_open_input_are_unique(owner_engine: Engine) -> None:
    shared_key = "key-shared-0001"
    open_hash = digest("open-input")
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        new_request(conn, project, target, user_id=user, idempotency_key=shared_key, input_hash=open_hash)

    # Same key in the same project is a duplicate, whatever the input.
    expect_sqlstate(
        owner_engine,
        {UNIQUE},
        lambda c: new_request(c, project, target, user_id=user, idempotency_key=shared_key, input_hash=digest("other")),
    )
    # Identical open input under a different key is a duplicate for the same target.
    expect_sqlstate(
        owner_engine,
        {UNIQUE},
        lambda c: new_request(c, project, target, user_id=user, input_hash=open_hash),
    )

    # Allowed: the same input once the earlier request is closed (Rejected is not an open state).
    with owner_engine.begin() as conn:
        new_request(conn, project, target, user_id=user, state="Rejected", input_hash=open_hash)
    # Allowed: the same input on another target of the same project.
    with owner_engine.begin() as conn:
        other_target = new_target(conn, project)
        new_request(conn, project, other_target, user_id=user, input_hash=open_hash)


# --- T-B1-03: append-only history --------------------------------------------------------------------


def test_t_b1_03_history_tables_are_append_only(owner_engine: Engine, app_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        request = new_request(conn, project, target, user_id=user)
        conn.execute(
            insert(request_events).values(
                project_id=project, request_id=request, to_state="Pending", actor_type="system", actor_id="test"
            )
        )
        conn.execute(
            insert(platform_events).values(
                project_id=project, event_type="request.created", actor_type="system", actor_id="test", payload={}
            )
        )
        conn.execute(
            insert(audit_events).values(
                project_id=project, actor_type="system", actor_id="test", action="test.seed", outcome="allowed"
            )
        )

    statements: list[tuple[str, dict[str, object]]] = [
        ("UPDATE request_events SET reason = 'x' WHERE request_id = :id", {"id": request}),
        ("DELETE FROM request_events WHERE request_id = :id", {"id": request}),
        ("UPDATE platform_events SET event_type = 'request.created' WHERE project_id = :id", {"id": project}),
        ("DELETE FROM audit_events WHERE project_id = :id", {"id": project}),
    ]
    truncates = ["TRUNCATE request_events", "TRUNCATE platform_events"]

    # The owner is stopped by the trigger (P0001), not by a privilege.
    for sql, params in statements:
        expect_sqlstate(owner_engine, {RAISED}, lambda c, s=sql, p=params: c.execute(text(s), p))
    for sql in truncates:
        expect_sqlstate(owner_engine, {RAISED}, lambda c, s=sql: c.execute(text(s)))

    # The runtime role has no UPDATE, DELETE or TRUNCATE on these tables at all.
    for sql, params in statements:
        expect_sqlstate(app_engine, {PRIVILEGE}, lambda c, s=sql, p=params: c.execute(text(s), p))
    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("TRUNCATE request_events")))

    with owner_engine.connect() as conn:
        assert count(conn, "SELECT count(*) FROM request_events WHERE request_id = :r", r=request) == 1


# --- T-B1-04: the runtime role cannot change the schema or delete business rows -------------------


def test_t_b1_04_runtime_role_has_no_ddl_or_delete(owner_engine: Engine, app_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        new_request(conn, project, target, user_id=user)

    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("CREATE TABLE sbe_app_probe (id int)")))
    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("DROP TABLE request_events")))
    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("DELETE FROM requests")))

    # Positive check: the runtime role can write the mutable tables and the append-only tables, including
    # the identity sequences those tables use.
    with app_engine.begin() as conn:
        app_project = new_project(conn)
        conn.execute(
            insert(platform_events).values(
                project_id=app_project, event_type="request.created", actor_type="system", actor_id="app", payload={}
            )
        )
        conn.execute(
            insert(audit_events).values(
                project_id=app_project, actor_type="system", actor_id="app", action="test.app", outcome="allowed"
            )
        )


# --- T-B1-06: CHECK constraints -------------------------------------------------------------------------


def test_t_b1_06_check_constraints_reject_invalid_values(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        chain = _lease_chain(conn, project, target, user)

    # Unknown request state.
    expect_sqlstate(owner_engine, {CHECK}, lambda c: new_request(c, project, target, user_id=user, state="Bogus"))
    # A dashboard request must have a user.
    expect_sqlstate(owner_engine, {CHECK}, lambda c: new_request(c, project, target, origin="dashboard", user_id=None))
    # Unknown event type.
    expect_sqlstate(
        owner_engine,
        {CHECK},
        lambda c: c.execute(
            insert(platform_events).values(
                project_id=project, event_type="request.unknown", actor_type="system", actor_id="t", payload={}
            )
        ),
    )
    # Event payload above 2048 bytes.
    expect_sqlstate(
        owner_engine,
        {CHECK},
        lambda c: c.execute(
            insert(platform_events).values(
                project_id=project,
                event_type="request.created",
                actor_type="system",
                actor_id="t",
                payload={"blob": "a" * 3000},
            )
        ),
    )
    # A succeeded job needs finished_at.
    expect_sqlstate(
        owner_engine,
        {CHECK},
        lambda c: c.execute(text("UPDATE jobs SET status = 'succeeded' WHERE id = :j"), {"j": chain["job"]}),
    )
    # An ended attempt needs ended_at.
    expect_sqlstate(
        owner_engine,
        {CHECK},
        lambda c: c.execute(
            text("UPDATE job_attempts SET status = 'succeeded' WHERE id = :a"), {"a": chain["attempt"]}
        ),
    )
    # Token digest must be a 64-character SHA-256 hex value.
    expect_sqlstate(
        owner_engine,
        {CHECK},
        lambda c: c.execute(insert(leases).values(**_lease_values(chain, epoch=1, token_digest=digest("short")[:10]))),
    )


# --- Partial unique indexes: one open job, one active attempt, one active lease, unique epoch ----------


def test_one_open_job_one_active_attempt_one_active_lease(owner_engine: Engine) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        chain = _lease_chain(conn, project, target, user)
        conn.execute(insert(leases).values(**_lease_values(chain, epoch=1, token_digest=digest("a"))))

    # A second open job for the same request.
    expect_sqlstate(owner_engine, {UNIQUE}, lambda c: new_job(c, project, chain["request"]))

    # A second active attempt for the same job (attempt_no 2, so only the partial index can trigger).
    expect_sqlstate(
        owner_engine,
        {UNIQUE},
        lambda c: c.execute(
            insert(job_attempts).values(
                project_id=project,
                job_id=chain["job"],
                request_id=chain["request"],
                attempt_no=2,
                agent_session_id=chain["session"],
                lease_epoch=2,
                status="claimed",
            )
        ),
    )

    # A second active lease on the same request while the first is not released.
    expect_sqlstate(
        owner_engine,
        {UNIQUE},
        lambda c: c.execute(insert(leases).values(**_lease_values(chain, epoch=2, token_digest=digest("b")))),
    )

    # Once the first lease is released, a new lease is allowed, but its epoch must still be unique per request.
    with owner_engine.begin() as conn:
        conn.execute(
            text("UPDATE leases SET released_at = now(), release_reason = 'released' WHERE request_id = :r"),
            {"r": chain["request"]},
        )
    expect_sqlstate(
        owner_engine,
        {UNIQUE},
        lambda c: c.execute(insert(leases).values(**_lease_values(chain, epoch=1, token_digest=digest("c")))),
    )
    with owner_engine.begin() as conn:
        conn.execute(insert(leases).values(**_lease_values(chain, epoch=2, token_digest=digest("d"))))


# --- T-B1-04 (B01 gap): the runtime role cannot TRUNCATE or ALTER TABLE -----------------------------------


def test_t_b1_04_runtime_role_cannot_truncate_history_or_ordinary_tables(
    owner_engine: Engine, app_engine: Engine
) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        user = new_user(conn)
        target = new_target(conn, project)
        new_request(conn, project, target, user_id=user)
        conn.execute(
            insert(audit_events).values(
                project_id=project, actor_type="system", actor_id="test", action="test.b01", outcome="allowed"
            )
        )

    # TRUNCATE is a blanket delete. The runtime role gets insufficient_privilege (42501) on an append-only
    # history table and on an ordinary table, and the rows stay.
    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("TRUNCATE audit_events")))
    expect_sqlstate(app_engine, {PRIVILEGE}, lambda c: c.execute(text("TRUNCATE requests")))

    with owner_engine.connect() as conn:
        assert count(conn, "SELECT count(*) FROM audit_events WHERE project_id = :p", p=project) == 1
        assert count(conn, "SELECT count(*) FROM requests WHERE project_id = :p", p=project) == 1


def test_t_b1_04_runtime_role_cannot_alter_table(owner_engine: Engine, app_engine: Engine) -> None:
    probe_column = "b01_alter_probe"

    # ADD COLUMN succeeds only if the runtime role holds ALTER on requests. It must be refused with 42501. If the
    # statement ever succeeded, expect_sqlstate would fail with "DID NOT RAISE" and roll the transaction back.
    expect_sqlstate(
        app_engine,
        {PRIVILEGE},
        lambda c: c.execute(text(f"ALTER TABLE requests ADD COLUMN {probe_column} int")),
    )

    # The refused probe left no change behind: the column is still absent on the owner connection.
    with owner_engine.connect() as conn:
        assert (
            count(
                conn,
                "SELECT count(*) FROM information_schema.columns WHERE table_name = 'requests' AND column_name = :c",
                c=probe_column,
            )
            == 0
        )
