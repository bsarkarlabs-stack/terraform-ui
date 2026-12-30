"""T-SI-10: UPDATE and DELETE on audit_events are refused for the owner and the runtime role.

The unit suite checks the migration grants and trigger text. This file attempts the writes on real
PostgreSQL 16. The owner is stopped by the append-only trigger (P0001). The runtime role sbe_app
has no UPDATE or DELETE privilege (42501). Rows stay in place.

T-B1-03 already deletes from audit_events; this case also updates an audit row, which that test
does not. Run: `docker compose --profile test run --rm tests`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, insert, text
from sqlalchemy.exc import DBAPIError

from app.db.schema import audit_events
from tests.db.helpers import count, new_project, sqlstate

PRIVILEGE = "42501"
RAISED = "P0001"


def _expect_sqlstate(engine: Engine, codes: set[str], action: Callable[[Connection], Any]) -> None:
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            with pytest.raises(DBAPIError) as info:
                with conn.begin_nested():
                    action(conn)
            assert sqlstate(info.value) in codes, f"expected {codes}, got {sqlstate(info.value)}: {info.value}"
        finally:
            outer.rollback()


def test_update_and_delete_on_audit_rows_are_refused_for_every_role(
    owner_engine: Engine, app_engine: Engine
) -> None:
    with owner_engine.begin() as conn:
        project = new_project(conn)
        conn.execute(
            insert(audit_events).values(
                project_id=project, actor_type="system", actor_id="test", action="test.seed", outcome="allowed"
            )
        )
        rows_before = count(conn, "SELECT count(*) FROM audit_events WHERE project_id = :id", id=project)
    assert rows_before == 1

    statements: list[tuple[str, dict[str, object]]] = [
        ("UPDATE audit_events SET outcome = 'denied' WHERE project_id = :id", {"id": project}),
        ("DELETE FROM audit_events WHERE project_id = :id", {"id": project}),
    ]

    for sql, params in statements:
        _expect_sqlstate(owner_engine, {RAISED}, lambda c, s=sql, p=params: c.execute(text(s), p))
        _expect_sqlstate(app_engine, {PRIVILEGE}, lambda c, s=sql, p=params: c.execute(text(s), p))

    with owner_engine.connect() as conn:
        rows_after = count(conn, "SELECT count(*) FROM audit_events WHERE project_id = :id", id=project)
        outcome = conn.execute(
            text("SELECT outcome FROM audit_events WHERE project_id = :id"), {"id": project}
        ).scalar_one()
    assert rows_after == rows_before
    assert outcome == "allowed"
