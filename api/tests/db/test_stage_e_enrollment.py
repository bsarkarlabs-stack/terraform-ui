"""Stage E.12 on real PostgreSQL 16: enrollment codes, register_agent, session expiry and revocation.

T-E12-01 registration without an enrollment code is refused and audited.
T-E12-02 a code for project A used for project B is refused.
T-E12-03 a code used twice is refused.
T-E12-04 an expired session refuses its lease tools; an expired code is refused.
T-E12-05 a revoked session is refused on its lease tools and its lease is released by the sweep.
M1 (review must-fix): revoking an agent releases every open lease of all of its sessions in the same transaction;
a revoked agent cannot heartbeat or submit; a heartbeat on a closed session is refused, not revived.
Also: the code is stored only as a SHA-256 digest and is shown once.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, select, text, update

from app.db.schema import agent_enrollments, agent_sessions, audit_events, job_attempts, leases
from app.domain.leases import LeaseError
from app.services.activity import ActivityLog
from app.services.agent_enrollment import (
    ENROLLMENT_TTL,
    EnrollmentError,
    create_enrollment,
    register_session,
    revoke_session,
)
from app.services.request_queue import RequestQueue
from app.store.postgres_requests import PostgresRequestStore
from tests.db.stage_b_support import (
    Clock,
    build_agent_mcp,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)
from tests.mcp_agent_support import ENROLLMENT_CREDENTIALS

SESSION_TTL = timedelta(hours=12)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(engine: Engine, tmp_path: Path, source: Path, slugs: list[str], clock: Clock) -> FastMCP:
    queue: RequestQueue = queue_for(engine, tmp_path / "work", source, frozenset(slugs), clock)
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), engine, session_ttl=SESSION_TTL)


def _enroll(engine: Engine, project: dict[str, Any], user: dict[str, Any], now: datetime) -> str:
    with engine.begin() as conn:
        created = create_enrollment(conn, project_id=project["id"], user_id=user["id"], login=user["login"], now=now)
    ENROLLMENT_CREDENTIALS[created.code] = created.session_credential
    return created.code


def _register(mcp: FastMCP, slug: str, code: str, name: str = "cursor-owner") -> dict[str, Any]:
    result: dict[str, Any] = call_tool(mcp, "register_agent", project_slug=slug, agent_name=name, enrollment_code=code)
    return result


def _sessions_named(engine: Engine, project_id: Any, name: str) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text(
                    "SELECT count(*) FROM agent_sessions s JOIN agents a ON a.id = s.agent_id "
                    "WHERE s.project_id = :p AND a.name = :n"
                ),
                {"p": project_id, "n": name},
            ).scalar_one()
        )


def _refusal_rows(engine: Engine, project_id: Any) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.action).where(
                audit_events.c.project_id == project_id, audit_events.c.outcome == "denied"
            )
        ).all()
    return [row.action for row in rows]


def _claim_with_session(
    mcp: FastMCP, engine: Engine, project: dict[str, Any], target: dict[str, Any]
) -> tuple[str, str]:
    """Create a request through the MCP tools, claim it, and return (request code, lease token digest)."""
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="E.12 session test",
        configuration={"vpc_id": "vpc-mock-01", "cidr_block": "10.10.3.0/24", "availability_zone": "mock-az-a"},
        idempotency_key=f"e12-{project['slug']}",
    )
    call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")
    return created["code"], _lease_digest(engine, created["code"])


def _lease_digest(engine: Engine, code: str) -> str:
    with engine.connect() as conn:
        return str(
            conn.execute(
                text(
                    "SELECT l.token_digest FROM leases l JOIN requests r ON r.id = l.request_id "
                    "WHERE r.code = :c AND l.released_at IS NULL"
                ),
                {"c": code},
            ).scalar_one()
        )


def _lease_session_id(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT l.agent_session_id FROM leases l JOIN requests r ON r.id = l.request_id "
                "WHERE r.code = :c AND l.released_at IS NULL"
            ),
            {"c": code},
        ).scalar_one()


# --- enrollment codes -----------------------------------------------------------------------------


def test_enrollment_code_is_stored_only_as_a_digest_and_expires_in_24_hours(
    app_engine: Engine, owner_engine: Engine
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    now = datetime.now(UTC)
    code = _enroll(app_engine, project, admin, now)

    with app_engine.connect() as conn:
        row = conn.execute(select(agent_enrollments).where(agent_enrollments.c.project_id == project["id"])).one()
    assert row.code_digest == hashlib.sha256(code.encode()).hexdigest()
    assert code not in " ".join(str(value) for value in row)  # the plain code is in no column
    assert row.expires_at - now == ENROLLMENT_TTL == timedelta(hours=24)
    assert row.used_at is None and row.used_by_agent_session_id is None


# --- T-E12-01 .. T-E12-03 --------------------------------------------------------------------------


def test_t_e12_01_registration_without_an_enrollment_code_is_refused_and_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    with pytest.raises(ToolError, match="not valid for this project"):
        _register(mcp, project["slug"], "")
    with pytest.raises(ToolError, match="not valid for this project"):
        _register(mcp, project["slug"], "made-up-code-that-was-never-issued")

    assert _sessions_named(app_engine, project["id"], "cursor-owner") == 0
    assert _refusal_rows(app_engine, project["id"]).count("agent.registration_refused") == 2


def test_t_e12_02_code_for_project_a_used_for_project_b_is_refused(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project_a = make_project(app_engine)
    project_b = make_project(app_engine)
    admin_a = make_user(owner_engine, project_a, "admin")
    code_a = _enroll(app_engine, project_a, admin_a, datetime.now(UTC))
    mcp = _mcp(app_engine, tmp_path, source, [project_a["slug"], project_b["slug"]], Clock())

    with pytest.raises(ToolError, match="not valid for this project"):
        _register(mcp, project_b["slug"], code_a)

    assert _sessions_named(app_engine, project_b["id"], "cursor-owner") == 0
    # The code is still unused: it can register into its own project.
    registered = _register(mcp, project_a["slug"], code_a)
    assert registered["project_slug"] == project_a["slug"]


def test_t_e12_03_enrollment_code_used_twice_is_refused(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    code = _enroll(app_engine, project, admin, datetime.now(UTC))
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], Clock())

    first = _register(mcp, project["slug"], code, name="agent-first")
    assert first["session_id"]
    with pytest.raises(ToolError, match="not valid for this project"):
        _register(mcp, project["slug"], code, name="agent-second")

    assert _sessions_named(app_engine, project["id"], "agent-second") == 0
    with app_engine.connect() as conn:
        used = conn.execute(
            select(agent_enrollments.c.used_by_agent_session_id).where(agent_enrollments.c.project_id == project["id"])
        ).scalar_one()
    assert str(used) == first["session_id"]


# --- T-E12-04 and T-E12-05 -------------------------------------------------------------------------


def test_t_e12_04_expired_enrollment_code_is_refused(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(app_engine)
    admin = make_user(owner_engine, project, "admin")
    code = _enroll(app_engine, project, admin, datetime.now(UTC) - ENROLLMENT_TTL - timedelta(minutes=1))
    with pytest.raises(EnrollmentError) as refused, app_engine.begin() as conn:
        register_session(
            conn,
            project_id=project["id"],
            agent_name="late-agent",
            enrollment_code=code,
            credential=ENROLLMENT_CREDENTIALS[code],
            now=datetime.now(UTC),
            session_ttl=SESSION_TTL,
        )
    assert refused.value.reason == "expired_code"
    assert _sessions_named(app_engine, project["id"], "late-agent") == 0


def test_t_e12_04_expired_session_refuses_its_lease_tools(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    code, _ = _claim_with_session(mcp, app_engine, project, target)

    # The claim created a session with the configured lifetime.
    session_id = _lease_session_id(app_engine, code)
    with app_engine.connect() as conn:
        expires_at = conn.execute(
            select(agent_sessions.c.expires_at).where(agent_sessions.c.id == session_id)
        ).scalar_one()
    assert timedelta(hours=11, minutes=59) < expires_at - clock.now < timedelta(hours=12, minutes=1)

    # Move the claim session past its expiry: the lease is no longer active.
    with app_engine.begin() as conn:
        conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.id == session_id)
            .values(expires_at=clock.now - timedelta(minutes=1))
        )
    with pytest.raises(ToolError, match="No active lease|expired|revoked"):
        call_tool(mcp, "heartbeat", request_id=code)
    with pytest.raises(ToolError, match="No active lease|expired|revoked"):
        call_tool(mcp, "report_progress", request_id=code, message="still working")


def test_t_e12_05_revoked_session_is_refused_and_its_lease_is_released(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    admin = make_user(owner_engine, project, "admin")
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    code, _ = _claim_with_session(mcp, app_engine, project, target)
    session_id = _lease_session_id(app_engine, code)

    with app_engine.begin() as conn:
        revoked = revoke_session(
            conn,
            project_id=project["id"],
            session_id=session_id,
            reason="test revocation",
            now=clock.now,
            actor_login=admin["login"],
        )
    assert revoked is not None and revoked["status"] == "closed"
    with app_engine.connect() as conn:
        session = conn.execute(select(agent_sessions).where(agent_sessions.c.id == session_id)).one()
    assert session.status == "closed" and session.revoked_reason == "test revocation" and session.ended_at is not None

    with pytest.raises(ToolError, match="No active lease|expired|revoked"):
        call_tool(mcp, "heartbeat", request_id=code)

    # The sweep releases the lease and the request goes back to Pending (existing recovery path).
    queue = queue_for(app_engine, tmp_path / "work", source, frozenset([project["slug"]]), clock)
    queue.sweep_all()
    with app_engine.connect() as conn:
        lease = conn.execute(select(leases).where(leases.c.agent_session_id == session_id)).one()
    assert lease.released_at is not None


def test_t_e12_05_revoking_another_projects_session_is_not_found(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path
) -> None:
    project_a = make_project(app_engine)
    project_b = make_project(app_engine)
    admin_b = make_user(owner_engine, project_b, "admin")
    with app_engine.begin() as conn:
        agent_row = conn.execute(
            text(
                "INSERT INTO agents (project_id, name, principal_ref) VALUES (:p, 'a-agent', 'mcp-test') RETURNING id"
            ),
            {"p": project_a["id"]},
        ).one()
        session_a = conn.execute(
            text(
                "INSERT INTO agent_sessions (project_id, agent_id, execution_mode, expires_at) "
                "VALUES (:p, :a, 'manual_ide', now() + interval '1 hour') RETURNING id"
            ),
            {"p": project_a["id"], "a": agent_row.id},
        ).scalar_one()
    with app_engine.begin() as conn:
        result = revoke_session(
            conn,
            project_id=project_b["id"],
            session_id=session_a,
            reason="wrong project",
            now=datetime.now(UTC),
            actor_login=admin_b["login"],
        )
    assert result is None
    with app_engine.connect() as conn:
        status = conn.execute(select(agent_sessions.c.status).where(agent_sessions.c.id == session_a)).scalar_one()
    assert status == "active"


# --- M1: revocation releases every lease of the agent, and a closed session is never revived ----------------------


def _create_and_claim(
    mcp: FastMCP, project: dict[str, Any], target: dict[str, Any], number: int, holder: str
) -> tuple[str]:
    """A second and third request for one agent, so the agent holds more than one claim session."""
    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder=holder,
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary=f"M1 revocation test {number}",
        configuration={
            "vpc_id": "vpc-mock-01",
            "cidr_block": f"10.10.{100 + number}.0/24",
            "availability_zone": "mock-az-a",
        },
        idempotency_key=f"m1-{project['slug']}-{number}",
    )
    call_tool(mcp, "claim_request", request_id=created["code"], holder=holder)
    return (created["code"],)


def test_m1_revoked_agent_cannot_heartbeat_or_submit_and_all_its_leases_are_released(
    app_engine: Engine, owner_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    admin = make_user(owner_engine, project, "admin")
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    enrolled = _register(mcp, project["slug"], _enroll(app_engine, project, admin, clock.now))
    # Two claims by the same agent name: each claim opens its own session row for that agent.
    (code_one,) = _create_and_claim(mcp, project, target, 1, "cursor-owner")
    (code_two,) = _create_and_claim(mcp, project, target, 2, "cursor-owner")
    claim_sessions = {_lease_session_id(app_engine, code_one), _lease_session_id(app_engine, code_two)}
    assert uuid.UUID(enrolled["session_id"]) not in claim_sessions

    with app_engine.begin() as conn:
        revoked = revoke_session(
            conn,
            project_id=project["id"],
            session_id=uuid.UUID(enrolled["session_id"]),
            reason="m1 revocation",
            now=clock.now,
            actor_login=admin["login"],
        )
    assert revoked is not None

    every_session = claim_sessions | {uuid.UUID(enrolled["session_id"])}
    with app_engine.connect() as conn:
        statuses = (
            conn.execute(select(agent_sessions.c.status).where(agent_sessions.c.id.in_(every_session))).scalars().all()
        )
        lease_rows = conn.execute(select(leases).where(leases.c.agent_session_id.in_(claim_sessions))).all()
        attempt_statuses = (
            conn.execute(
                select(job_attempts.c.status).where(job_attempts.c.id.in_([row.job_attempt_id for row in lease_rows]))
            )
            .scalars()
            .all()
        )
    assert statuses == ["closed"] * 3
    assert len(lease_rows) == 2
    assert all(row.released_at is not None and row.release_reason == "session_revoked" for row in lease_rows)
    assert attempt_statuses == ["released", "released"]

    for code in (code_one, code_two):
        with pytest.raises(ToolError, match="No active lease|expired|revoked"):
            call_tool(mcp, "heartbeat", request_id=code)
        with pytest.raises(ToolError, match="No active lease|expired|revoked"):
            call_tool(mcp, "submit_code_diff", request_id=code)

    # A revoked agent cannot claim again under its name, even for a request that was released.
    with pytest.raises(ToolError, match="revoked"):
        call_tool(mcp, "claim_request", request_id=code_one, holder="cursor-owner")

    # Enrolling the agent again opens a new session, which lifts the refusal. The released attempts do not block the
    # request (no 500, no unique clash on the open attempt).
    _register(mcp, project["slug"], _enroll(app_engine, project, admin, clock.now))
    reclaimed = call_tool(mcp, "claim_request", request_id=code_one, holder="cursor-owner")
    assert reclaimed["state"] == "Claimed"


def test_m1_heartbeat_on_a_closed_session_is_refused_and_the_session_is_not_revived(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    clock = Clock()
    mcp = _mcp(app_engine, tmp_path, source, [project["slug"]], clock)
    code, token_digest = _claim_with_session(mcp, app_engine, project, target)
    session_id = _lease_session_id(app_engine, code)
    # The state the old revocation left behind: the session is closed while its lease is still open.
    with app_engine.begin() as conn:
        conn.execute(
            update(agent_sessions)
            .where(agent_sessions.c.id == session_id)
            .values(status="closed", ended_at=clock.now, revoked_at=clock.now, revoked_reason="m1 store test")
        )

    store = PostgresRequestStore(app_engine, clock=clock, session_ttl=SESSION_TTL)
    with pytest.raises(LeaseError, match="revoked"):
        store.touch_session(code, token_digest)
    with pytest.raises(LeaseError, match="revoked"):
        store.append_event(code, "request.progress", "cursor-owner", {"message": "still working"}, token_digest)
    with app_engine.connect() as conn:
        status = conn.execute(select(agent_sessions.c.status).where(agent_sessions.c.id == session_id)).scalar_one()
    assert status == "closed"

    with pytest.raises(ToolError, match="No active lease|expired|revoked"):
        call_tool(mcp, "heartbeat", request_id=code)
