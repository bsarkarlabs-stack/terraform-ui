"""M7: the bearer gate serves HTTP only. A websocket is closed before it is accepted, and any other client scope is
dropped, so no connection type reaches the MCP app without the token. The lifespan scope is the server's own signal
and is passed through unchanged. A whitespace-only SBE_MCP_TOKEN is no token, so every call is 401 (fail closed).
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.mcp_server import BearerTokenGate
from tests.contract.test_mcp_endpoint import INITIALIZE, LOCAL_BASE, MCP_HEADERS, MCP_URL, TOKEN, _post

AUTH = [(b"authorization", f"Bearer {TOKEN}".encode())]


class _Spy:
    """A stand-in MCP app that records every scope it is given."""

    def __init__(self) -> None:
        self.scopes: list[str] = []

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        self.scopes.append(scope["type"])


async def _receive() -> dict[str, Any]:
    return {"type": "websocket.connect"}


def _run(gate: BearerTokenGate, scope: dict[str, Any]) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    asyncio.run(gate(scope, _receive, send))
    return sent


def test_a_websocket_with_the_token_is_closed_and_never_reaches_the_app() -> None:
    spy = _Spy()
    sent = _run(BearerTokenGate(spy, TOKEN), {"type": "websocket", "path": MCP_URL, "headers": AUTH})
    assert spy.scopes == []
    assert sent == [{"type": "websocket.close", "code": 1008}]


def test_a_websocket_without_the_token_is_closed_too() -> None:
    spy = _Spy()
    sent = _run(BearerTokenGate(spy, TOKEN), {"type": "websocket", "path": MCP_URL, "headers": []})
    assert spy.scopes == []
    assert sent == [{"type": "websocket.close", "code": 1008}]


def test_an_unknown_scope_type_is_refused_without_reaching_the_app() -> None:
    spy = _Spy()
    sent = _run(BearerTokenGate(spy, TOKEN), {"type": "custom-transport", "headers": AUTH})
    assert spy.scopes == []
    assert sent[0]["status"] == 401


def test_the_lifespan_scope_is_passed_through_unchanged() -> None:
    spy = _Spy()
    _run(BearerTokenGate(spy, TOKEN), {"type": "lifespan"})
    assert spy.scopes == ["lifespan"]


def test_an_http_request_still_needs_the_token() -> None:
    spy = _Spy()
    sent = _run(BearerTokenGate(spy, TOKEN), {"type": "http", "headers": []})
    assert spy.scopes == []
    assert sent[0]["status"] == 401


def test_an_http_request_with_the_token_reaches_the_app() -> None:
    spy = _Spy()
    _run(BearerTokenGate(spy, TOKEN), {"type": "http", "headers": AUTH})
    assert spy.scopes == ["http"]


def test_a_websocket_to_the_endpoint_is_refused_over_the_real_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", TOKEN)
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        with pytest.raises(WebSocketDisconnect) as caught:
            with client.websocket_connect(MCP_URL, headers={"Authorization": f"Bearer {TOKEN}"}):
                pass
    assert caught.value.code == 1008


@pytest.mark.parametrize("raw", ["   ", "\t", ""])
def test_a_blank_token_fails_closed_on_every_call(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", raw)
    with TestClient(create_app(), base_url=LOCAL_BASE) as client:
        assert _post(client, INITIALIZE, raw).status_code == 401
        assert _post(client, INITIALIZE, TOKEN).status_code == 401
        assert client.post(MCP_URL, json=INITIALIZE, headers=MCP_HEADERS).status_code == 401
