"""Refuse agent session credentials in MCP tool arguments (E.23, E23-1, owner decision 3).

A session credential must never be a tool argument or part of model-visible content. This module is the
pure check that a tool call's arguments do not carry one. The MCP tool-audit wrapper (mcp_server.py) calls it for
every tool call before the tool runs. This is the argument side only; the transport of the session credential
itself (E23-1) is a separate, still open decision.

Rules this module enforces:
- Every string value and every mapping key in the arguments is checked, at any depth, through nested mappings and
  sequences.
- A string matches when it contains the session token format from agent_session_auth anywhere in its text:
  the prefix, 32 lowercase hex characters (session id), a dot, then at least 43 url-safe characters
  (the length of the 256-bit secret that issue() produces).
- The error never contains the token, any part of it, or the matched text. It carries a fixed message only.
- Nothing here logs. Non-string values are not inspected, so they pass.
- Pure function: no database, no route, no MCP code, no I/O.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Final

from app.services.agent_session_auth import CREDENTIAL_PREFIX, SESSION_ID_BYTES

# 32 hex characters, the session id that agent_session_auth writes as token_hex(SESSION_ID_BYTES).
_SESSION_ID_CHARS: Final[int] = SESSION_ID_BYTES * 2
# token_urlsafe(32) yields 43 url-safe characters. A shorter secret cannot come from issue().
_MIN_SECRET_CHARS: Final[int] = 43

_CREDENTIAL_PATTERN: Final[re.Pattern[str]] = re.compile(
    f"{re.escape(CREDENTIAL_PREFIX)}[0-9a-f]{{{_SESSION_ID_CHARS}}}\\.[A-Za-z0-9_\\-]{{{_MIN_SECRET_CHARS},}}"
)

_REFUSAL_MESSAGE: Final[str] = "Session credential refused in tool arguments."


class SessionCredentialInArgsError(ValueError):
    """A tool argument carries an agent session credential. The message never includes the credential."""

    def __init__(self) -> None:
        super().__init__(_REFUSAL_MESSAGE)


def _string_values(args: Mapping[str, object]) -> list[str]:
    """Collect every string at any depth: mapping keys and mapping values, and sequence items. Containers are walked
    with a stack and a visited set, so a self-referencing argument cannot loop forever."""
    found: list[str] = []
    stack: list[object] = [args]
    visited: set[int] = set()
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.append(item)
            continue
        if isinstance(item, (bytes, bytearray)):
            continue
        if isinstance(item, Mapping):
            if id(item) in visited:
                continue
            visited.add(id(item))
            stack.extend(item.keys())  # a credential used as a key is refused as well (E23)
            stack.extend(item.values())
        elif isinstance(item, (Sequence, set, frozenset)):
            if id(item) in visited:
                continue
            visited.add(id(item))
            stack.extend(item)
    return found


def refuse_session_credential_in_args(args: Mapping[str, object]) -> None:
    """Raise SessionCredentialInArgsError when any string value in args looks like an agent session token.

    Returns None when no string value matches. The raised error holds no part of the matched text.
    """
    for value in _string_values(args):
        if _CREDENTIAL_PATTERN.search(value) is not None:
            raise SessionCredentialInArgsError()
