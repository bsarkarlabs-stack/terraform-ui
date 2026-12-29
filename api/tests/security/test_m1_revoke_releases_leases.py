"""M1 (security): a revoked agent loses its leases and cannot act on them (Stage E, E.12).

Bug on main: revoke_session (app/services/agent_enrollment.py) closes only the session that was named, which is the
registration session. Each claim opens its own agent_sessions row for the same agent (PostgresRequestStore._open_claim),
so the claim's lease stays open and its session stays usable. A later heartbeat then revives the closed session
(PostgresRequestStore._beat sets status back to "active"), which is also the cause of the 500 in B5.

Expected after a revoke of the agent, for every session of that agent:
- T-M1-01 the agent's open leases are released (after the existing sweep: released_at is set, the request is Pending);
- T-M1-02 heartbeat is refused with the lease message (a ToolError, not a server error), and the session is not revived;
- T-M1-03 report_progress and submit_code_diff are refused, the request does not move to CodeReady;
- T-M1-04 the claim session of the revoked agent is closed by the revoke itself (before any sweep).

These tests need the real PostgreSQL store (leases, sessions, the sweep). They are skipped on hosts without the owner
test database; the owner run sets TEST_OWNER_DATABASE_URL and TEST_APP_DATABASE_URL (Compose `tests` service).
No real credential and no real AWS: the project, user, target and agent are test fixtures.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, select, text

from app.db.schema import agent_sessions, leases
from app.mcp_server import build_mcp
from app.services.activity import ActivityLog
from app.services.agent_enrollment import create_enrollment, revoke_session
from app.services.request_queue import RequestQueue
from tests.db.conftest import app_engine, owner_engine  # noqa: F401  (PostgreSQL fixtures, see `engine`)
from tests.db.stage_b_support import Clock, call_tool, make_project, make_source_repo, make_target, make_user, queue_for

NEEDS_POSTGRES = "needs PostgreSQL (owner run)"
REFUSAL = "No active lease|Lease has expired"
SESSION_TTL = timedelta(hours=12)

pytestmark = pytest.mark.skipif(
    not (os.environ.get("TEST_OWNER_DATABASE_URL") and os.environ.get("TEST_APP_DATABASE_URL")),
    reason=NEEDS_POSTGRES,
)


@dataclass
class Scenario:
    project: dict[str, Any]
    admin: dict[str, Any]
    clock: Clock
    mcp: FastMCP
    registration_session: uuid.UUID  # the session the admin revokes from the dashboard
    code: str  # the claimed request
    token: str  # its lease token (shown once by claim_request)
    claim_session: Any  # the agent_sessions row of the claim (a different row from the registration session)


@pytest.fixture
def engine(request: pytest.FixtureRequest) -> Engine:
    """The PostgreSQL engine of tests/db (owner migrations, runtime role). Requested by name, so the test
    signatures do not shadow the imported fixture."""
    found: Engine = request.getfixturevalue("app_engine")
    return found


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _mcp(engine: Engine, tmp_path: Path, source: Path, slug: str, clock: Clock) -> FastMCP:
    queue: RequestQueue = queue_for(engine, tmp_path / "work", source, frozenset([slug]), clock)
    return build_mcp(queue, ActivityLog(tmp_path / "work"), engine, session_ttl=SESSION_TTL)


def _scenario(engine: Engine, tmp_path: Path, source: Path) -> Scenario:
    project = make_project(engine)
    target = make_target(engine, project)
    admin = make_user(engine, project, "admin")
    clock = Clock()
    mcp = _mcp(engine, tmp_path, source, project["slug"], clock)

    with engine.begin() as conn:
        enrollment = create_enrollment(
            conn, project_id=project["id"], user_id=admin["id"], login=admin["login"], now=clock.now
        )
    registered: dict[str, Any] = call_tool(
        mcp,
        "register_agent",
        project_slug=project["slug"],
        agent_name="cursor-owner",
        enrollment_code=enrollment.code,
    )

    created = call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="M1 revoke test",
        configuration={"vpc_id": "vpc-mock-01", "cidr_block": "10.10.4.0/24", "availability_zone": "mock-az-a"},
        idempotency_key=f"m1-{project['slug']}",
    )
    claimed = call_tool(mcp, "claim_request", request_id=created["code"], holder="cursor-owner")
    claim_session = _open_lease(engine, created["code"]).agent_session_id
    return Scenario(
        project=project,
        admin=admin,
        clock=clock,
        mcp=mcp,
        registration_session=uuid.UUID(str(registered["session_id"])),
        code=str(created["code"]),
        token=str(claimed["lease_token"]),
        claim_session=claim_session,
    )


def _open_lease(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT l.id, l.agent_session_id FROM leases l JOIN requests r ON r.id = l.request_id "
                "WHERE r.code = :c AND l.released_at IS NULL"
            ),
            {"c": code},
        ).one()


def _session(engine: Engine, session_id: Any) -> Any:
    with engine.connect() as conn:
        return conn.execute(select(agent_sessions).where(agent_sessions.c.id == session_id)).one()


def _request_state(engine: Engine, code: str) -> str:
    with engine.connect() as conn:
        return str(conn.execute(text("SELECT state FROM requests WHERE code = :c"), {"c": code}).scalar_one())


def _revoke(engine: Engine, scenario: Scenario) -> None:
    with engine.begin() as conn:
        revoked = revoke_session(
            conn,
            project_id=scenario.project["id"],
            session_id=scenario.registration_session,
            reason="M1 test revocation",
            now=scenario.clock.now,
            actor_login=scenario.admin["login"],
        )
    assert revoked is not None and revoked["status"] == "closed"


def test_t_m1_01_revoke_releases_the_agents_open_leases(engine: Engine, tmp_path: Path, source: Path) -> None:
    scenario = _scenario(engine, tmp_path, source)
    lease_id = _open_lease(engine, scenario.code).id

    _revoke(engine, scenario)

    # The existing sweep (B.6) releases an expired lease and returns the request to Pending.
    queue_for(engine, tmp_path / "work", source, frozenset([scenario.project["slug"]]), scenario.clock).sweep_all()
    with engine.connect() as conn:
        lease = conn.execute(select(leases).where(leases.c.id == lease_id)).one()
    assert lease.released_at is not None
    assert _request_state(engine, scenario.code) == "Pending"


def test_t_m1_02_heartbeat_after_revoke_is_refused_and_does_not_revive_the_session(
    engine: Engine, tmp_path: Path, source: Path
) -> None:
    scenario = _scenario(engine, tmp_path, source)
    before = _session(engine, scenario.claim_session)

    _revoke(engine, scenario)

    # A refusal: a ToolError with the lease message. A server error would be another exception type and fails here.
    with pytest.raises(ToolError, match=REFUSAL):
        call_tool(scenario.mcp, "heartbeat", request_id=scenario.code, lease_token=scenario.token)

    after = _session(engine, scenario.claim_session)
    assert after.status == "closed"
    assert after.ended_at is not None
    assert after.last_heartbeat_at == before.last_heartbeat_at


def test_t_m1_03_progress_and_submit_after_revoke_are_refused(engine: Engine, tmp_path: Path, source: Path) -> None:
    scenario = _scenario(engine, tmp_path, source)

    _revoke(engine, scenario)

    with pytest.raises(ToolError, match=REFUSAL):
        call_tool(
            scenario.mcp,
            "report_progress",
            request_id=scenario.code,
            lease_token=scenario.token,
            message="still working",
        )
    with pytest.raises(ToolError, match=REFUSAL):
        call_tool(scenario.mcp, "submit_code_diff", request_id=scenario.code, lease_token=scenario.token)

    # The refused calls wrote nothing: the request did not move to CodeReady and the claim session stays closed.
    assert _request_state(engine, scenario.code) != "CodeReady"
    assert _session(engine, scenario.claim_session).status == "closed"


def test_t_m1_04_revoke_closes_the_claim_session_of_the_same_agent(
    engine: Engine, tmp_path: Path, source: Path
) -> None:
    scenario = _scenario(engine, tmp_path, source)
    assert str(scenario.claim_session) != scenario.registration_session

    _revoke(engine, scenario)

    assert _session(engine, scenario.claim_session).status == "closed"
