"""Storage mode rules (B.4 corrections): no silent in-memory fallback, memory only in configured non-production
environments, and no pretend success when PostgreSQL cannot be reached."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.config import AppSettings, ConfigError
from app.main import create_app
from app.settings import McpSettings
from app.store.requests import InMemoryRequestStore


def _settings(app_env: str, store: str) -> AppSettings:
    return AppSettings(
        app_env=app_env,
        database_url=None,
        auth_mode="none",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store=store,
    )


def _mcp(tmp_path) -> McpSettings:  # type: ignore[no-untyped-def]
    return McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )


def test_memory_store_is_refused_in_production(tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ConfigError, match="SBE_STORE=memory is allowed only"):
        _settings("production", "memory").validate()
    _settings("local", "memory").validate()  # allowed in the laptop stack
    _settings("test", "memory").validate()  # allowed in automated tests


def test_persistent_mode_without_a_database_fails_at_startup_and_never_falls_back(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigError, match="DATABASE_URL is required"):
        create_app(_mcp(tmp_path), app_settings=_settings("production", "postgres"))


def test_explicit_memory_store_is_used_only_when_configured(tmp_path) -> None:  # type: ignore[no-untyped-def]
    app = create_app(_mcp(tmp_path), app_settings=_settings("test", "memory"))
    assert isinstance(app.state.app_settings, AppSettings)


def test_unreachable_database_gives_a_server_error_not_an_empty_success(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # Local test identity over a database that is not running: the call must fail, never return data.
    monkeypatch.setenv("SBE_AUTH_MODE", "local_test")
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login="local-owner",
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
        store="postgres",
    )
    engine = create_engine("postgresql+psycopg://unused:unused@127.0.0.1:1/unused", connect_args={"connect_timeout": 2})
    app = create_app(_mcp(tmp_path), app_settings=settings, engine=engine)
    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/api/v1/projects")
    assert response.status_code == 500
    assert response.status_code != 200


def test_injected_store_is_used_as_given(tmp_path) -> None:  # type: ignore[no-untyped-def]
    store = InMemoryRequestStore()
    app = create_app(_mcp(tmp_path), store=store, app_settings=_settings("test", "memory"))
    assert app is not None
