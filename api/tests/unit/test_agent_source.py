"""Agent source (A9, C9-4): the source is set from the registration path and the declared header, never from the name.

Host-only unit tests (no database). The database side (the stored value and the CHECK constraint) is in
tests/db/test_agent_source.py.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.datastructures import Headers

from app.domain.agent_source import AGENT_SOURCES, DEFAULT_SOURCE, SIMULATED_SOURCE, SOURCE_HEADER, mcp_source
from app.domain.leases import Lease, acquire, digest, renew
from app.domain.request_state import RequestState
from app.mcp_server import _declared_source
from app.routers.platform_api import AgentOut

T0 = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)


def test_the_three_sources_are_the_ones_the_task_names() -> None:
    assert AGENT_SOURCES == ("dashboard", "cursor_manual", "simulated_agent")
    assert DEFAULT_SOURCE == "cursor_manual"
    assert SIMULATED_SOURCE == "simulated_agent"


def test_the_header_name_is_lower_case_for_the_http_lookup() -> None:
    assert SOURCE_HEADER == SOURCE_HEADER.lower()


@pytest.mark.parametrize("declared", ["simulated_agent", " simulated_agent "])
def test_only_the_exact_simulated_declaration_is_simulated(declared: str) -> None:
    assert mcp_source(declared) == "simulated_agent"


@pytest.mark.parametrize("declared", [None, "", "cursor_manual", "dashboard", "simulated", "Simulated_Agent"])
def test_any_other_declaration_or_none_is_a_manual_cursor_session(declared: str | None) -> None:
    # A real Cursor never sends the simulated declaration, so it is never labelled as simulated by accident.
    assert mcp_source(declared) == "cursor_manual"


def test_the_source_never_comes_from_the_agent_name() -> None:
    # The name of the simulated test client is not a reason to label anything. Only the declared header counts.
    ctx = _ctx({})
    assert _declared_source(ctx) == "cursor_manual"
    assert mcp_source("e2e-sim-agent") == "cursor_manual"


def _ctx(headers: dict[str, str]) -> Any:
    request = SimpleNamespace(headers=Headers(headers))
    return SimpleNamespace(request_context=SimpleNamespace(request=request))


def test_claim_tool_reads_the_declared_header_from_the_http_request() -> None:
    assert _declared_source(_ctx({SOURCE_HEADER: "simulated_agent"})) == "simulated_agent"
    assert _declared_source(_ctx({"X-SBE-Agent-Source": "simulated_agent"})) == "simulated_agent"
    assert _declared_source(_ctx({})) == "cursor_manual"


def test_claim_tool_without_a_context_or_request_is_a_manual_cursor_session() -> None:
    assert _declared_source(None) == "cursor_manual"

    class NoRequest:
        @property
        def request_context(self) -> Any:
            raise ValueError("Context is not available outside of a request")

    assert _declared_source(NoRequest()) == "cursor_manual"  # type: ignore[arg-type]
    assert _declared_source(SimpleNamespace(request_context=SimpleNamespace(request=None))) == "cursor_manual"  # type: ignore[arg-type]


def test_a_lease_defaults_to_the_manual_cursor_source() -> None:
    lease, _token = acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL)
    assert lease.source == "cursor_manual"


def test_a_lease_keeps_the_source_it_was_claimed_with_through_renewal() -> None:
    lease, _token = acquire("req-1", RequestState.PENDING, None, "e2e-sim-agent", T0, TTL, source="simulated_agent")
    assert lease.source == "simulated_agent"
    renewed = renew(lease, _token, T0 + timedelta(minutes=1), TTL)
    assert renewed.source == "simulated_agent"


def test_an_unknown_source_is_refused_when_a_lease_is_taken() -> None:
    with pytest.raises(ValueError, match="unknown agent source"):
        acquire("req-1", RequestState.PENDING, None, "agent-a", T0, TTL, source="simulated")


def test_the_lease_dataclass_still_builds_with_the_old_fields_only() -> None:
    lease = Lease(request_id="req-1", holder="agent-a", token_digest=digest("t"), expires_at=T0)
    assert lease.source == "cursor_manual"


def test_the_agent_api_contract_has_a_required_source_string() -> None:
    schema = AgentOut.model_json_schema()
    assert "source" in schema["required"]
    assert schema["properties"]["source"]["type"] == "string"
    assert "source" in AgentOut.model_fields
