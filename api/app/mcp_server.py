"""The platform's one MCP server, `sbe-infrastructure` (architecture section 6).

Step 4 of the test loop: the first tools (list, claim, configuration, submit diff, status).
The tools only call the RequestQueue service, which holds every rule. Inventory, schema and
deployment-result tools come later (they need the AWS inventory and the provider schema).

Fail closed: if SBE_MCP_TOKEN is not set, every request to the MCP endpoint gets 401.
"""

from __future__ import annotations

import functools
import hmac
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app.domain.request_state import RequestState
from app.registry.catalog import CatalogError, pinned_catalog
from app.services.activity import ActivityLog
from app.services.request_queue import RequestQueue
from app.store.requests import RequestRecord

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

SERVER_NAME = "sbe-infrastructure"
MCP_MOUNT_PATH = "/mcp"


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


def _audited(tool: str, activity: ActivityLog) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Write one activity line per call: ok or refused. The original error text is safe by design."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> Any:
            request_id = kwargs.get("request_id") or kwargs.get("resource_type")
            holder = kwargs.get("holder")
            try:
                result = fn(*args, **kwargs)
            except Exception as exc:
                activity.record(tool, request_id, holder, "refused", str(exc))
                raise
            activity.record(tool, request_id, holder, "ok", _brief(result))
            return result

        return inner

    return wrap


def build_mcp(queue: RequestQueue, activity: ActivityLog) -> FastMCP:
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

    @mcp.tool()
    def server_status() -> dict[str, str]:
        """Read-only check that the platform MCP server is reachable. Returns no project or AWS data."""
        return {"server": SERVER_NAME, "status": "ok"}

    @mcp.tool()
    @_audited("list_pending_requests", activity)
    def list_pending_requests() -> list[dict[str, Any]]:
        """List requests in this agent's projects that can be claimed now. Ids and summaries only."""
        return [_summary(record) for record in queue.list_pending()]

    @mcp.tool()
    @_audited("claim_request", activity)
    def claim_request(request_id: str, holder: str) -> dict[str, Any]:
        """Claim a request. Returns lease_token (shown once: keep it), the workspace folder name and the lease expiry.

        A claim that is not renewed before it expires goes back to Pending and its workspace is removed.
        """
        record, token = queue.claim(request_id, holder)
        if record.lease is None:  # claim() always sets the lease; this keeps the type honest
            raise RuntimeError("Claim did not produce a lease.")
        return {
            **_summary(record),
            "lease_token": token,
            "lease_expires_at": record.lease.expires_at.isoformat(),
            "workspace": record.workspace,
        }

    @mcp.tool()
    @_audited("get_request_configuration", activity)
    def get_request_configuration(request_id: str, lease_token: str) -> dict[str, Any]:
        """Return the request's configuration (form values only). Needs the active lease token."""
        record = queue.get_configuration(request_id, lease_token)
        return {"request_id": record.id, "target_id": record.target_id, "configuration": record.configuration}

    @mcp.tool()
    @_audited("submit_code_diff", activity)
    def submit_code_diff(request_id: str, lease_token: str) -> dict[str, Any]:
        """Submit the changes made in the workspace. The platform reads the diff itself. Nothing is committed."""
        record = queue.submit_code_diff(request_id, lease_token)
        return {
            **_summary(record),
            "changed_files": list(record.changed_files),
            "diff_ref": record.diff_ref,
        }

    @mcp.tool()
    @_audited("get_terraform_schema", activity)
    def get_terraform_schema(resource_type: str) -> dict[str, Any]:
        """Form definition for an enabled AWS resource type: fields and required arguments.

        Read from the pinned provider schema. Read-only.
        """
        try:
            return pinned_catalog().form(resource_type)
        except CatalogError as exc:
            raise ValueError(str(exc)) from exc

    @mcp.tool()
    @_audited("update_request_status", activity)
    def update_request_status(
        request_id: str,
        lease_token: str,
        target_state: Literal["Pending", "Failed"],
    ) -> dict[str, Any]:
        """Release the request back to Pending, or mark it Failed. Either way the workspace is removed."""
        record = queue.update_status(request_id, lease_token, RequestState(target_state))
        return _summary(record)

    return mcp


class BearerTokenGate:
    """Pure ASGI wrapper: only `Authorization: Bearer <SBE_MCP_TOKEN>` reaches the MCP app."""

    def __init__(self, app: ASGIApp, expected_token: str | None) -> None:
        self._app = app
        self._expected = expected_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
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
