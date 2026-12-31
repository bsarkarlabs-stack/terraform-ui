"""Caller identity (B.2).

Two sources only, chosen by SBE_AUTH_MODE:
- none (default): every project call is 401.
- local_test: the configured dev login (SBE_DEV_USER), only when APP_ENV=local (checked at startup).
- oidc: reserved for the production identity provider; answers 503 until it is built.

No header, cookie or request body can set the identity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import Engine, select

from app.auth.session import SESSION_COOKIE, read_session, session_key
from app.db.schema import users


@dataclass(frozen=True)
class Identity:
    user_id: uuid.UUID
    login: str
    # Platform admin may create projects. Read from the database on every request, never from the client.
    platform_admin: bool = False


def runtime_engine(request: Request) -> Engine:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise HTTPException(status_code=503, detail="database not configured")
    return engine


def _session_identity(request: Request, settings: Any, token: str) -> Identity:
    """The portal session of the fake company sign-in (J02). The user is read from the database on every request,
    so a disabled user is refused at once. A bad or expired cookie is refused with 401 and never falls back."""
    key = session_key(settings.app_env)
    claims = read_session(key, token) if key is not None else None
    if claims is None:
        raise HTTPException(status_code=401, detail="authentication required")
    engine = runtime_engine(request)
    with engine.connect() as conn:
        row = conn.execute(
            select(users.c.id, users.c.login, users.c.status, users.c.platform_admin).where(
                users.c.id == claims.user_id, users.c.login == claims.login
            )
        ).first()
    if row is None or row.status != "active":
        raise HTTPException(status_code=401, detail="authentication required")
    return Identity(
        user_id=uuid.UUID(str(row.id)),
        login=str(row.login),
        platform_admin=bool(row.platform_admin),
    )


def current_identity(request: Request) -> Identity:
    settings: Any = request.app.state.app_settings
    token = request.cookies.get(SESSION_COOKIE) if "oidc_sign_in" in getattr(settings, "features", ()) else None
    if token:
        return _session_identity(request, settings, token)
    if settings.auth_mode == "oidc":
        raise HTTPException(status_code=503, detail="identity provider not configured")
    if settings.auth_mode != "local_test":
        raise HTTPException(status_code=401, detail="authentication required")
    engine = runtime_engine(request)
    with engine.connect() as conn:
        row = conn.execute(
            select(users.c.id, users.c.login, users.c.status, users.c.platform_admin).where(
                users.c.login == settings.dev_user_login
            )
        ).first()
    if row is None or row.status != "active":
        raise HTTPException(status_code=401, detail="authentication required")
    return Identity(
        user_id=uuid.UUID(str(row.id)),
        login=str(row.login),
        platform_admin=bool(row.platform_admin),
    )
