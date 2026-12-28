"""The platform's one MCP server, `sbe-infrastructure` (architecture section 6).

Step 3 of the test loop: the endpoint, the bearer-token gate and one read-only check tool.
Real tools (claim, configuration, inventory, diff, status) come in step 4.

Fail closed: if SBE_MCP_TOKEN is not set, every request to the MCP endpoint gets 401.
"""

from __future__ import annotations

import hmac
import os
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

SERVER_NAME = "sbe-infrastructure"
MCP_MOUNT_PATH = "/mcp"
TOKEN_ENV = "SBE_MCP_TOKEN"  # noqa: S105 - name of the env variable, not a secret


def build_mcp() -> FastMCP:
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


def mount_mcp(app: FastAPI, mcp: FastMCP) -> None:
    """Mount the MCP endpoint at /mcp/ behind the bearer-token gate. The token comes from the environment only."""
    token = os.environ.get(TOKEN_ENV) or None
    app.mount(MCP_MOUNT_PATH, BearerTokenGate(mcp.streamable_http_app(), token))
