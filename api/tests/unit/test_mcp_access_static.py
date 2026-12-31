"""Host checks for per-project MCP access (migration 0031). No database, no app import beyond the access module."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from app.services.mcp_access import mcp_project_enabled

API = Path(__file__).resolve().parents[2]


def test_single_alembic_head_is_the_latest_migration() -> None:
    # The MCP access migration (0031) is an ancestor of the head. The head moves with each migration, so this checks
    # that there is exactly one head and that it is the enrollment credential migration (0033).
    cfg = Config(str(API / "alembic.ini"))
    cfg.set_main_option("script_location", str(API / "migrations"))
    assert ScriptDirectory.from_config(cfg).get_heads() == ["0035_repository_source_name"]


def test_migration_adds_a_closed_by_default_column() -> None:
    text = (API / "migrations" / "versions" / "0031_mcp_project_access.py").read_text(encoding="utf-8")
    assert 'server_default=sa.text("false")' in text
    assert 'op.drop_column("projects", "mcp_enabled")' in text


class _BrokenEngine:
    def connect(self) -> None:
        raise RuntimeError("database down")


def test_checker_refuses_on_any_database_error() -> None:
    check = mcp_project_enabled(_BrokenEngine())  # type: ignore[arg-type]
    assert check("any-project") is False
