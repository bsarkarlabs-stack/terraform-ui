"""MCP token rotation module (SI-11.2, contract C3).

`rotate_mcp_token(current)` issues a new token, refuses the old token, and marks earlier agent sessions
refused. `verify_mcp_token(token)` is true only for the token issued by the latest rotation.

This module does not import `mcp_server.py` and does not rotate the live MCP bearer. Laptop 1 wires it
to the live token (I03-B). Until then, rotation here is local to this process.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class RotationResult:
    new_token: str
    old_agent_sessions_refused: bool


_lock = threading.Lock()
_current_digest: bytes | None = None
_generation = 0
_sessions: dict[str, int] = {}


def _digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def reset_rotation_state() -> None:
    """Clear process-local rotation state. Tests use this between cases."""
    global _current_digest, _generation
    with _lock:
        _current_digest = None
        _generation = 0
        _sessions.clear()


def rotate_mcp_token(current: str) -> RotationResult:
    """Replace `current` with a new token. The old token and earlier agent sessions are refused afterwards."""
    global _current_digest, _generation
    if not current:
        raise ValueError("current token is required")
    incoming = _digest(current)
    with _lock:
        if _current_digest is not None and not hmac.compare_digest(_current_digest, incoming):
            raise ValueError("current token refused")
        new_token = secrets.token_urlsafe(32)
        _current_digest = _digest(new_token)
        _generation += 1
        _sessions.clear()
    return RotationResult(new_token=new_token, old_agent_sessions_refused=True)


def verify_mcp_token(token: str) -> bool:
    """True only when `token` is the token issued by the latest rotation."""
    if not token:
        return False
    incoming = _digest(token)
    with _lock:
        stored = _current_digest
    if stored is None:
        return False
    return hmac.compare_digest(stored, incoming)


def issue_agent_session() -> str:
    """Issue a process-local agent session bound to the current rotation generation."""
    session = secrets.token_urlsafe(24)
    with _lock:
        _sessions[session] = _generation
    return session


def verify_agent_session(session: str) -> bool:
    """True only when the session was issued after the latest rotation."""
    if not session:
        return False
    with _lock:
        issued = _sessions.get(session)
        generation = _generation
    return issued is not None and issued == generation and generation > 0
