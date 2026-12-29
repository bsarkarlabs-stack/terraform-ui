"""PostgreSQL test fixtures (T-B1-*). Real PostgreSQL 16 only, never SQLite.

Run inside Compose: `docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm tests`.
Without TEST_OWNER_DATABASE_URL the module is skipped with a clear reason (never silently passed).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

from tests._test_database import ensure_database

API_ROOT = Path(__file__).resolve().parents[2]
OWNER_URL = os.environ.get("TEST_OWNER_DATABASE_URL")
APP_URL = os.environ.get("TEST_APP_DATABASE_URL")


@pytest.fixture(scope="session")
def owner_engine() -> Iterator[Engine]:
    if not OWNER_URL or not APP_URL:
        pytest.skip("TEST_OWNER_DATABASE_URL / TEST_APP_DATABASE_URL not set (run the `tests` Compose service)")
    # A fresh Compose volume has no `sbe_test`; the owner role creates it before the schema is reset (TEST-ONLY).
    ensure_database(OWNER_URL)
    engine = create_engine(OWNER_URL, pool_pre_ping=True)
    # Fresh schema for every test session; the runtime role's grants come back from the migration.
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    previous = os.environ.get("DATABASE_URL_MIGRATE")
    os.environ["DATABASE_URL_MIGRATE"] = OWNER_URL
    try:
        cfg = Config(str(API_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
        command.upgrade(cfg, "head")
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL_MIGRATE", None)
        else:
            os.environ["DATABASE_URL_MIGRATE"] = previous
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_engine(owner_engine: Engine) -> Iterator[Engine]:
    engine = create_engine(APP_URL or "", pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _persistent_store(monkeypatch: pytest.MonkeyPatch) -> None:
    """Database tests always use the persistent store. The memory store is never used here (B.4)."""
    monkeypatch.setenv("SBE_STORE", "postgres")
