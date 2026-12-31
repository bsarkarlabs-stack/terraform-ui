"""TEST-ONLY. Agent sessions for MCP tool tests (E23-1). Credentials here are generated per run and never stored.

With a database, calls carry a real session credential in the x-sbe-agent-session header and the real check runs.
Without a database the platform refuses every session, so those tests replace the check with `stub_session`.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.server.lowlevel.server import request_ctx
from mcp.shared.context import RequestContext
from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app import mcp_server
from app.db.schema import agent_sessions, agents, projects, requests
from app.domain.leases import digest
from app.services.agent_session_auth import SESSION_HEADER, new_credential

SESSION_TOOLS = frozenset(
    {
        "server_status",
        "register_agent",
        "list_pending_requests",
        "claim_request",
        "get_request_configuration",
        "heartbeat",
        "report_progress",
        "get_project_context",
        "create_request_from_cursor",
        "get_aws_inventory",
        "get_deployment_result",
        "get_terraform_schema",
        "update_request_status",
        "submit_code_diff",
        "get_project_stack_context",
        "get_request_stack_directory",
    }
)


class StubSession:
    """No-database stand-in for the session check. Set `key` to act as another session."""

    key = "stub-session-a"


@pytest.fixture
def stub_session(monkeypatch: pytest.MonkeyPatch) -> StubSession:
    stub = StubSession()
    monkeypatch.setattr(mcp_server, "_authenticate", lambda engine, credential: mcp_server.Caller(stub.key, None, None))
    return stub


def open_session(engine: Engine, project_slug: str, agent_name: str, source: str = "cursor_manual") -> str:
    """Insert one agent session with a credential digest, as register_agent leaves it. Returns the credential."""
    credential = new_credential()
    with engine.begin() as conn:
        project_id = conn.execute(select(projects.c.id).where(projects.c.slug == project_slug)).scalar_one()
        conn.execute(
            pg_insert(agents)
            .values(project_id=project_id, name=agent_name, principal_ref="mcp-enrolled")
            .on_conflict_do_nothing(index_elements=["project_id", "name"])
        )
        agent_id = conn.execute(
            select(agents.c.id).where(agents.c.project_id == project_id, agents.c.name == agent_name)
        ).scalar_one()
        conn.execute(
            agent_sessions.insert().values(
                project_id=project_id,
                agent_id=agent_id,
                execution_mode="manual_ide",
                source=source,
                credential_digest=digest(credential),
            )
        )
    return credential


def with_agents(mcp: FastMCP, engine: Engine) -> FastMCP:
    """Remember the engine and the sessions of this server, so call_tool can send the right credential."""
    mcp.test_engine = engine  # type: ignore[attr-defined]
    mcp.test_sessions = {}  # type: ignore[attr-defined]
    mcp.test_claims = {}  # type: ignore[attr-defined]
    mcp.test_last = None  # type: ignore[attr-defined]
    return mcp


# The session credential each enrollment code returned, keyed by code. Registration must present that credential
# (0033), so a test that creates a code remembers its credential here, and the harness sends it with register_agent.
ENROLLMENT_CREDENTIALS: dict[str, str] = {}


def credential_for(mcp: Any, name: str, arguments: dict[str, Any], agent: str | None) -> str:
    """The session of the calling agent: `agent`, else the holder, else the agent that claimed this request."""
    request_id = arguments.get("request_id")
    claimed_by = mcp.test_claims.get(request_id)
    agent_name = agent or arguments.get("holder") or arguments.get("agent_name") or claimed_by or "cursor-owner"
    slug = arguments.get("project_slug")
    if slug is None and request_id:
        with mcp.test_engine.connect() as conn:
            slug = conn.execute(
                select(projects.c.slug)
                .select_from(requests.join(projects, projects.c.id == requests.c.project_id))
                .where(requests.c.code == request_id)
            ).scalar_one_or_none()
    if name == "register_agent":
        credential = ENROLLMENT_CREDENTIALS.get(str(arguments.get("enrollment_code")), new_credential())
        mcp.test_pending = ((slug, agent_name), credential)
        return credential
    if slug is None:
        # Tools with no project or request argument still need a session (T-E1-02). Reuse the last one, or open
        # a session on an active project so the first call of a test can run.
        if mcp.test_last:
            return str(mcp.test_last)
        with mcp.test_engine.connect() as conn:
            slug = conn.execute(
                select(projects.c.slug).where(projects.c.status == "active").limit(1)
            ).scalar_one_or_none()
        if slug is None:
            return new_credential()
    known = mcp.test_sessions.get((slug, agent_name))
    if known is None:
        with mcp.test_engine.connect() as conn:
            exists = conn.execute(select(projects.c.id).where(projects.c.slug == slug)).first()
        if exists is None:
            return str(mcp.test_last or new_credential())
        known = mcp.test_sessions[(slug, agent_name)] = open_session(mcp.test_engine, slug, agent_name)
    mcp.test_last = known
    return str(known)


def enter_request(credential: str) -> Any:
    """Make an in-process tool call look like an HTTP call with the session header. Returns the reset token."""
    request = SimpleNamespace(headers={SESSION_HEADER: credential})
    return request_ctx.set(
        RequestContext(request_id=1, meta=None, session=None, lifespan_context=None, request=request)  # type: ignore[arg-type]
    )
