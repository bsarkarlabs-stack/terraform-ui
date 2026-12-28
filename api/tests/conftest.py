"""Shared test setup. Automated tests run in an explicitly configured non-production environment (APP_ENV=test).

The in-memory store is allowed only there (SBE_STORE=memory), so no test can reach it by accident in production.
Database tests (tests/db) override the store by passing a real PostgreSQL engine.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _non_production_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("SBE_STORE", "memory")
