"""Per-project MCP access (migration 0031).

A project is open to the MCP server only when a project admin has switched `mcp_enabled` on and the project is active.
The check reads the database on every call, so switching it off takes effect at the next call. Nothing is cached.
Tenant isolation: the check is keyed by the project slug, and only a boolean leaves this module.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine, select

from app.db.schema import projects


def mcp_project_enabled(engine: Engine) -> Callable[[str], bool]:
    """Returns a checker for the request queue. Any database error refuses (fail closed)."""

    def check(project_slug: str) -> bool:
        try:
            with engine.connect() as conn:
                row = conn.execute(
                    select(projects.c.mcp_enabled).where(
                        projects.c.slug == project_slug,
                        projects.c.status == "active",
                    )
                ).first()
        except Exception:  # noqa: BLE001 - fail closed on any database problem
            return False
        return bool(row is not None and row[0] is True)

    return check
