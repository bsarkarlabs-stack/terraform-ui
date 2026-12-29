"""Creates the PostgreSQL test database when it is missing (TEST-ONLY).

The Compose test override names the database `sbe_test`, but the Postgres image creates only POSTGRES_DB, so a fresh
volume has no `sbe_test` and every database test fails at setup. This module creates it as the owner role, through the
maintenance database `postgres`. The owner role is a superuser in the official image. No password is read or written
here: the URL comes from the environment that Compose sets.
"""

from __future__ import annotations

import re

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

MAINTENANCE_DATABASE = "postgres"
_PLAIN_NAME = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def _checked_name(url: str) -> str:
    name = make_url(url).database or ""
    if not _PLAIN_NAME.fullmatch(name):
        raise ValueError("the test database name must be a plain lower-case identifier")
    return name


def ensure_database(url: str) -> bool:
    """Create the database named in `url` if it does not exist. Returns True when it was created."""
    name = _checked_name(url)
    admin = create_engine(
        make_url(url).set(database=MAINTENANCE_DATABASE).render_as_string(hide_password=False),
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
    )
    try:
        with admin.connect() as conn:
            if conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}).scalar():
                return False
            try:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
            except DBAPIError as exc:
                # Another process created it between the check and the create (duplicate_database, SQLSTATE 42P04).
                if getattr(exc.orig, "sqlstate", None) == "42P04":
                    return False
                raise
            return True
    finally:
        admin.dispose()


def drop_database(url: str) -> None:
    """Drop a throw-away database created by a check. Never used on the schema the suite keeps."""
    name = _checked_name(url)
    admin = create_engine(
        make_url(url).set(database=MAINTENANCE_DATABASE).render_as_string(hide_password=False),
        isolation_level="AUTOCOMMIT",
    )
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()
