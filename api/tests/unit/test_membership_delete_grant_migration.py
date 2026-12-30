"""Migration 0009 grants DELETE on project_memberships to the runtime role, and nothing else (member removal route).

The test reads the migration file as text and parses it with `ast`. It runs no migration and needs no database.
The head check reads the revision scripts only (ScriptDirectory), so it also needs no database.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

API_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = API_ROOT / "migrations"
MIGRATION_PATH = MIGRATIONS / "versions" / "0009_membership_delete_grant.py"
REVISION = "0009_membership_delete_grant"
PREVIOUS = "0008_db_composite_fks"
GRANT = "GRANT DELETE ON project_memberships TO sbe_app"


def _function_source(source: str, name: str) -> str:
    module = ast.parse(source)
    for node in module.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            segment = ast.get_source_segment(source, node)
            assert segment is not None
            return segment
    raise AssertionError(f"{name} is not defined in the migration")


def _module_constant(source: str, name: str) -> object:
    for node in ast.parse(source).body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            return ast.literal_eval(node.value) if node.value is not None else None
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise AssertionError(f"{name} is not defined in the migration")


def test_0009_chains_from_0008_and_keeps_its_revision_id() -> None:
    source = MIGRATION_PATH.read_text(encoding="utf-8")

    assert _module_constant(source, "revision") == REVISION
    assert _module_constant(source, "down_revision") == PREVIOUS


def test_0009_upgrade_grants_delete_on_project_memberships_to_the_runtime_role() -> None:
    upgrade = _function_source(MIGRATION_PATH.read_text(encoding="utf-8"), "upgrade")

    assert re.search(r"\bGRANT\s+DELETE\s+ON\s+project_memberships\s+TO\s+sbe_app\b", upgrade), upgrade
    assert GRANT in upgrade


def test_0009_upgrade_is_guarded_by_the_runtime_role_check_like_the_other_grants() -> None:
    upgrade = _function_source(MIGRATION_PATH.read_text(encoding="utf-8"), "upgrade")

    assert "pg_roles" in upgrade
    assert "rolname = 'sbe_app'" in upgrade


def test_0009_grants_no_privilege_on_any_other_table() -> None:
    upgrade = _function_source(MIGRATION_PATH.read_text(encoding="utf-8"), "upgrade")

    grants = re.findall(r"\bGRANT\b[^;]*;", upgrade)
    assert grants == [GRANT + ";"], grants
    assert "REVOKE" not in upgrade


def test_0009_downgrade_does_not_revoke_the_grant_that_0007_gives() -> None:
    downgrade = _function_source(MIGRATION_PATH.read_text(encoding="utf-8"), "downgrade")

    assert "REVOKE" not in downgrade
    assert "GRANT" not in downgrade


def test_0009_stays_on_the_single_alembic_head_chain() -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(MIGRATIONS))
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    assert len(heads) == 1, heads
    assert REVISION in {item.revision for item in script.iterate_revisions(heads[0], "base")}
