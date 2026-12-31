"""Per-project MCP access on real PostgreSQL 16 as the runtime role (migration 0031). Test-only identities.

A new project is closed to MCP. Only an enabled, active project passes the checker. Unknown and archived projects
are refused. Any database problem refuses (fail closed)."""

from __future__ import annotations

from sqlalchemy import Engine, select, text, update

from app.db.schema import projects
from app.services.mcp_access import mcp_project_enabled
from tests.db.stage_b_support import make_project


def _set_enabled(engine: Engine, project_id, value: bool) -> None:  # type: ignore[no-untyped-def]
    with engine.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project_id).values(mcp_enabled=value))


def test_new_project_is_closed_to_mcp_by_default(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(owner_engine)
    with app_engine.connect() as conn:
        value = conn.execute(select(projects.c.mcp_enabled).where(projects.c.id == project["id"])).scalar_one()
    assert value is False
    assert mcp_project_enabled(app_engine)(project["slug"]) is False


def test_enabling_opens_and_disabling_closes_at_the_next_call(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(owner_engine)
    check = mcp_project_enabled(app_engine)
    _set_enabled(owner_engine, project["id"], True)
    assert check(project["slug"]) is True
    _set_enabled(owner_engine, project["id"], False)
    assert check(project["slug"]) is False


def test_archived_project_is_refused_even_when_enabled(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(owner_engine)
    _set_enabled(owner_engine, project["id"], True)
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE projects SET status = 'archived' WHERE id = :id"), {"id": project["id"]})
    assert mcp_project_enabled(app_engine)(project["slug"]) is False


def test_unknown_project_is_refused(app_engine: Engine) -> None:
    assert mcp_project_enabled(app_engine)("no-such-project-xyz") is False
