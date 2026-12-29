"""Where an agent session came from (Stage C, A9 and C9-4). Pure values, no I/O.

- dashboard: registered from the dashboard. No code path registers an agent from the dashboard yet.
- cursor_manual: a Cursor IDE that connected to the platform MCP endpoint by hand.
- simulated_agent: the simulated test client (api/tests/e2e). It is labelled everywhere it is shown.

The MCP endpoint uses one shared bearer token, so the MCP client declares its source in the X-SBE-Agent-Source header.
Only the exact value simulated_agent changes the source. Any other value, or no header, is cursor_manual, so a real
Cursor is never labelled as simulated by accident. The source is taken from the path and the declared header, never
from the agent name. The declaration is not authentication; separate credentials per source are a Stage E item.
"""

from __future__ import annotations

AGENT_SOURCES = ("dashboard", "cursor_manual", "simulated_agent")
DEFAULT_SOURCE = "cursor_manual"
SIMULATED_SOURCE = "simulated_agent"
SOURCE_HEADER = "x-sbe-agent-source"  # HTTP header names are case-insensitive; the lower-case form is the stored one


def mcp_source(declared: str | None) -> str:
    """The source of a session registered through the MCP endpoint, from the header the client declared."""
    if declared is not None and declared.strip() == SIMULATED_SOURCE:
        return SIMULATED_SOURCE
    return DEFAULT_SOURCE
