"""Test-database setup (TEST-ONLY). The Compose test override names the database `sbe_test`, but the Postgres image
creates only POSTGRES_DB, so on a fresh volume nothing creates it and every database test fails at setup.

The check creates a throw-away database with a random name through the owner URL, proves that a second call leaves
it alone, and drops it again. It needs no `sbe_test` and no fixture, so it runs before the schema is reset.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tests._test_database import MAINTENANCE_DATABASE, drop_database, ensure_database

OWNER_URL = os.environ.get("TEST_OWNER_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not OWNER_URL, reason="TEST_OWNER_DATABASE_URL not set (run the `tests` Compose service)"
)


def _database_exists(owner_url: str, name: str) -> bool:
    admin = create_engine(
        make_url(owner_url).set(database=MAINTENANCE_DATABASE).render_as_string(hide_password=False),
        isolation_level="AUTOCOMMIT",
    )
    try:
        with admin.connect() as conn:
            return bool(conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}).scalar())
    finally:
        admin.dispose()


def test_missing_test_database_is_created_once_and_an_existing_one_is_left_alone() -> None:
    assert OWNER_URL is not None
    name = f"sbe_probe_{uuid.uuid4().hex[:10]}"
    url = make_url(OWNER_URL).set(database=name).render_as_string(hide_password=False)
    try:
        assert not _database_exists(OWNER_URL, name)
        assert ensure_database(url) is True, "a missing database must be created"
        assert _database_exists(OWNER_URL, name)
        assert ensure_database(url) is False, "an existing database must not be created again"
    finally:
        drop_database(url)
