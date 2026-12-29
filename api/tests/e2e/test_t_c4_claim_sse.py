"""T-C4 (API part): the simulated agent claims a dashboard-origin request over MCP. The claim is visible in the REST
detail and as a request.claimed event on the project's SSE stream. The browser part (the dashboard status changes
without a reload) is in web/e2e/acceptance/t-c4-dashboard-live.spec.ts.
"""

from __future__ import annotations

import json
import time

import httpx
import pytest

from tests.e2e.client import HOLDER, ApiClient, SimulatedAgent

pytestmark = [pytest.mark.simulated, pytest.mark.usefixtures("identity")]  # simulated MCP client, not Cursor


def _wait_for_claim_event(stream: httpx.Response, code: str, timeout_seconds: float) -> dict[str, object] | None:
    """Read SSE frames until the claim event for this request arrives. Returns the event, or None on timeout."""
    deadline = time.monotonic() + timeout_seconds
    event_type = ""
    for line in stream.iter_lines():
        if time.monotonic() > deadline:
            return None
        if line.startswith("event: "):
            event_type = line[len("event: ") :]
        elif line.startswith("data: "):
            payload: dict[str, object] = json.loads(line[len("data: ") :])
            if event_type == "request.claimed" and payload.get("request_id") == code:
                return payload
    return None


def test_T_C4_claim_over_mcp_is_visible_in_detail_and_on_the_sse_stream(api: ApiClient, agent: SimulatedAgent) -> None:
    created = api.create_request(summary="E2E T-C4 claim visibility")
    assert created.status_code == 201, created.text
    body = created.json()
    code = body["code"]
    assert body["origin"] == "dashboard"
    assert body["state"] == "Pending"

    with api.http.stream(
        "GET",
        api.events_url(),
        headers={"Accept": "text/event-stream"},
        timeout=httpx.Timeout(30.0, read=30.0),
    ) as stream:
        assert stream.status_code == 200
        claimed = agent.claim(code)
        assert claimed["state"] == "Claimed"
        event = _wait_for_claim_event(stream, code, timeout_seconds=25)

    assert event is not None, "no request.claimed event for the claimed request on the SSE stream"
    assert event["type"] == "request.claimed"

    detail = api.get_request(code).json()
    assert detail["state"] == "Claimed"
    assert detail["lease_holder"] == HOLDER
    assert "lease_token" not in detail
    assert claimed["lease_token"] not in json.dumps(detail)
