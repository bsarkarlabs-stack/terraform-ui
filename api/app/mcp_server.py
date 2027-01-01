"""The platform's one MCP server, `sbe-infrastructure` (architecture section 6).

The tools only call the RequestQueue service and the persistent services, which hold every rule.
- Project scope: every tool that touches a project or request checks the agent's allowed projects first
  (SBE_MCP_PROJECTS). A request outside scope and an unknown id give the same message.
- Audit: a refused call is written to the activity file, and, when a database is configured, to audit_events.
- Stateless and bearer-protected. Each agent also has its own session credential (E23-1), made by the client and sent
  in the x-sbe-agent-session header (SESSION_HEADER). register_agent stores its digest. Every tool call verifies the
  credential on that call: known, not revoked, not expired, same project, same agent name. The shared bearer token
  alone is never enough (T-E1-02).
- The lease token never leaves this process. It is held here for the session that claimed, so it is never a tool
  argument or result. A restart drops it: the lease then expires and the request is claimed again.

Fail closed: if SBE_MCP_TOKEN is not set, every request to the MCP endpoint gets 401.
Actual Cursor connection and enrollment are configured in Stage E. The tools here are tested through the MCP
tool interface itself, not through a live Cursor.
"""

from __future__ import annotations

import functools
import hmac
import logging
import re
import threading
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import IntegrityError

from app.db.inventory import RESOURCE_TYPES
from app.db.schema import (
    agent_sessions,
    agents,
    projects,
    requests,
    target_memberships,
    targets,
    validation_results,
)
from app.domain.agent_source import DEFAULT_SOURCE, SOURCE_HEADER, mcp_source
from app.domain.leases import LeaseError, digest
from app.domain.request_state import RequestState
from app.domain.validation_retry import RetryLimitReached, SubmittedTooSoon
from app.integrations.interfaces import (
    NotConfiguredDeploymentResult,
    NotConfiguredError,
)
from app.registry.catalog import CatalogError, pinned_catalog
from app.services import cursor_context
from app.services.activity import ActivityLog
from app.services.agent_enrollment import EnrollmentError, record_refusal, register_session
from app.services.agent_session_auth import CREDENTIAL_PATTERN, SESSION_HEADER
from app.services.agent_sessions import AgentAuthError, verify_session
from app.services.audit import record as audit_record
from app.services.inventory import read_inventory_for_agent
from app.services.lifecycle_store import PostgresLifecycleStore
from app.services.mcp_arg_guard import SessionCredentialInArgsError, refuse_session_credential_in_args
from app.services.project_context import ProjectNotFound, project_context
from app.services.request_queue import HOLDER_PATTERN, NOT_IN_SCOPE, RequestQueue, ScopeError
from app.services.requests_db import create_request, cursor_actor, get_request
from app.services.validation import RunBusy, ValidationInput, stack_run_lock, unavailable_outcome
from app.services.workspace import WorkspaceError
from app.services.workspace_feedback import feedback_response, outcome_response, pending_response
from app.store.requests import RequestRecord

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

logger = logging.getLogger("sbe.mcp")

SERVER_NAME = "sbe-infrastructure"
MCP_MOUNT_PATH = "/mcp"
IDEMPOTENCY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


SESSION_REQUIRED = f"An agent session credential is required in the {SESSION_HEADER} header."
SESSION_NOT_VALID = "Agent session is not valid."
NO_HELD_LEASE = "No active lease for this request in this agent session."


@dataclass(frozen=True)
class Caller:
    """The verified agent session behind one call. `key` is the credential digest, never the credential."""

    key: str
    project_slug: str | None
    agent_name: str | None


def _presented_credential(ctx: Context | None) -> str | None:  # type: ignore[type-arg]
    return _header(ctx, SESSION_HEADER)


def _authenticate(engine: Engine | None, credential: str | None) -> Caller:
    """Check the session on every call. Fails closed: without a database there is no session, so nothing passes."""
    if not credential or not CREDENTIAL_PATTERN.fullmatch(credential):
        raise AgentAuthError(SESSION_REQUIRED)
    if engine is None:
        raise AgentAuthError(SESSION_NOT_VALID)
    key = digest(credential)
    with engine.connect() as conn:
        row = conn.execute(
            select(agent_sessions.c.project_id, projects.c.slug, agents.c.name)
            .select_from(
                agent_sessions.join(agents, agents.c.id == agent_sessions.c.agent_id).join(
                    projects, projects.c.id == agent_sessions.c.project_id
                )
            )
            .where(agent_sessions.c.credential_digest == key, projects.c.status == "active")
        ).first()
        if row is None:
            raise AgentAuthError(SESSION_NOT_VALID)
        verify_session(conn, row.project_id, credential, datetime.now(UTC))  # revoked and expired are refused here
    return Caller(key=key, project_slug=row.slug, agent_name=row.name)


def _require_own(caller: Caller, project_slug: str | None, holder: str | None) -> None:
    """The session works for its own project and agent name only. Another project looks like an unknown request."""
    if caller.project_slug is not None and project_slug != caller.project_slug:
        raise ScopeError(NOT_IN_SCOPE)
    if holder is not None and caller.agent_name is not None and holder != caller.agent_name:
        raise AgentAuthError("holder must be the agent name of this session.")


def _summary(record: RequestRecord) -> dict[str, Any]:
    """Request fields an agent may see. Never a lease token, a patch or a secret."""
    return {
        "request_id": record.id,
        "project_id": record.project_id,
        "target_id": record.target_id,
        "summary": record.summary,
        "state": record.state.value,
    }


def _brief(result: Any) -> str:
    """Short, safe summary of a successful result for the activity log. Never tokens or values."""
    if isinstance(result, list):
        return f"{len(result)} item(s)"
    if isinstance(result, dict):
        if "state" in result:
            return f"state={result['state']}"
        if "resource_type" in result:
            return f"fields={len(result.get('fields', []))}"
        if "configuration" in result:
            return f"keys={len(result['configuration'])}"
    return "done"


def _reason(exc: BaseException) -> str:
    """Fixed reason words for the audit row. The error text itself may name a request, so it is not stored."""
    if isinstance(exc, ScopeError | ProjectNotFound):
        return "scope"
    if isinstance(exc, LeaseError):
        return "lease"
    if isinstance(exc, AgentAuthError):
        return "session"
    if isinstance(exc, NotConfiguredError):
        return "not_configured"
    if isinstance(exc, WorkspaceError):
        return "workspace"
    if isinstance(exc, RetryLimitReached):
        return "retry_limit"
    if isinstance(exc, SubmittedTooSoon):
        return "min_interval"
    if isinstance(exc, ValueError):
        return "input"
    return "error"


def _audited(
    tool: str, activity: ActivityLog, engine: Engine | None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """One activity line per call (ok or refused). A refused call is also audited when a database is configured."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> Any:
            # E23 (M8): every argument, at any depth, keys included, is checked before the tool runs. A refused call
            # is logged without its arguments: request_id or holder may be the credential itself.
            try:
                refuse_session_credential_in_args({"args": list(args), "kwargs": kwargs})
            except SessionCredentialInArgsError as exc:
                activity.record(tool, None, None, "refused", str(exc))
                _audit_refusal(engine, tool, None, exc)
                raise
            request_id = kwargs.get("request_id") or kwargs.get("resource_type") or kwargs.get("project_slug")
            holder = kwargs.get("holder")
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                activity.record(tool, request_id, holder, "refused", str(exc))
                _audit_refusal(engine, tool, holder, exc)
                raise
            activity.record(tool, request_id, holder, "ok", _brief(result))
            return result

        return inner

    return wrap


def _audit_refusal(engine: Engine | None, tool: str, holder: str | None, exc: BaseException) -> None:
    """Write the refusal in its own transaction, so it is kept even though the call failed."""
    if engine is None:
        return
    actor = holder if holder and HOLDER_PATTERN.fullmatch(holder) else "mcp"
    with engine.begin() as conn:
        audit_record(
            conn,
            project_id=None,
            actor_type="agent",
            actor_id=actor,
            action="mcp.refused",
            outcome="denied",
            target_type="mcp_tool",
            target_id=tool,
            detail={"reason": _reason(exc)},
        )


def _header(ctx: Context | None, name: str) -> str | None:  # type: ignore[type-arg]
    """One HTTP header of the call. None when there is no HTTP request (in-process calls)."""
    if ctx is None:
        return None
    try:
        request = ctx.request_context.request
    except ValueError:  # no request context outside an MCP call
        return None
    headers = getattr(request, "headers", None)
    return None if headers is None else headers.get(name)


def _declared_source(ctx: Context | None) -> str:  # type: ignore[type-arg]
    """The source the MCP client declared in its HTTP header. No header: the default."""
    declared = _header(ctx, SOURCE_HEADER)
    return DEFAULT_SOURCE if declared is None else mcp_source(declared)


def _to_value_error(exc: HTTPException) -> ValueError:
    """Validation raised by the shared request service becomes a plain refusal for the agent."""
    return ValueError(str(exc.detail))


def build_mcp(
    queue: RequestQueue,
    activity: ActivityLog,
    engine: Engine | None = None,
    session_ttl: timedelta = timedelta(hours=12),
    validate: Callable[[ValidationInput], object] | None = None,
) -> FastMCP:
    """`validate` is ValidationService.validate (Stage F). It runs after a stored submit, on its own thread."""
    # Stateless, plain JSON replies: the simplest mode for one local client (Cursor).
    # streamable_http_path="/" because the app is mounted at /mcp.
    # DNS-rebinding protection stays on. Only localhost hosts are allowed, because the
    # port is published on 127.0.0.1 only (see docker-compose.yml).
    mcp = FastMCP(
        SERVER_NAME,
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
        ),
    )

    def tool_audit(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        return _audited(name, activity, engine)

    def require_project(project_slug: str) -> None:
        if not queue.allows_project(project_slug):
            raise ScopeError(NOT_IN_SCOPE)

    # request id -> (session key, lease token). Memory only; the store keeps the digest of the token.
    held: dict[str, tuple[str, str]] = {}

    def authenticate(ctx: Context) -> Caller:  # type: ignore[type-arg]
        """Per-call session check (T-E1-02). Nothing is cached between calls."""
        return _authenticate(engine, _presented_credential(ctx))

    def authorize_project(ctx: Context, project_slug: str) -> Caller:  # type: ignore[type-arg]
        """Session first, then the configured MCP project list, then the session's own project."""
        caller = authenticate(ctx)
        require_project(project_slug)
        _require_own(caller, project_slug, None)
        return caller

    def authorize_request(
        ctx: Context,  # type: ignore[type-arg]
        request_id: str,
        permission: str,
        holder: str | None = None,
    ) -> Caller:
        """Session first (its refusal says nothing about the request), then visibility, then ownership."""
        caller = authenticate(ctx)
        if _agent_request_refused(queue, engine, request_id, holder or caller.agent_name or "mcp", permission):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        queue.ensure_in_scope(request_id)
        _require_own(caller, None if caller.project_slug is None else _request_project(engine, request_id), holder)
        return caller

    def held_token(caller: Caller, request_id: str) -> str:
        entry = held.get(request_id)
        if entry is None or entry[0] != caller.key:
            raise LeaseError(NO_HELD_LEASE)
        return entry[1]

    @mcp.tool()
    def server_status(ctx: Context) -> dict[str, str]:  # type: ignore[type-arg]
        """Read-only check that the platform MCP server is reachable. Returns no project or AWS data."""
        authenticate(ctx)
        return {"server": SERVER_NAME, "status": "ok"}

    @mcp.tool()
    @tool_audit("register_agent")
    # Bare Context: FastMCP injects the context only when the annotation is a plain class (not Context[...]).
    def register_agent(ctx: Context, project_slug: str, agent_name: str, enrollment_code: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Register this agent in one project with an enrollment code from the dashboard (single use, 24 hours).

        The shared MCP token is checked on the HTTP request before any tool runs. The client's own session credential
        comes in the x-sbe-agent-session header and is bound to the new session; it is never returned. Without a
        valid code for this project no session is created. The session expires after SBE_AGENT_SESSION_HOURS.
        """
        require_project(project_slug)
        credential = _presented_credential(ctx)
        if not credential or not CREDENTIAL_PATTERN.fullmatch(credential):
            raise AgentAuthError(SESSION_REQUIRED)
        if engine is None:
            raise ValueError("Agent registration needs the persistent store.")
        if not HOLDER_PATTERN.fullmatch(agent_name):
            raise ValueError("agent_name must be 1 to 64 letters, digits, dots, dashes or underscores.")
        with engine.begin() as conn:
            project_id = _active_project_id(conn, project_slug)
        if project_id is None:
            raise ScopeError(NOT_IN_SCOPE)
        try:
            with engine.begin() as conn:
                registered = register_session(
                    conn,
                    project_id=project_id,
                    agent_name=agent_name,
                    enrollment_code=enrollment_code,
                    credential=credential,
                    now=datetime.now(UTC),
                    session_ttl=session_ttl,
                )
                # Same transaction: a credential already in use rolls back and leaves the code unused.
                conn.execute(
                    update(agent_sessions)
                    .where(agent_sessions.c.id == registered.session_id)
                    .values(credential_digest=digest(credential), source=_declared_source(ctx))
                )
        except IntegrityError:
            raise AgentAuthError(SESSION_NOT_VALID) from None
        except EnrollmentError as exc:
            # The refusal is kept in its own transaction; the registration transaction was rolled back.
            with engine.begin() as conn:
                record_refusal(conn, project_id=project_id, agent_name=agent_name, reason=exc.reason)
            raise
        return {
            "session_id": str(registered.session_id),
            "project_slug": project_slug,
            "agent_name": agent_name,
            "expires_at": registered.expires_at.isoformat(),
        }

    @mcp.tool()
    @tool_audit("list_pending_requests")
    def list_pending_requests(ctx: Context) -> list[dict[str, Any]]:  # type: ignore[type-arg]
        """List requests in this agent's projects that can be claimed now. Ids and summaries only."""
        caller = authenticate(ctx)
        records = queue.list_pending()
        if caller.project_slug is not None:
            records = [record for record in records if record.project_id == caller.project_slug]
        # M4 / master 17.6: a request on a restricted, inactive or archived target is hidden from agents, as it is
        # for claim. A list is not a refusal, so this filter writes no audit row.
        visible = _agent_visible_request_codes(engine, [record.id for record in records])
        return [_summary(record) for record in records if record.id in visible]

    @mcp.tool()
    @tool_audit("claim_request")
    # Bare Context: FastMCP injects the context only when the annotation is a plain class (not Context[...]).
    def claim_request(ctx: Context, request_id: str, holder: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Claim a request. Returns the workspace folder name and the lease expiry. The claim belongs to your session.

        A claim that is not renewed before it expires goes back to Pending and its workspace is removed.
        A request can be claimed only a limited number of times, then it is Failed.
        """
        caller = authorize_request(ctx, request_id, "claim", holder)
        record, token = queue.claim(request_id, holder, source=_declared_source(ctx))
        if record.lease is None:  # claim() always sets the lease; this keeps the type honest
            raise RuntimeError("Claim did not produce a lease.")
        held[request_id] = (caller.key, token)
        binding = _binding(queue, request_id)
        return {
            **_summary(record),
            "base_revision": None if binding is None else binding["base_sha"],
            "lease_expires_at": record.lease.expires_at.isoformat(),
            "workspace": record.workspace,
        }

    @mcp.tool()
    @tool_audit("get_request_configuration")
    def get_request_configuration(ctx: Context, request_id: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Return the request's configuration (form values only). Needs your session's claim."""
        caller = authorize_request(ctx, request_id, "read")
        record = queue.get_configuration(request_id, held_token(caller, request_id))
        return {"request_id": record.id, "target_id": record.target_id, "configuration": record.configuration}

    @mcp.tool()
    @tool_audit("heartbeat")
    def heartbeat(ctx: Context, request_id: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Tell the platform this agent is still working on the claimed request. It does not extend the lease.

        Call it while you work. An idle IDE does not send heartbeats by itself.
        """
        caller = authorize_request(ctx, request_id, "heartbeat")
        record = queue.heartbeat(request_id, held_token(caller, request_id))
        expires = record.lease.expires_at.isoformat() if record.lease is not None else None
        return {**_summary(record), "lease_expires_at": expires}

    @mcp.tool()
    @tool_audit("report_progress")
    def report_progress(ctx: Context, request_id: str, message: str, percent: int | None = None) -> dict[str, Any]:  # type: ignore[type-arg]
        """Report a short progress line (1 to 200 characters) shown on the dashboard. Never paste code or secrets."""
        caller = authorize_request(ctx, request_id, "progress")
        record = queue.report_progress(request_id, held_token(caller, request_id), message, percent)
        return {**_summary(record), "recorded": True}

    @mcp.tool()
    @tool_audit("get_project_context")
    def get_project_context(ctx: Context, project_slug: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Read-only: the project's active targets (restricted ones marked) and the enabled resource types."""
        caller = authorize_project(ctx, project_slug)
        if engine is None:
            raise ValueError("Project context needs the persistent store.")
        try:
            context = project_context(engine, project_slug)
        except ProjectNotFound as exc:
            raise ScopeError(NOT_IN_SCOPE) from exc
        # D.9: every read leaves an mcp.read audit row (the same as the activity log line from tool_audit).
        with engine.begin() as conn:
            project_id = conn.execute(select(projects.c.id).where(projects.c.slug == project_slug)).scalar_one()
            audit_record(
                conn,
                project_id=project_id,
                actor_type="agent",
                actor_id=caller.agent_name or "mcp",
                action="mcp.read",
                outcome="allowed",
                target_type="project",
                target_id=project_slug,
                detail={"permission": "read", "count": len(context["targets"])},
            )
        return context

    @mcp.tool()
    @tool_audit("create_request_from_cursor")
    def create_request_from_cursor(
        ctx: Context,  # type: ignore[type-arg]
        project_slug: str,
        holder: str,
        target_key: str,
        operation: Literal["create", "modify"],
        resource_type: str,
        summary: str,
        configuration: dict[str, Any],
        idempotency_key: str,
        existing_item_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a request from Cursor (origin cursor). Same rules as the dashboard: catalog policy, secret refusal,
        size limit and idempotency. Restricted targets are not open to agents. Returns the request code and state.

        A modify needs existing_item_id: the inventory item of this project and target that it changes (D.7).
        The same refusal applies as on the dashboard and the REST API."""
        caller = authenticate(ctx)
        require_project(project_slug)
        _require_own(caller, project_slug, holder)
        if engine is None:
            raise ValueError("Requests from Cursor need the persistent store.")
        if not HOLDER_PATTERN.fullmatch(holder):
            raise ValueError("holder must be 1 to 64 letters, digits, dots, dashes or underscores.")
        if not IDEMPOTENCY_PATTERN.fullmatch(idempotency_key):
            raise ValueError("idempotency_key must be 8 to 128 letters, digits, dots, colons, dashes or underscores.")
        item_uuid: uuid.UUID | None = None
        if existing_item_id is not None:
            try:
                item_uuid = uuid.UUID(existing_item_id)
            except ValueError as exc:
                raise ValueError("existing_item_id must be an inventory item id.") from exc
        with engine.begin() as conn:
            project_id = _active_project_id(conn, project_slug)
            if project_id is None:
                raise ScopeError(NOT_IN_SCOPE)
            target_uuid = _agent_target(conn, project_id, target_key, holder, "create_request")
            if target_uuid is not None:
                try:
                    actor = cursor_actor(conn, project_id, holder)
                    _, code, created = create_request(
                        conn,
                        project_id=project_id,
                        actor=actor,
                        idempotency_key=idempotency_key,
                        target_key=target_key,
                        operation=operation,
                        resource_type=resource_type,
                        summary=summary,
                        configuration=configuration,
                        existing_item_id=item_uuid,
                    )
                    detail = get_request(conn, project_id, code)
                except HTTPException as exc:
                    raise _to_value_error(exc) from exc
        if target_uuid is None:  # the denial is committed above; unknown, inactive and hidden look the same
            raise ScopeError(NOT_IN_SCOPE)
        return {
            "code": code,
            "state": detail["state"],
            "origin": "cursor",
            "target_key": target_key,
            "created": created,
        }

    @mcp.tool()
    @tool_audit("get_aws_inventory")
    def get_aws_inventory(
        ctx: Context,  # type: ignore[type-arg]
        project_slug: str,
        target_key: str,
        resource_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """Read-only, sanitized AWS inventory for one target: names, identifiers, types, addresses and the three
        status fields (source, deployment, ownership). An item that is not verified says so; it is never shown as
        deployed. No attributes, account references or regions."""
        caller = authorize_project(ctx, project_slug)
        if engine is None:
            raise ValueError("Inventory needs the persistent store.")
        if resource_type is not None and resource_type not in RESOURCE_TYPES:
            raise ValueError("unknown resource type")
        with engine.begin() as conn:
            project_id = _active_project_id(conn, project_slug)
            if project_id is None:
                raise ScopeError(NOT_IN_SCOPE)
            target_uuid = _agent_target(conn, project_id, target_key, caller.agent_name or "mcp", "read")
            if target_uuid is not None:
                # Returned inside the block, so the transaction commits. Refusals below raise after the audit commit.
                return read_inventory_for_agent(conn, project_id, target_uuid, target_key, resource_type)
        raise ScopeError(NOT_IN_SCOPE)  # unknown, inactive and hidden targets: the same answer as an out-of-scope one

    @mcp.tool()
    @tool_audit("get_deployment_result")
    def get_deployment_result(ctx: Context, request_id: str) -> dict[str, str]:  # type: ignore[type-arg]
        """Deployment result for a request. Not configured yet: returns a clear error until Stage G."""
        caller = authenticate(ctx)
        actor = caller.agent_name or "mcp"
        if _agent_request_refused(queue, engine, request_id, actor, "read"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        queue.ensure_in_scope(request_id)
        _require_own(caller, None if caller.project_slug is None else _request_project(engine, request_id), None)
        return NotConfiguredDeploymentResult().read(request_id)

    @mcp.tool()
    @tool_audit("get_terraform_schema")
    def get_terraform_schema(ctx: Context, resource_type: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Form definition for an enabled AWS resource type: fields and required arguments.

        Read from the pinned provider schema. Read-only.
        """
        authenticate(ctx)
        try:
            return pinned_catalog().form(resource_type)
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc

    @mcp.tool()
    @tool_audit("update_request_status")
    def update_request_status(
        ctx: Context,  # type: ignore[type-arg]
        request_id: str,
        target_state: Literal["Pending", "Failed"],
    ) -> dict[str, Any]:
        """Release the request back to Pending, or mark it Failed. Either way the workspace is removed."""
        caller = authorize_request(ctx, request_id, "status")
        record = queue.update_status(request_id, held_token(caller, request_id), RequestState(target_state))
        held.pop(request_id, None)
        return _summary(record)

    @mcp.tool()
    @tool_audit("submit_code_diff")
    def submit_code_diff(ctx: Context, request_id: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Submit the changes made in the workspace. The platform reads the diff itself. Nothing is committed.

        outcome "accepted": the change is stored, your claim ends and full validation follows. It is not a pass.
        outcome "validation_failed": read the findings. While terminal is false you keep the claim until
        lease_expires_at: correct the files in the same workspace and submit again. The lease is not extended. When
        terminal is true the retry limit is reached and the request is Failed.
        """
        caller = authorize_request(ctx, request_id, "submit")
        try:
            queue.refuse_after_retry_limit(request_id)  # before the lease check: that lease was released at the limit
            record = queue.submit_code_diff(request_id, held_token(caller, request_id))
        except RetryLimitReached:
            held.pop(request_id, None)
            raise
        if record.lease is None:
            held.pop(request_id, None)
        if record.validation is not None:
            validation = outcome_response(record.id, record.validation, _max_attempts(queue))
        else:
            validation = _submit_feedback(engine, queue, record, _start_validation(validate, queue, record, engine))
        return {
            **_summary(record),
            "outcome": record.validation_outcome,
            "revision_sequence": record.revision_sequence,
            "lease_expires_at": None if record.lease is None else record.lease.expires_at.isoformat(),
            "validation": validation,
            "changed_files": list(record.changed_files),
            "diff_ref": record.diff_ref,
            "findings": validation["findings"],
            "retries_remaining": validation["retries_remaining"],
            "terminal": validation["terminal"],
            "next_action": validation["next_action"],
        }

    @mcp.tool()
    @tool_audit("get_project_stack_context")
    def get_project_stack_context(ctx: Context, project_slug: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Read-only (E.4): the project's targets with their stacks (source directory and branch) and the verified
        repository reference. No state, no account references, no ARNs. Restricted targets are left out."""
        authorize_project(ctx, project_slug)
        if engine is None:
            raise ValueError("Stack context needs the persistent store.")
        try:
            return cursor_context.project_stack_context(engine, project_slug)
        except cursor_context.ContextNotFound as exc:
            raise ScopeError(NOT_IN_SCOPE) from exc

    @mcp.tool()
    @tool_audit("get_request_stack_directory")
    def get_request_stack_directory(ctx: Context, request_id: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Read-only (E.4): the stack directory of a request you have claimed. Change only files under it."""
        caller = authorize_request(ctx, request_id, "read")
        queue.get_configuration(request_id, held_token(caller, request_id))  # the active lease is checked here
        if engine is None:
            raise ValueError("Stack context needs the persistent store.")
        try:
            found = cursor_context.request_stack(engine, request_id)
        except cursor_context.ContextNotFound as exc:
            raise ScopeError(NOT_IN_SCOPE) from exc
        binding = _binding(queue, request_id)
        # A request with no stack of its own is bound to its target's stack: report the folder the submit is held to.
        if found["stack_directory"] is None and binding is not None and binding["stack_dir"] != ".":
            found["stack_directory"] = binding["stack_dir"]
        return found

    return mcp


def _target_is_restricted(conn: Any, project_id: uuid.UUID, target_uuid: uuid.UUID) -> bool:
    return (
        conn.execute(
            select(target_memberships.c.id).where(target_memberships.c.target_id == target_uuid).limit(1)
        ).first()
        is not None
    )


def _agent_target(conn: Any, project_id: uuid.UUID, target_key: str, actor: str, permission: str) -> uuid.UUID | None:
    """The active target an agent may use, or None. Agents are never members, so a restricted target is hidden from
    them. Unknown, inactive and hidden targets return the same None and write the same access.denied row (M4 rule).
    The caller raises the refusal after the transaction commits, so the audit row is kept."""
    row = conn.execute(
        select(targets.c.id, targets.c.status).where(targets.c.project_id == project_id, targets.c.key == target_key)
    ).first()
    if row is None or row.status != "active" or _target_is_restricted(conn, project_id, uuid.UUID(str(row.id))):
        _audit_agent_denial(conn, project_id, actor, target_key, permission)
        return None
    return uuid.UUID(str(row.id))


def _agent_visible_request_codes(engine: Engine | None, codes: list[str]) -> set[str]:
    """Read-only M4 filter for a list: the codes whose project and target are active and whose target is not restricted.
    Without a database there is no target state to read, so the queue alone decides (same as _agent_request_refused)."""
    if engine is None:
        return set(codes)
    if not codes:
        return set()
    hidden_targets = select(target_memberships.c.target_id)
    with engine.connect() as conn:
        rows = conn.execute(
            select(requests.c.code)
            .select_from(
                requests.join(projects, projects.c.id == requests.c.project_id).join(
                    targets, targets.c.id == requests.c.target_id
                )
            )
            .where(
                requests.c.code.in_(codes),
                projects.c.status == "active",
                targets.c.status == "active",
                requests.c.target_id.not_in(hidden_targets),
            )
        ).scalars()
        return set(rows)


def _active_project_id(conn: Any, project_slug: str) -> uuid.UUID | None:
    """An active project's id. An archived project is answered like an unknown one (the same None)."""
    found = conn.execute(
        select(projects.c.id).where(projects.c.slug == project_slug, projects.c.status == "active")
    ).scalar_one_or_none()
    return None if found is None else uuid.UUID(str(found))


def _binding(queue: RequestQueue, request_id: str) -> dict[str, str | None] | None:
    """The workspace binding of the last claim (E03): base, stack directory and diff reference."""
    try:
        return queue._workspaces.binding(request_id)  # noqa: SLF001 - no public getter on the queue yet
    except WorkspaceError:
        return None


def _start_validation(
    validate: Callable[[ValidationInput], object] | None,
    queue: RequestQueue,
    record: RequestRecord,
    engine: Engine | None,
) -> str:
    """Hand a stored submission to validation. "queued" or "not_run"; never a pass. The submit stands either way.
    F10-3: runs on one project, target and stack go one after the other. Other stacks are not held up."""
    workspaces = queue._workspaces  # noqa: SLF001 - no public getter yet
    binding = _binding(queue, record.id)
    # The request's own bound source is the one to validate against. The configured SBE_SOURCE_REPO is a fallback
    # for the legacy single-source setup only, and is not a git repository in the named-source setup.
    source = str(binding["source"]) if binding is not None and binding.get("source") else ""
    if validate is None or binding is None or not source or not record.diff_ref or not record.diff_sha256:
        return "not_run"
    try:
        request = ValidationInput(
            request_id=record.id,
            source_repo=Path(source),
            base_branch=str(binding["base_branch"]),
            feature_branch=binding.get("feature_branch"),
            base_sha=str(binding["base_sha"]),
            patch=workspaces.verified_diff(record.id, record.diff_sha256),  # E03: the bound, hashed bytes only
            diff_sha256=record.diff_sha256,
            stack_dir=binding["stack_dir"] or ".",
        )
    except Exception as exc:  # the diff is already stored: a handoff failure is "not_run", not a failed submit
        logger.warning("validation of %s was not started: %s", record.id, type(exc).__name__)
        return "not_run"

    def run() -> None:
        try:
            # Without a database there is one process and no stored run to protect.
            with nullcontext() if engine is None else stack_run_lock(engine, request.request_id, request.stack_dir):
                validate(request)
        except RunBusy:
            logger.warning("validation of %s did not start: its stack stayed busy", request.request_id)
            if engine is not None:  # recorded, so the wait does not end in silence; it uses no attempt
                PostgresLifecycleStore(engine).record(
                    request.request_id, unavailable_outcome(request, _max_attempts(queue))
                )
        except Exception as exc:  # the type only: the text may hold paths or source
            logger.warning("validation of %s stopped: %s", request.request_id, type(exc).__name__)

    threading.Thread(target=run, name=f"validate-{record.id}", daemon=True).start()
    return "queued"


def retry_validated_promotions(
    queue: RequestQueue,
    validate: Callable[[ValidationInput], object] | None,
    engine: Engine | None,
) -> int:
    """Startup recovery for F05: a request that is Validated but has no local commit (its promotion was refused,
    for example the fixture clone failed) runs the same validation callable again. That callable reuses the stored
    pass and, when the req/<code> branch already exists, the existing commit, so no second branch or run is made.
    Returns how many were handed to validation. Each hand-off is a background thread, as on submit."""
    if validate is None or engine is None:
        return 0
    handed = 0
    for record in queue._store.list_all():  # noqa: SLF001 - the store is the one the queue already uses for recovery
        if record.state is not RequestState.VALIDATED:
            continue
        if _start_validation(validate, queue, record, engine) == "queued":
            handed += 1
    return handed


def _max_attempts(queue: RequestQueue) -> int:
    return int(getattr(queue, "_max_attempts", 3))


def _failed_attempts(engine: Engine | None, request_id: str) -> int:
    if engine is None:
        return 0
    with engine.connect() as conn:
        request_uuid = conn.execute(select(requests.c.id).where(requests.c.code == request_id)).scalar_one_or_none()
        if request_uuid is None:
            return 0
        return int(
            conn.execute(
                select(func.count())
                .select_from(validation_results)
                .where(validation_results.c.request_id == request_uuid, validation_results.c.status == "failed")
            ).scalar_one()
        )


def _stored_feedback(
    engine: Engine | None, request_id: str, diff_sha256: str, max_attempts: int
) -> dict[str, Any] | None:
    """The newest stored result for this diff, in the dashboard feedback shape. None when validation has no result."""
    if engine is None or not diff_sha256:
        return None
    with engine.connect() as conn:
        request_uuid = conn.execute(select(requests.c.id).where(requests.c.code == request_id)).scalar_one_or_none()
        if request_uuid is None:
            return None
        failed = int(
            conn.execute(
                select(func.count())
                .select_from(validation_results)
                .where(validation_results.c.request_id == request_uuid, validation_results.c.status == "failed")
            ).scalar_one()
        )
        row = conn.execute(
            select(
                validation_results.c.status,
                validation_results.c.mode,
                validation_results.c.base_sha,
                validation_results.c.diff_sha256,
                validation_results.c.errors,
            )
            .where(
                validation_results.c.request_id == request_uuid,
                validation_results.c.diff_sha256 == diff_sha256,
            )
            .order_by(validation_results.c.created_at.desc())
            .limit(1)
        ).first()
    if row is None:
        return None
    return feedback_response(
        request_id,
        status=row.status,
        attempt=failed if row.status == "failed" else failed + 1,
        max_attempts=max_attempts,
        findings=row.errors,
        diff_sha256=row.diff_sha256,
        base_sha=row.base_sha,
        mode=row.mode,
    )


def _submit_feedback(engine: Engine | None, queue: RequestQueue, record: RequestRecord, handoff: str) -> dict[str, Any]:
    """Unified F04 payload: stored result when present, otherwise queued/not_run with the same keys."""
    max_attempts = _max_attempts(queue)
    stored = _stored_feedback(engine, record.id, record.diff_sha256 or "", max_attempts)
    if stored is not None:
        return stored
    binding = _binding(queue, record.id)
    failed = _failed_attempts(engine, record.id)
    return pending_response(
        record.id,
        status=handoff if handoff in ("queued", "not_run") else "not_run",
        attempt=failed + 1,
        max_attempts=max_attempts,
        failed_attempts=failed,
        diff_sha256=record.diff_sha256 or "",
        base_sha="" if binding is None else str(binding.get("base_sha") or ""),
    )


def _request_project(engine: Engine | None, request_id: str) -> str | None:
    if engine is None:
        return None
    with engine.connect() as conn:
        found: str | None = conn.execute(
            select(projects.c.slug)
            .select_from(requests.join(projects, projects.c.id == requests.c.project_id))
            .where(requests.c.code == request_id)
        ).scalar_one_or_none()
    return found


def _in_queue_scope(queue: RequestQueue, request_id: str) -> bool:
    try:
        queue.ensure_in_scope(request_id)
    except ScopeError:
        return False
    return True


def _agent_request_refused(
    queue: RequestQueue, engine: Engine | None, request_id: str, actor: str, permission: str
) -> bool:
    """The M4 rule for a request identifier, the same as _agent_target for a target. The request is refused when it is
    unknown, when its project or its target is not active, or when its target is restricted (hidden from agents). All
    of them give the same refusal and the same access.denied row, committed here; the caller raises after this returns.
    A visible request is not refused. Without a database there is no target state to check: the queue decides."""
    if engine is None:
        return False
    actor_id = actor if HOLDER_PATTERN.fullmatch(actor) else "mcp"
    with engine.begin() as conn:
        row = conn.execute(
            select(
                requests.c.project_id,
                requests.c.target_id,
                projects.c.status.label("project_status"),
                targets.c.status.label("target_status"),
            )
            .select_from(
                requests.join(projects, projects.c.id == requests.c.project_id).join(
                    targets, targets.c.id == requests.c.target_id
                )
            )
            .where(requests.c.code == request_id)
        ).first()
        project_id: uuid.UUID | None = None
        if row is None:  # not in the database: refused unless the queue's own store still knows it
            refused = not _in_queue_scope(queue, request_id)
        else:
            refused = (
                row.project_status != "active"
                or row.target_status != "active"
                or _target_is_restricted(conn, row.project_id, uuid.UUID(str(row.target_id)))
            )
            project_id = uuid.UUID(str(row.project_id))
        if refused:
            _audit_agent_denial(conn, project_id, actor_id, request_id, permission, target_type="request")
        return refused


def _audit_agent_denial(
    conn: Any,
    project_id: uuid.UUID | None,
    holder: str,
    target_key: str,
    permission: str,
    target_type: str = "target",
) -> None:
    audit_record(
        conn,
        project_id=project_id,
        actor_type="agent",
        actor_id=holder,
        action="access.denied",
        outcome="denied",
        target_type=target_type,
        # audit_events.target_id is 128 characters. A longer key from an agent is cut, not refused with a DB error.
        target_id=target_key[:128],
        detail={"permission": permission, "role": "agent"},
    )


class BearerTokenGate:
    """Pure ASGI wrapper: only `Authorization: Bearer <SBE_MCP_TOKEN>` reaches the MCP app.

    Only HTTP requests are served. A websocket is closed before it is accepted, and any other client scope is
    dropped, so no connection type can skip the token check (M7). The lifespan scope is the server's own startup
    and shutdown signal, not a client connection, so it is passed through unchanged."""

    def __init__(self, app: ASGIApp, expected_token: str | None) -> None:
        self._app = app
        self._expected = expected_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope["type"]
        if scope_type == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope_type == "websocket":
            await send({"type": "websocket.close", "code": 1008})  # policy violation: the endpoint has no socket
            return
        if scope_type != "http":  # any other client scope has no token rule: refused as unauthenticated
            await _send_401(send)
            return
        expected = self._expected
        if not expected or not _bearer_matches(scope, expected):
            await _send_401(send)
            return
        await self._app(scope, receive, send)


def _bearer_matches(scope: Scope, expected: str) -> bool:
    auth = b""
    for name, value in scope.get("headers", []):
        if name.lower() == b"authorization":
            auth = value
            break
    presented = auth.decode("latin-1")
    prefix = "Bearer "
    if not presented.startswith(prefix):
        return False
    return hmac.compare_digest(presented[len(prefix) :].encode("utf-8"), expected.encode("utf-8"))


async def _send_401(send: Send) -> None:
    body = b'{"error":"unauthorized"}'
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def mcp_lifespan(mcp: FastMCP) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Starlette does not run a mounted app's lifespan, so the MCP session manager is started here."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    return lifespan


def mount_mcp(app: FastAPI, mcp: FastMCP, token: str | None) -> None:
    """Mount the MCP endpoint at /mcp/ behind the bearer-token gate. `token` comes from SBE_MCP_TOKEN (settings)."""
    app.mount(MCP_MOUNT_PATH, BearerTokenGate(mcp.streamable_http_app(), token or None))
