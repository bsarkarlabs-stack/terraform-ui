"""The platform's one MCP server, `sbe-infrastructure` (architecture section 6).

The tools only call the RequestQueue service and the persistent services, which hold every rule.
- Project scope: every tool that touches a project or request checks the agent's allowed projects first
  (SBE_MCP_PROJECTS). A request outside scope and an unknown id give the same message.
- Audit: a refused call is written to the activity file, and, when a database is configured, to audit_events.
- Stateless and bearer-protected. The lease token is the only proof of a claim, and it is never logged.

Fail closed: if SBE_MCP_TOKEN is not set, every request to the MCP endpoint gets 401.
Actual Cursor connection and enrollment are configured in Stage E. The tools here are tested through the MCP
tool interface itself, not through a live Cursor.
"""

from __future__ import annotations

import functools
import hmac
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import Engine, select

from app.db.inventory import RESOURCE_TYPES
from app.db.schema import projects, requests, target_memberships, targets
from app.domain.agent_source import DEFAULT_SOURCE, SOURCE_HEADER, mcp_source
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.integrations.interfaces import (
    NotConfiguredDeploymentResult,
    NotConfiguredError,
)
from app.registry.catalog import CatalogError, pinned_catalog
from app.services import cursor_context
from app.services.activity import ActivityLog
from app.services.agent_enrollment import EnrollmentError, record_refusal, register_session
from app.services.audit import record as audit_record
from app.services.inventory import read_inventory_for_agent
from app.services.mcp_arg_guard import SessionCredentialInArgsError, refuse_session_credential_in_args
from app.services.project_context import ProjectNotFound, project_context
from app.services.request_queue import HOLDER_PATTERN, NOT_IN_SCOPE, RequestQueue, ScopeError
from app.services.requests_db import create_request, cursor_actor, get_request
from app.services.workspace import WorkspaceError
from app.store.requests import RequestRecord

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

SERVER_NAME = "sbe-infrastructure"
MCP_MOUNT_PATH = "/mcp"
IDEMPOTENCY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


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
    if isinstance(exc, NotConfiguredError):
        return "not_configured"
    if isinstance(exc, WorkspaceError):
        return "workspace"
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


def _declared_source(ctx: Context | None) -> str:  # type: ignore[type-arg]
    """The source the MCP client declared in its HTTP header. No HTTP request (in-process calls): the default."""
    if ctx is None:
        return DEFAULT_SOURCE
    try:
        request = ctx.request_context.request
    except ValueError:  # no request context outside an MCP call
        return DEFAULT_SOURCE
    headers = getattr(request, "headers", None)
    if headers is None:
        return DEFAULT_SOURCE
    return mcp_source(headers.get(SOURCE_HEADER))


def _to_value_error(exc: HTTPException) -> ValueError:
    """Validation raised by the shared request service becomes a plain refusal for the agent."""
    return ValueError(str(exc.detail))


def build_mcp(
    queue: RequestQueue,
    activity: ActivityLog,
    engine: Engine | None = None,
    session_ttl: timedelta = timedelta(hours=12),
) -> FastMCP:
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

    @mcp.tool()
    def server_status() -> dict[str, str]:
        """Read-only check that the platform MCP server is reachable. Returns no project or AWS data."""
        return {"server": SERVER_NAME, "status": "ok"}

    @mcp.tool()
    @tool_audit("register_agent")
    def register_agent(project_slug: str, agent_name: str, enrollment_code: str) -> dict[str, Any]:
        """Register this agent in one project with an enrollment code from the dashboard (single use, 24 hours).

        The shared MCP token is checked on the HTTP request before any tool runs. Without a valid code for this
        project no session is created. The session expires after SBE_AGENT_SESSION_HOURS.
        """
        require_project(project_slug)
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
                    now=datetime.now(UTC),
                    session_ttl=session_ttl,
                )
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
    def list_pending_requests() -> list[dict[str, Any]]:
        """List requests in this agent's projects that can be claimed now. Ids and summaries only."""
        return [_summary(record) for record in queue.list_pending()]

    @mcp.tool()
    @tool_audit("claim_request")
    # Bare Context: FastMCP injects the context only when the annotation is a plain class (not Context[...]).
    def claim_request(ctx: Context, request_id: str, holder: str) -> dict[str, Any]:  # type: ignore[type-arg]
        """Claim a request. Returns lease_token (shown once: keep it), the workspace folder name and the lease expiry.

        A claim that is not renewed before it expires goes back to Pending and its workspace is removed.
        A request can be claimed only a limited number of times, then it is Failed.
        """
        if _agent_request_refused(queue, engine, request_id, holder, "claim"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record, token = queue.claim(request_id, holder, source=_declared_source(ctx))
        if record.lease is None:  # claim() always sets the lease; this keeps the type honest
            raise RuntimeError("Claim did not produce a lease.")
        return {
            **_summary(record),
            "lease_token": token,
            "lease_expires_at": record.lease.expires_at.isoformat(),
            "workspace": record.workspace,
        }

    @mcp.tool()
    @tool_audit("get_request_configuration")
    def get_request_configuration(request_id: str, lease_token: str) -> dict[str, Any]:
        """Return the request's configuration (form values only). Needs the active lease token."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "read"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record = queue.get_configuration(request_id, lease_token)
        return {"request_id": record.id, "target_id": record.target_id, "configuration": record.configuration}

    @mcp.tool()
    @tool_audit("heartbeat")
    def heartbeat(request_id: str, lease_token: str) -> dict[str, Any]:
        """Tell the platform this agent is still working on the claimed request. It does not extend the lease.

        Call it while you work. An idle IDE does not send heartbeats by itself.
        """
        if _agent_request_refused(queue, engine, request_id, "mcp", "heartbeat"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record = queue.heartbeat(request_id, lease_token)
        expires = record.lease.expires_at.isoformat() if record.lease is not None else None
        return {**_summary(record), "lease_expires_at": expires}

    @mcp.tool()
    @tool_audit("report_progress")
    def report_progress(request_id: str, lease_token: str, message: str, percent: int | None = None) -> dict[str, Any]:
        """Report a short progress line (1 to 200 characters) shown on the dashboard. Never paste code or secrets."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "progress"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record = queue.report_progress(request_id, lease_token, message, percent)
        return {**_summary(record), "recorded": True}

    @mcp.tool()
    @tool_audit("get_project_context")
    def get_project_context(project_slug: str) -> dict[str, Any]:
        """Read-only: the project's active targets (restricted ones marked) and the enabled resource types."""
        require_project(project_slug)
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
                actor_id="mcp",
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
        require_project(project_slug)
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
    def get_aws_inventory(project_slug: str, target_key: str, resource_type: str | None = None) -> list[dict[str, Any]]:
        """Read-only, sanitized AWS inventory for one target: names, identifiers, types, addresses and the three
        status fields (source, deployment, ownership). An item that is not verified says so; it is never shown as
        deployed. No attributes, account references or regions."""
        require_project(project_slug)
        if engine is None:
            raise ValueError("Inventory needs the persistent store.")
        if resource_type is not None and resource_type not in RESOURCE_TYPES:
            raise ValueError("unknown resource type")
        with engine.begin() as conn:
            project_id = _active_project_id(conn, project_slug)
            if project_id is None:
                raise ScopeError(NOT_IN_SCOPE)
            target_uuid = _agent_target(conn, project_id, target_key, "mcp", "read")
            if target_uuid is not None:
                # Returned inside the block, so the transaction commits. Refusals below raise after the audit commit.
                return read_inventory_for_agent(conn, project_id, target_uuid, target_key, resource_type)
        raise ScopeError(NOT_IN_SCOPE)  # unknown, inactive and hidden targets: the same answer as an out-of-scope one

    @mcp.tool()
    @tool_audit("get_deployment_result")
    def get_deployment_result(request_id: str) -> dict[str, str]:
        """Deployment result for a request. Not configured yet: returns a clear error until Stage G."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "read"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        queue.ensure_in_scope(request_id)
        return NotConfiguredDeploymentResult().read(request_id)

    @mcp.tool()
    @tool_audit("get_terraform_schema")
    def get_terraform_schema(resource_type: str) -> dict[str, Any]:
        """Form definition for an enabled AWS resource type: fields and required arguments.

        Read from the pinned provider schema. Read-only.
        """
        try:
            return pinned_catalog().form(resource_type)
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc

    @mcp.tool()
    @tool_audit("update_request_status")
    def update_request_status(
        request_id: str,
        lease_token: str,
        target_state: Literal["Pending", "Failed"],
    ) -> dict[str, Any]:
        """Release the request back to Pending, or mark it Failed. Either way the workspace is removed."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "status"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record = queue.update_status(request_id, lease_token, RequestState(target_state))
        return _summary(record)

    @mcp.tool()
    @tool_audit("submit_code_diff")
    def submit_code_diff(request_id: str, lease_token: str) -> dict[str, Any]:
        """Submit the changes made in the workspace. The platform reads the diff itself. Nothing is committed."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "submit"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        record = queue.submit_code_diff(request_id, lease_token)
        return {
            **_summary(record),
            "changed_files": list(record.changed_files),
            "diff_ref": record.diff_ref,
        }

    @mcp.tool()
    @tool_audit("get_project_stack_context")
    def get_project_stack_context(project_slug: str) -> dict[str, Any]:
        """Read-only (E.4): the project's targets with their stacks (source directory and branch) and the verified
        repository reference. No state, no account references, no ARNs. Restricted targets are left out."""
        require_project(project_slug)
        if engine is None:
            raise ValueError("Stack context needs the persistent store.")
        try:
            return cursor_context.project_stack_context(engine, project_slug)
        except cursor_context.ContextNotFound as exc:
            raise ScopeError(NOT_IN_SCOPE) from exc

    @mcp.tool()
    @tool_audit("get_request_stack_directory")
    def get_request_stack_directory(request_id: str, lease_token: str) -> dict[str, Any]:
        """Read-only (E.4): the stack directory of a request you have claimed. Change only files under it."""
        if _agent_request_refused(queue, engine, request_id, "mcp", "read"):
            raise ScopeError(NOT_IN_SCOPE)  # the denial is committed above; unknown, inactive and hidden look the same
        queue.get_configuration(request_id, lease_token)  # scope and active lease are checked here
        if engine is None:
            raise ValueError("Stack context needs the persistent store.")
        try:
            return cursor_context.request_stack(engine, request_id)
        except cursor_context.ContextNotFound as exc:
            raise ScopeError(NOT_IN_SCOPE) from exc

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


def _active_project_id(conn: Any, project_slug: str) -> uuid.UUID | None:
    """An active project's id. An archived project is answered like an unknown one (the same None)."""
    found = conn.execute(
        select(projects.c.id).where(projects.c.slug == project_slug, projects.c.status == "active")
    ).scalar_one_or_none()
    return None if found is None else uuid.UUID(str(found))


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
