"""Database checks before the API starts (I02, owned by Laptop 2). app/main.py calls `run_startup_checks` once."""

from __future__ import annotations

import os

from sqlalchemy import Engine, text

from app.config import AppSettings
from app.db.tls import database_connect_args

_OWNER_ROLES = frozenset({"sbe_owner", "postgres", "sbe"})
_LOCAL_ENVS = frozenset({"local", "test"})


class StartupRefusedError(RuntimeError):
    """The API must not start with this database role or connection."""


def check_database_role(*, role: str, privileges: frozenset[str]) -> None:
    """Refuse an owner role or any DDL privilege. The application role starts with an empty privilege set."""
    if role in _OWNER_ROLES or "OWNER" in privileges:
        raise StartupRefusedError("owner role refused")
    if "DDL" in privileges:
        raise StartupRefusedError("DDL privilege refused")


def run_startup_checks(settings: AppSettings, engine: Engine | None) -> None:
    """Raise to refuse the start-up. Keep this name and signature: app/main.py depends on them."""
    if settings.database_url and settings.app_env not in _LOCAL_ENVS:
        # config.py has no CA setting. engine.py already reads SBE_DB_CA_BUNDLE for verify-full.
        ca_bundle = os.environ.get("SBE_DB_CA_BUNDLE") or None
        try:
            database_connect_args(
                environment=settings.app_env,
                url=settings.database_url,
                ca_bundle=ca_bundle,
            )
        except ValueError as exc:
            raise StartupRefusedError(str(exc)) from exc
    if engine is None or settings.app_env in _LOCAL_ENVS:
        return
    try:
        with engine.connect() as conn:
            role = str(conn.execute(text("select current_user")).scalar_one())
            super_sql = "select rolsuper from pg_roles where rolname = current_user"
            is_super = bool(conn.execute(text(super_sql)).scalar_one())
            can_create = bool(
                conn.execute(text("select has_schema_privilege(current_user, 'public', 'CREATE')")).scalar_one()
            )
    except Exception as exc:  # noqa: BLE001 — a failed inspection must refuse the start, not skip the check
        raise StartupRefusedError("database role could not be checked") from exc
    privileges: set[str] = set()
    if is_super:
        privileges.add("OWNER")
    if can_create:
        privileges.add("DDL")
    check_database_role(role=role, privileges=frozenset(privileges))
