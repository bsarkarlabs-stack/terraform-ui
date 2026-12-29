"""M5 and M6 (security): the runtime role sbe_app's privileges, read from the migrations without a database.

The database tests in tests/db/test_grants_hardening.py prove these grants on PostgreSQL, which the unit run does not
have. This file replays the GRANT and REVOKE statements of each migration's upgrade, in file-name order, for the
role sbe_app only, and checks the net result. It does not run SQL.

- M5: DELETE is granted on project_memberships, and no other table gets DELETE.
- M6: sbe_app has no table-wide UPDATE, INSERT or DELETE on users. It can update display_name and status only.

A control test replays 0002 alone and checks that the table-wide UPDATE on users is there before 0007 removes it, so
an empty or broken parse cannot make the checks pass by accident.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"
ROLE = "sbe_app"

# GRANT or REVOKE <privileges> ON <objects> TO|FROM sbe_app; One statement per match: the text between the keywords
# cannot cross a semicolon. The format string in 0002 ("... TO sbe_app', ...") has no semicolon right after the role,
# so it is not read as a grant.
STATEMENT = re.compile(r"\b(GRANT|REVOKE)\s+([^;]*?)\s+ON\s+([^;]*?)\s+(?:TO|FROM)\s+" + ROLE + r"\s*;", re.IGNORECASE)
PRIVILEGE = re.compile(r"(\w+)\s*(?:\(([^)]*)\))?")


def _upgrade_sql(name: str) -> Iterator[str]:
    """The SQL literals passed to op.execute() inside upgrade(). Docstrings and comments are not read."""
    tree = ast.parse((VERSIONS / name).read_text(encoding="utf-8"))
    upgrade = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "upgrade")
    for node in ast.walk(upgrade):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "execute"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            yield node.args[0].value


def _replay(names: list[str]) -> tuple[dict[str, set[str]], dict[tuple[str, str], set[str]]]:
    """Return (table-wide privileges by table, column privileges by (table, privilege)) after the statements."""
    table: dict[str, set[str]] = defaultdict(set)
    columns: dict[tuple[str, str], set[str]] = defaultdict(set)
    for name in names:
        for sql in _upgrade_sql(name):
            for kind, privileges, objects_text in STATEMENT.findall(sql):
                _apply(kind.upper(), privileges, objects_text, table, columns)
    return table, columns


def _apply(
    kind: str,
    privileges: str,
    objects_text: str,
    table: dict[str, set[str]],
    columns: dict[tuple[str, str], set[str]],
) -> None:
    objects = [" ".join(obj.split()) for obj in objects_text.split(",")]
    for priv, cols in PRIVILEGE.findall(privileges):
        priv_name = priv.upper()
        for obj in objects:
            if cols:
                column_set = {col.strip() for col in cols.split(",")}
                if kind == "GRANT":
                    columns[(obj, priv_name)] |= column_set
                else:
                    columns[(obj, priv_name)] -= column_set
            elif kind == "GRANT":
                table[obj].add(priv_name)
            else:
                table[obj].discard(priv_name)


def _all_migrations() -> list[str]:
    return sorted(path.name for path in VERSIONS.glob("*.py") if path.name != "__init__.py")


def test_control_the_baseline_grant_on_users_is_visible_before_0007() -> None:
    table, _ = _replay(["0002_stage_b_schema.py"])
    assert {"UPDATE", "INSERT"} <= table["users"]
    assert {"SELECT", "INSERT", "UPDATE"} <= table["project_memberships"]


def test_m5_runtime_role_can_delete_only_from_project_memberships() -> None:
    table, _ = _replay(_all_migrations())
    tables_with_delete = {obj for obj, privileges in table.items() if "DELETE" in privileges}
    assert tables_with_delete == {"project_memberships"}


def test_m6_runtime_role_has_no_table_wide_update_insert_or_delete_on_users() -> None:
    table, _ = _replay(_all_migrations())
    assert not {"UPDATE", "INSERT", "DELETE"} & table["users"]


def test_m6_runtime_role_updates_only_display_name_and_status_on_users() -> None:
    _, columns = _replay(_all_migrations())
    assert columns[("users", "UPDATE")] == {"display_name", "status"}
    assert "platform_admin" not in columns[("users", "UPDATE")]
