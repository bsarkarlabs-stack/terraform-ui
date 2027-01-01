"""The simulated agent registers with the session credential the server issued at enrollment (TEST-ONLY client).

Regression: the client used to present a credential it made itself, so the audit refused registration with
credential_mismatch (HTTP 409). The server stores only a digest and returns the credential once, at enrollment.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.e2e import client as e2e_client


class _FakeResponse:
    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        self.status_code = status_code
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body


class _FakeApi:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response

    def create_enrollment(self) -> _FakeResponse:
        return self._response

    def close(self) -> None:
        return None


def test_registration_presents_the_server_issued_session_credential(monkeypatch: pytest.MonkeyPatch) -> None:
    issued = "server-issued-credential-value"
    monkeypatch.setattr(
        e2e_client,
        "ApiClient",
        lambda *a, **k: _FakeApi(_FakeResponse(201, {"code": "enroll-code-1", "session_credential": issued})),
    )
    agent = e2e_client.SimulatedAgent(holder="agent-under-test")
    assert agent.credential != issued

    seen: dict[str, Any] = {}

    def fake_call(name: str, **arguments: Any) -> None:
        seen["name"] = name
        seen["arguments"] = arguments
        seen["credential_at_call"] = agent.credential

    monkeypatch.setattr(agent, "call", fake_call)
    agent._ensure_registered()

    assert seen["name"] == "register_agent"
    assert seen["arguments"]["enrollment_code"] == "enroll-code-1"
    assert seen["credential_at_call"] == issued
    assert agent.credential == issued
    assert agent.registered is True


def test_refused_enrollment_does_not_register(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        e2e_client,
        "ApiClient",
        lambda *a, **k: _FakeApi(_FakeResponse(409, {"detail": "no"})),
    )
    agent = e2e_client.SimulatedAgent(holder="agent-under-test")
    with pytest.raises(e2e_client.McpToolError):
        agent._ensure_registered()
    assert agent.registered is False
