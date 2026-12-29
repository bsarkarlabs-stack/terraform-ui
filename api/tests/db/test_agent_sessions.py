"""Stage E on real PostgreSQL 16, through the MCP tool interface: enrollment, sessions, revocation and lease renewal.

Covered: T-E1-02 (a credential of project A on project B is refused and audited), T-E1-03 (only digests are stored, no
plain credential, code or token in any table or in the work folder), T-E12-01 to T-E12-05 (enrollment and session
rules), T-E16-01 to T-E16-04 (renewal, stale epoch, the cap, idle expiry) and T-E7-03 (a late submit with an old
lease is refused). T-E1-01 (no bearer token gives 401) is tests/contract/test_mcp_endpoint.py.

No live Cursor, no AWS, no Git host: the tests call the MCP tools and the service directly with a fake clock.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, select

from app.db.schema import (
    agent_enrollment_codes,
    agent_sessions,
    agents,
    audit_events,
    leases,
    platform_events,
    requests,
)
from app.domain.leases import digest
from app.mcp_server import build_mcp
from app.services import agent_sessions as sessions
from app.services.activity import ActivityLog
from tests.db.helpers import uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    Clock,
    call_tool,
    make_project,
    make_source_repo,
    make_target,
    queue_for,
)

LEASE_TTL = timedelta(minutes=15)
LEASE_MAX = timedelta(hours=2)
SESSION_TTL = timedelta(hours=12)
REFUSED_ENROLLMENT = "Enrollment code is not valid for this project."
REFUSED_CREDENTIAL = "Session credential is not valid for this project."
# Values that are not credentials: wrong proofs used on purpose by the negative tests.
WRONG_ENROLLMENT = "enrollment-code-that-was-never-issued"  # noqa: S105
WRONG_LEASE_PROOF = "lease-proof-that-was-never-issued"  # noqa: S105


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source_repo(tmp_path)


def _env(app_engine: Engine, tmp_path: Path, source: Path) -> SimpleNamespace:
    project_a = make_project(app_engine)
    project_b = make_project(app_engine)
    clock = Clock()
    work = tmp_path / "work"
    queue = queue_for(app_engine, work, source, frozenset({project_a["slug"], project_b["slug"]}), clock)
    mcp = build_mcp(
        queue,
        ActivityLog(work),
        app_engine,
        lease_ttl=LEASE_TTL,
        lease_max=LEASE_MAX,
        session_ttl=SESSION_TTL,
        clock=clock,
    )
    return SimpleNamespace(
        a=project_a,
        b=project_b,
        ta=make_target(app_engine, project_a),
        tb=make_target(app_engine, project_b),
        clock=clock,
        queue=queue,
        mcp=mcp,
        work=work,
        engine=app_engine,
    )


def _enroll(env: SimpleNamespace, project: dict[str, Any]) -> str:
    with env.engine.begin() as conn:
        code, _ = sessions.create_enrollment_code(conn, project["id"], None, env.clock())
    return code


def _register(env: SimpleNamespace, project: dict[str, Any], code: str, name: str) -> dict[str, Any]:
    result: dict[str, Any] = call_tool(
        env.mcp, "register_agent", project_slug=project["slug"], enrollment_code=code, agent_name=name
    )
    return result


def _create(env: SimpleNamespace, project: dict[str, Any], target: dict[str, Any]) -> str:
    result = call_tool(
        env.mcp,
        "create_request_from_cursor",
        project_slug=project["slug"],
        holder="cursor-owner",
        target_key=target["key"],
        operation="create",
        resource_type="aws_subnet",
        summary="Stage E test request",
        configuration=dict(GOOD_CONFIG),
        idempotency_key=f"e-{uid()}-key",
    )
    code: str = result["code"]
    return code


def _claim(env: SimpleNamespace, request_code: str, holder: str) -> str:
    token: str = call_tool(env.mcp, "claim_request", request_id=request_code, holder=holder)["lease_token"]
    return token


def _epoch(env: SimpleNamespace, request_code: str) -> int:
    with env.engine.connect() as conn:
        value: int = conn.execute(
            select(leases.c.fencing_epoch)
            .select_from(leases.join(requests, requests.c.id == leases.c.request_id))
            .where(requests.c.code == request_code, leases.c.released_at.is_(None))
        ).scalar_one()
    return value


def _state(env: SimpleNamespace, request_code: str) -> str:
    with env.engine.connect() as conn:
        value: str = conn.execute(select(requests.c.state).where(requests.c.code == request_code)).scalar_one()
    return value


def _auth_refusals(env: SimpleNamespace) -> int:
    """Refusals of the MCP tools with reason auth (enrollment, session or renewal), from the audit table."""
    with env.engine.connect() as conn:
        rows = conn.execute(
            select(audit_events.c.detail).where(
                audit_events.c.action == "mcp.refused", audit_events.c.outcome == "denied"
            )
        ).all()
    return sum(1 for row in rows if row.detail.get("reason") == "auth")


def _session_credentials(env: SimpleNamespace, project: dict[str, Any]) -> int:
    with env.engine.connect() as conn:
        rows = conn.execute(
            select(agent_sessions.c.id).where(
                agent_sessions.c.project_id == project["id"], agent_sessions.c.credential_digest.is_not(None)
            )
        ).all()
    return len(rows)


def _enrollment_used_at(env: SimpleNamespace, code: str) -> Any:
    with env.engine.connect() as conn:
        return conn.execute(
            select(agent_enrollment_codes.c.used_at).where(agent_enrollment_codes.c.code_digest == digest(code))
        ).scalar_one()


def _session_id(env: SimpleNamespace, credential: str) -> uuid.UUID:
    with env.engine.connect() as conn:
        value = conn.execute(
            select(agent_sessions.c.id).where(agent_sessions.c.credential_digest == digest(credential))
        ).scalar_one()
    return uuid.UUID(str(value))


def _renew(env: SimpleNamespace, request_code: str, token: str, epoch: int, credential: str) -> dict[str, Any]:
    result: dict[str, Any] = call_tool(
        env.mcp,
        "renew_lease",
        request_id=request_code,
        lease_token=token,
        fencing_epoch=epoch,
        session_credential=credential,
    )
    return result


# --- T-E12-01: registration without a valid enrollment is refused and audited ----------------------------------------


def test_T_E12_01_registration_without_enrollment_is_refused_and_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    refusals_before = _auth_refusals(env)

    with pytest.raises(ToolError, match=REFUSED_ENROLLMENT):
        _register(env, env.a, WRONG_ENROLLMENT, "agent-a")

    assert _auth_refusals(env) == refusals_before + 1
    assert _session_credentials(env, env.a) == 0


# --- T-E12-02: an enrollment of project A used for project B is refused ----------------------------------------------


def test_T_E12_02_enrollment_for_project_a_used_for_project_b_is_refused(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    code = _enroll(env, env.a)

    with pytest.raises(ToolError, match=REFUSED_ENROLLMENT):
        _register(env, env.b, code, "agent-b")

    assert _enrollment_used_at(env, code) is None  # the refused use does not spend the code
    assert _register(env, env.a, code, "agent-a")["session_credential"]


# --- T-E12-03: an enrollment used twice is refused --------------------------------------------------------------------


def test_T_E12_03_enrollment_used_twice_is_refused(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    env = _env(app_engine, tmp_path, source)
    code = _enroll(env, env.a)
    _register(env, env.a, code, "agent-a")
    refusals_before = _auth_refusals(env)

    with pytest.raises(ToolError, match=REFUSED_ENROLLMENT):
        _register(env, env.a, code, "agent-a-again")

    assert _auth_refusals(env) == refusals_before + 1
    assert _session_credentials(env, env.a) == 1


# --- T-E12-04: an expired session is refused on renewal --------------------------------------------------------------


def test_T_E12_04_expired_session_is_refused(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    env = _env(app_engine, tmp_path, source)
    registered = _register(env, env.a, _enroll(env, env.a), "agent-a")
    credential = registered["session_credential"]
    request_code = _create(env, env.a, env.ta)
    token = _claim(env, request_code, "agent-a")
    epoch = _epoch(env, request_code)

    env.clock.advance(SESSION_TTL + timedelta(hours=1))
    with pytest.raises(ToolError, match="Agent session has expired"):
        _renew(env, request_code, token, epoch, credential)


# --- T-E12-05: a revoked session is refused, and its lease is released -----------------------------------------------


def test_T_E12_05_revoked_session_is_refused_and_its_lease_released(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    token = _claim(env, request_code, "agent-a")
    epoch = _epoch(env, request_code)

    with env.engine.begin() as conn:
        released = sessions.revoke_session(conn, uuid.UUID(str(env.a["id"])), _session_id(env, credential), env.clock())
    assert released == 1

    with pytest.raises(ToolError, match="Agent session has been revoked"):
        _renew(env, request_code, token, epoch, credential)
    with env.engine.connect() as conn:
        lease = conn.execute(
            select(leases.c.released_at, leases.c.release_reason)
            .join(requests, requests.c.id == leases.c.request_id)
            .where(requests.c.code == request_code)
        ).one()
    assert lease.released_at is not None
    assert lease.release_reason == "session_revoked"

    env.queue.sweep_all()
    assert _state(env, request_code) == "Pending"


# --- T-E1-02: a credential of project A on project B is refused and audited ------------------------------------------


def test_T_E1_02_credential_of_project_a_on_project_b_is_refused_and_audited(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_in_b = _create(env, env.b, env.tb)
    refusals_before = _auth_refusals(env)

    with pytest.raises(ToolError, match=REFUSED_CREDENTIAL):
        _renew(env, request_in_b, WRONG_LEASE_PROOF, 1, credential)

    assert _auth_refusals(env) == refusals_before + 1


# --- T-E1-03: only digests are stored; no plain credential, code or lease token anywhere -----------------------------


def test_T_E1_03_only_digests_are_stored_and_no_secret_reaches_a_table_or_the_log(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    code = _enroll(env, env.a)
    credential = _register(env, env.a, code, "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    token = _claim(env, request_code, "agent-a")
    secrets_in_use = [code, credential, token]

    dumps: list[str] = []
    with app_engine.connect() as conn:
        for table in (agent_sessions, agent_enrollment_codes, leases, agents, requests, audit_events, platform_events):
            dumps.extend(str(row) for row in conn.execute(select(table)).all())
    for secret in secrets_in_use:
        assert all(secret not in dump for dump in dumps), "a plain secret was stored in a table"

    with app_engine.connect() as conn:
        stored = conn.execute(select(agent_sessions.c.credential_digest)).scalars().all()
    assert digest(credential) in stored

    for path in env.work.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert all(secret not in text for secret in secrets_in_use), f"a plain secret is in {path.name}"


# --- T-E16-01: renewal with the current token and epoch extends the lease by one TTL ---------------------------------


def test_T_E16_01_renewal_with_current_token_and_epoch_extends_the_lease(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    token = _claim(env, request_code, "agent-a")
    epoch = _epoch(env, request_code)

    env.clock.advance(timedelta(minutes=5))
    renewed = _renew(env, request_code, token, epoch, credential)

    assert renewed["renewed"] is True
    assert datetime.fromisoformat(renewed["lease_expires_at"]) == env.clock() + LEASE_TTL
    assert "lease_token" not in renewed and "session_credential" not in renewed


# --- T-E16-02: a stale fencing epoch, or an old token, is refused -----------------------------------------------------


def test_T_E16_02_stale_epoch_and_old_token_are_refused(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    old_token = _claim(env, request_code, "agent-a")
    old_epoch = _epoch(env, request_code)
    call_tool(env.mcp, "update_request_status", request_id=request_code, lease_token=old_token, target_state="Pending")
    new_token = _claim(env, request_code, "agent-a")
    new_epoch = _epoch(env, request_code)
    assert new_epoch > old_epoch

    with pytest.raises(ToolError, match="Fencing epoch is stale"):
        _renew(env, request_code, new_token, old_epoch, credential)
    with pytest.raises(ToolError, match="Lease token does not match"):
        _renew(env, request_code, old_token, new_epoch, credential)
    assert _renew(env, request_code, new_token, new_epoch, credential)["renewed"] is True


# --- T-E16-03: renewal stops at the maximum total duration; the lease then expires and the request is Pending ---------


def test_T_E16_03_renewal_after_the_cap_is_refused_and_the_request_returns_to_pending(
    app_engine: Engine, tmp_path: Path, source: Path
) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    claimed_at = env.clock()
    token = _claim(env, request_code, "agent-a")
    epoch = _epoch(env, request_code)

    last_expiry = None
    for _ in range(11):  # every 10 minutes, up to 110 minutes; each renewal moves the expiry to at most the cap
        env.clock.advance(timedelta(minutes=10))
        last_expiry = datetime.fromisoformat(_renew(env, request_code, token, epoch, credential)["lease_expires_at"])
    assert last_expiry == claimed_at + LEASE_MAX

    env.clock.advance(timedelta(minutes=10))  # minute 120: the cap is reached
    with pytest.raises(ToolError, match="maximum duration"):
        _renew(env, request_code, token, epoch, credential)

    env.queue.sweep_all()
    assert _state(env, request_code) == "Pending"


# --- T-E16-04: an idle session's lease expires without renewal -------------------------------------------------------


def test_T_E16_04_idle_session_lease_expires_without_renewal(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    env = _env(app_engine, tmp_path, source)
    credential = _register(env, env.a, _enroll(env, env.a), "agent-a")["session_credential"]
    request_code = _create(env, env.a, env.ta)
    token = _claim(env, request_code, "agent-a")
    epoch = _epoch(env, request_code)

    env.clock.advance(LEASE_TTL + timedelta(minutes=1))  # no renewal, no heartbeat
    recovered = env.queue.sweep_all()["recovered"]

    assert recovered >= 1
    assert _state(env, request_code) == "Pending"
    with pytest.raises(ToolError, match="No active lease"):
        _renew(env, request_code, token, epoch, credential)


# --- T-E7-03: a late submit with an old lease (old token and fencing epoch) is refused --------------------------------


def test_T_E7_03_late_submit_with_an_old_lease_is_refused(app_engine: Engine, tmp_path: Path, source: Path) -> None:
    env = _env(app_engine, tmp_path, source)
    request_code = _create(env, env.a, env.ta)
    old_token = _claim(env, request_code, "cursor-owner")
    call_tool(env.mcp, "update_request_status", request_id=request_code, lease_token=old_token, target_state="Pending")
    _claim(env, request_code, "cursor-owner")

    with pytest.raises(ToolError, match="(?i)lease"):
        call_tool(env.mcp, "submit_code_diff", request_id=request_code, lease_token=old_token)
    assert _state(env, request_code) == "Claimed"
