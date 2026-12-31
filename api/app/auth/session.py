"""Portal session for the fake company sign-in (J02). Flag oidc_sign_in. Off means the cookie is never read.

A session is a signed, expiring cookie that names a user id and login. It holds no grant. On every request the
identity is read again from the database, so a disabled user loses access on the next request. The signing key comes
from SBE_SESSION_KEY (at least 32 bytes) and is used only when APP_ENV is local or test. Without it no session is
issued, and a request that carries a session cookie is refused with 401.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

SESSION_COOKIE = "sbe_session"
SESSION_KEY_ENV = "SBE_SESSION_KEY"
SESSION_TTL_SECONDS = 8 * 60 * 60
_MIN_KEY_BYTES = 32
_NON_PRODUCTION = frozenset({"local", "test"})


@dataclass(frozen=True)
class SessionClaims:
    user_id: uuid.UUID
    login: str
    expires_at: int


def session_key(app_env: str) -> bytes | None:
    """The session signing key, or None when the run is not local or test or the key is missing or too short."""
    if app_env not in _NON_PRODUCTION:
        return None
    key = os.environ.get(SESSION_KEY_ENV, "").encode("utf-8")
    return key if len(key) >= _MIN_KEY_BYTES else None


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(key: bytes, body: str) -> str:
    return _b64(hmac.new(key, body.encode("ascii"), hashlib.sha256).digest())


def issue_session(key: bytes, *, user_id: uuid.UUID, login: str, now: float | None = None) -> str:
    issued = int(time.time() if now is None else now)
    payload: dict[str, Any] = {"uid": str(user_id), "login": login, "exp": issued + SESSION_TTL_SECONDS}
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{body}.{_sign(key, body)}"


def read_session(key: bytes, token: str, now: float | None = None) -> SessionClaims | None:
    """The claims of a valid, unexpired session cookie, or None. Never says which check failed."""
    body, sep, signature = token.partition(".")
    if not sep or not body or not signature:
        return None
    if not hmac.compare_digest(_sign(key, body), signature):
        return None
    try:
        payload = json.loads(_unb64(body))
        user_id = uuid.UUID(str(payload["uid"]))
        login = payload["login"]
        expires_at = payload["exp"]
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if not isinstance(login, str) or not login or not isinstance(expires_at, int) or isinstance(expires_at, bool):
        return None
    if expires_at <= (time.time() if now is None else now):
        return None
    return SessionClaims(user_id=user_id, login=login, expires_at=expires_at)
