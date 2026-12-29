"""M7 (SECURITY): BearerTokenGate must not pass non-http scopes to the MCP app without a bearer token.

Before the fix, `BearerTokenGate.__call__` forwarded every scope whose type is not "http" straight to the inner app
(app/mcp_server.py, the `if scope["type"] != "http"` branch). A websocket scope therefore reached the MCP app with no
token check. These tests call the gate directly with a fake inner app and hand-built ASGI scopes: no network, no
database, no real credential.

Decision for the lifespan scope (test 2): lifespan is passed through to the inner app without a token. The code
already intends this: a lifespan scope carries no client request, no headers and no data, and the inner app needs it
for its own startup and shutdown. The gate's token rule is about client requests (http and websocket), so lifespan is
the one non-request scope that is allowed through. Every other non-http scope, including websocket and any unknown
type, must be refused like an unauthenticated request.

Expected on main: test_websocket_without_token_is_refused FAILS (the bug). The other tests pass on main.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.mcp_server import BearerTokenGate

# Made-up values for the tests only. They are not real credentials.
TEST_TOKEN = "m7-test-token-not-a-secret"  # noqa: S105 - test fixture, not a real token
WRONG_TOKEN = "m7-wrong-token-not-a-secret"  # noqa: S105 - test fixture, not a real token


class RecordingApp:
    """Fake inner ASGI app. Records each scope it is called with and answers an http scope with 200."""

    def __init__(self) -> None:
        self.scopes: list[dict[str, Any]] = []

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        self.scopes.append(scope)
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})


def _receive_for(message: dict[str, Any]) -> Any:
    async def receive() -> dict[str, Any]:
        return message

    return receive


def _send_recorder() -> tuple[list[dict[str, Any]], Any]:
    sent: list[dict[str, Any]] = []

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    return sent, send


def _bearer_header(token: str) -> tuple[bytes, bytes]:
    return (b"authorization", f"Bearer {token}".encode())


def _http_scope(headers: list[tuple[bytes, bytes]]) -> dict[str, Any]:
    return {
        "type": "http",
        "method": "POST",
        "path": "/mcp/",
        "headers": headers,
        "query_string": b"",
    }


def _websocket_scope(headers: list[tuple[bytes, bytes]]) -> dict[str, Any]:
    return {
        "type": "websocket",
        "path": "/mcp/",
        "headers": headers,
        "query_string": b"",
    }


def _run_gate(scope: dict[str, Any], expected_token: str | None) -> tuple[RecordingApp, list[dict[str, Any]]]:
    inner = RecordingApp()
    gate = BearerTokenGate(inner, expected_token)
    sent, send = _send_recorder()
    first_message = {"type": "websocket.connect"} if scope["type"] == "websocket" else {"type": "http.request"}
    asyncio.run(gate(scope, _receive_for(first_message), send))
    return inner, sent


def test_websocket_without_token_is_refused() -> None:
    """Test 1. A websocket scope with no bearer token must not reach the inner app.

    The gate must refuse it: it sends either websocket.close, or an HTTP 401/403 response for the handshake.
    It must never send websocket.accept.
    """
    inner, sent = _run_gate(_websocket_scope(headers=[]), expected_token=TEST_TOKEN)

    assert inner.scopes == [], "websocket scope without a token reached the MCP app"
    assert sent, "the gate must answer a refused websocket"
    assert not any(message["type"] == "websocket.accept" for message in sent)
    first = sent[0]
    refused_by_close = first["type"] == "websocket.close"
    refused_by_http = first["type"] == "websocket.http.response.start" and first.get("status") in (401, 403)
    assert refused_by_close or refused_by_http, f"unexpected refusal message: {first['type']}"


def test_websocket_with_wrong_token_is_refused() -> None:
    """A websocket scope with a wrong bearer token is refused in the same way as one with no token."""
    inner, sent = _run_gate(
        _websocket_scope(headers=[_bearer_header(WRONG_TOKEN)]),
        expected_token=TEST_TOKEN,
    )

    assert inner.scopes == [], "websocket scope with a wrong token reached the MCP app"
    assert sent, "the gate must answer a refused websocket"
    assert not any(message["type"] == "websocket.accept" for message in sent)


def test_unknown_non_http_scope_type_is_refused() -> None:
    """Any non-http scope type other than lifespan is refused without a token, not passed through.

    An unknown scope type has no defined token rule, so the gate treats it as a client request and refuses it.
    """
    inner = RecordingApp()
    gate = BearerTokenGate(inner, TEST_TOKEN)
    sent, send = _send_recorder()
    scope = {"type": "some-future-scope", "headers": []}

    asyncio.run(gate(scope, _receive_for({"type": "x"}), send))

    assert inner.scopes == [], "unknown scope type without a token reached the MCP app"
    assert sent, "the gate must answer a refused scope"


def test_lifespan_scope_is_passed_through_without_token() -> None:
    """Test 2. Lifespan is passed through to the inner app without a bearer token (the chosen behaviour).

    A lifespan scope has no client request, no headers and no client data. The inner app needs it for startup and
    shutdown, so the gate forwards it unchanged. The gate sends nothing itself: the inner app owns the lifespan
    messages.
    """
    scope = {"type": "lifespan", "state": {}}
    inner, sent = _run_gate(scope, expected_token=TEST_TOKEN)

    assert inner.scopes == [scope], "lifespan scope must reach the inner app"
    assert sent == [], "the gate must not answer a lifespan scope itself"


def test_http_with_valid_token_reaches_inner_app() -> None:
    """Test 3. Guard against over-blocking: an http scope with the right bearer token reaches the inner app."""
    scope = _http_scope(headers=[_bearer_header(TEST_TOKEN)])
    inner, sent = _run_gate(scope, expected_token=TEST_TOKEN)

    assert inner.scopes == [scope], "authorised http request did not reach the MCP app"
    assert not any(message.get("status") == 401 for message in sent)
    assert any(message.get("status") == 200 for message in sent), "inner app response was not forwarded"


def test_http_without_token_is_refused() -> None:
    """Test 4. An http scope with no bearer token is refused with 401 and never reaches the inner app."""
    inner, sent = _run_gate(_http_scope(headers=[]), expected_token=TEST_TOKEN)

    assert inner.scopes == [], "http request without a token reached the MCP app"
    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 401
