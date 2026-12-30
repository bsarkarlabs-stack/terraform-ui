"""Agent session credentials for the Cursor MCP path (Stage E: E.23 and SEC-E1, design M7).

Rules this module enforces:
- issue() returns the raw token once. Only its SHA-256 digest is stored (SEC-E1). No method returns the raw token again.
- A token is bound to one project. verify() refuses it for any other project.
- Expiry and revocation are checked on every verify(), against the store. Nothing is cached, and every failure is a
  refusal (fail closed).
- The clock is injected, so expiry is deterministic in tests. The clock must return timezone-aware datetimes.
- Nothing here logs the raw token, its secret part or the digest.
- Pure service: no database, no route, no MCP code. The store is a Protocol. The in-memory store is for tests only.

Token format: "sbe_agent_" + 32 hex characters (session id) + "." + a url-safe secret of 256 bits.
The session id is only an index into the store. The secret carries the entropy, and the digest covers the whole token.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

logger = logging.getLogger("sbe.agent_session_auth")

CREDENTIAL_PREFIX = "sbe_agent_"
SESSION_ID_BYTES = 16
SECRET_BYTES = 32
MAX_TOKEN_CHARS = 256
SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
# The MCP client sends its session credential in this HTTP header (E23-1). It is never a tool argument or result.
SESSION_HEADER = "x-sbe-agent-session"
# token_urlsafe(32) yields 43 url-safe characters. A shorter secret is not a 256-bit one.
CREDENTIAL_PATTERN = re.compile(
    f"{CREDENTIAL_PREFIX}[0-9a-f]{{{SESSION_ID_BYTES * 2}}}\\.[A-Za-z0-9_\\-]{{43,{MAX_TOKEN_CHARS - 75}}}"
)


class DenyReason(StrEnum):
    MALFORMED = "malformed"
    UNKNOWN = "unknown"
    MISMATCH = "mismatch"
    WRONG_PROJECT = "wrong_project"
    REVOKED = "revoked"
    EXPIRED = "expired"


class AgentSessionDenied(Exception):
    """A refused token. The message holds the reason code only, never the token."""

    def __init__(self, reason: DenyReason) -> None:
        super().__init__(f"Agent session refused: {reason.value}")
        self.reason = reason


@dataclass(frozen=True)
class AgentSessionRecord:
    session_id: str
    project_id: str
    token_digest: str = field(repr=False)
    issued_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None


@dataclass(frozen=True)
class IssuedSession:
    session_id: str
    project_id: str
    token: str = field(repr=False)
    expires_at: datetime


@dataclass(frozen=True)
class VerifiedSession:
    session_id: str
    project_id: str
    expires_at: datetime


class SessionStore(Protocol):
    def get(self, session_id: str) -> AgentSessionRecord | None: ...

    def put(self, record: AgentSessionRecord) -> None: ...

    def revoke(self, session_id: str, revoked_at: datetime) -> bool:
        """Mark the session revoked. Return False when no such session exists. Keep the first revocation time."""
        ...


class InMemorySessionStore:
    """Store for tests. Holds records in a dict behind a lock. It never holds a raw token."""

    def __init__(self) -> None:
        self._records: dict[str, AgentSessionRecord] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str) -> AgentSessionRecord | None:
        with self._lock:
            return self._records.get(session_id)

    def put(self, record: AgentSessionRecord) -> None:
        with self._lock:
            if record.session_id in self._records:
                raise ValueError("Session id is already stored.")
            self._records[record.session_id] = record

    def revoke(self, session_id: str, revoked_at: datetime) -> bool:
        with self._lock:
            record = self._records.get(session_id)
            if record is None:
                return False
            if record.revoked_at is None:
                self._records[session_id] = replace(record, revoked_at=revoked_at)
            return True


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_credential() -> str:
    """A fresh credential. The trusted client makes it and keeps it; the platform stores only its digest."""
    return f"{CREDENTIAL_PREFIX}{secrets.token_hex(SESSION_ID_BYTES)}.{secrets.token_urlsafe(SECRET_BYTES)}"


def _parse_session_id(token: str) -> str:
    if not token or len(token) > MAX_TOKEN_CHARS or not token.startswith(CREDENTIAL_PREFIX):
        raise AgentSessionDenied(DenyReason.MALFORMED)
    session_id, separator, secret_part = token[len(CREDENTIAL_PREFIX) :].partition(".")
    if not separator or not secret_part or not SESSION_ID_PATTERN.fullmatch(session_id):
        raise AgentSessionDenied(DenyReason.MALFORMED)
    return session_id


class AgentSessionAuth:
    def __init__(self, store: SessionStore, clock: Callable[[], datetime]) -> None:
        self._store = store
        self._clock = clock

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("The session clock must return a timezone-aware datetime.")
        return now

    def _deny(self, reason: DenyReason) -> AgentSessionDenied:
        logger.info("agent session refused reason=%s", reason.value)
        return AgentSessionDenied(reason)

    def issue(self, project_id: str, ttl: timedelta) -> IssuedSession:
        if not project_id:
            raise ValueError("project_id is required.")
        if ttl <= timedelta(0):
            raise ValueError("ttl must be positive.")
        now = self._now()
        token = new_credential()
        session_id = _parse_session_id(token)
        record = AgentSessionRecord(
            session_id=session_id,
            project_id=project_id,
            token_digest=token_digest(token),
            issued_at=now,
            expires_at=now + ttl,
        )
        self._store.put(record)
        logger.info("agent session issued project=%s", project_id)
        return IssuedSession(session_id=session_id, project_id=project_id, token=token, expires_at=record.expires_at)

    def verify(self, token: str, project_id: str) -> VerifiedSession:
        session_id = _parse_session_id(token)
        record = self._store.get(session_id)
        if record is None:
            raise self._deny(DenyReason.UNKNOWN)
        presented = token_digest(token).encode("ascii")
        if not hmac.compare_digest(record.token_digest.encode("ascii"), presented):
            raise self._deny(DenyReason.MISMATCH)
        if not project_id or record.project_id != project_id:
            raise self._deny(DenyReason.WRONG_PROJECT)
        if record.revoked_at is not None:
            raise self._deny(DenyReason.REVOKED)
        if self._now() >= record.expires_at:
            raise self._deny(DenyReason.EXPIRED)
        return VerifiedSession(session_id=record.session_id, project_id=record.project_id, expires_at=record.expires_at)

    def revoke(self, session_id: str) -> bool:
        revoked = self._store.revoke(session_id, self._now())
        if revoked:
            logger.info("agent session revoked")
        return revoked
