"""migrations/env.py must register the discovery models on the shared metadata. Without that import, `alembic check`
compares the database with a metadata that has no discovery tables and reports them as removed (a false drift).

The test reads env.py as text and parses it. It runs no migration and needs no database.
"""

from __future__ import annotations

import ast
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = API_ROOT / "migrations" / "env.py"


def _module_level_imports(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_env_imports_the_discovery_models_so_alembic_check_sees_them() -> None:
    imported = _module_level_imports(ENV_PATH.read_text(encoding="utf-8"))

    assert "app.db.inventory" in imported, "env.py must import app.db.inventory (discovery tables)"
    assert "app.db.schema.metadata" in imported, "env.py must still use the shared metadata"


def test_the_discovery_tables_are_on_the_metadata_once_the_inventory_module_is_imported() -> None:
    from app.db import inventory
    from app.db.schema import metadata

    assert inventory.discovery_runs.name in metadata.tables
    assert inventory.inventory_items.name in metadata.tables
    assert inventory.terraform_roots.name in metadata.tables
