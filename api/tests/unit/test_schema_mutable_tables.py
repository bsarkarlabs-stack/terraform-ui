"""MUTABLE_TABLES (app/db/schema.py) must list every table the runtime UPDATEs or DELETEs, and no append-only table.

The runtime use is found statically: update()/delete() calls on a table, on_conflict_do_update after an insert into a
table, and raw UPDATE / DELETE FROM strings. Only names that are tables on the shared metadata count.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import app.db.inventory  # noqa: F401  registers the inventory tables on the shared metadata
from app.db.schema import APPEND_ONLY_TABLES, MUTABLE_TABLES, metadata

APP_DIR = Path(__file__).resolve().parents[2] / "app"
TABLE_NAMES = frozenset(t.name for t in metadata.sorted_tables)
RAW_WRITE_SQL = re.compile(r"\b(?:UPDATE|DELETE\s+FROM)\s+([a-z_]+)")
WRITE_FUNCS = frozenset({"update", "delete"})
INSERT_FUNCS = frozenset({"insert", "pg_insert"})


def _table_arg(node: ast.AST) -> str | None:
    return node.id if isinstance(node, ast.Name) and node.id in TABLE_NAMES else None


def _write_call_tables(call: ast.Call) -> set[str]:
    """update(t), delete(t), sa.update(t), t.update(), t.delete()."""
    func = call.func
    if isinstance(func, ast.Name):
        name, receivers = func.id, list(call.args[:1])
    elif isinstance(func, ast.Attribute):
        name, receivers = func.attr, [func.value]
    else:
        return set()
    if name not in WRITE_FUNCS:
        return set()
    return {table for node in receivers if (table := _table_arg(node))}


def _upsert_tables(tree: ast.AST) -> set[str]:
    """pg_insert(t).on_conflict_do_update(...) inside one function: the insert target is updated on conflict."""
    found: set[str] = set()
    for func_node in ast.walk(tree):
        if not isinstance(func_node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        calls = [n for n in ast.walk(func_node) if isinstance(n, ast.Call)]
        updates_on_conflict = any(
            isinstance(c.func, ast.Attribute) and c.func.attr == "on_conflict_do_update" for c in calls
        )
        if not updates_on_conflict:
            continue
        for call in calls:
            name = call.func.id if isinstance(call.func, ast.Name) else getattr(call.func, "attr", None)
            if name in INSERT_FUNCS and call.args and (table := _table_arg(call.args[0])):
                found.add(table)
    return found


def _runtime_update_or_delete_tables() -> set[str]:
    found: set[str] = set()
    for path in APP_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found |= _upsert_tables(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                found |= _write_call_tables(node)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                found |= {name for name in RAW_WRITE_SQL.findall(node.value) if name in TABLE_NAMES}
    return found


RUNTIME_WRITES = _runtime_update_or_delete_tables()


def test_scanner_sees_known_update_and_inventory_writes() -> None:
    # Guards the scanner itself: a table the runtime certainly updates, and the two inventory tables.
    assert {"requests", "jobs", "leases", "discovery_runs", "inventory_items"} <= RUNTIME_WRITES


def test_mutable_tables_cover_every_runtime_update_or_delete() -> None:
    missing = RUNTIME_WRITES - set(MUTABLE_TABLES)
    assert not missing, f"runtime UPDATE/DELETE on tables not in MUTABLE_TABLES: {sorted(missing)}"


def test_inventory_mutable_tables_are_listed() -> None:
    assert {"discovery_runs", "inventory_items"} <= set(MUTABLE_TABLES)


def test_insert_only_inventory_table_is_not_listed() -> None:
    # request_inventory_refs: runtime only SELECTs and INSERTs (grant SELECT, INSERT in migration 0004b).
    assert "request_inventory_refs" not in RUNTIME_WRITES
    assert "request_inventory_refs" not in MUTABLE_TABLES


def test_append_only_tables_are_never_updated_or_deleted() -> None:
    assert not RUNTIME_WRITES & set(APPEND_ONLY_TABLES)
    assert not set(MUTABLE_TABLES) & set(APPEND_ONLY_TABLES)


def test_mutable_tables_has_no_duplicates() -> None:
    assert len(MUTABLE_TABLES) == len(set(MUTABLE_TABLES))
