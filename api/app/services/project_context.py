"""Read-only project context for a Cursor agent (B.5): the project's active targets and the enabled resource types.

No AWS data, no secrets, no references beyond the target keys. Restricted targets (those with target memberships)
are listed with restricted=True, so an agent can see that it cannot create requests there.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, select

from app.db.schema import projects, target_memberships, targets
from app.registry.catalog_policy import BLOCKED_PREFIXES, ENABLED


class ProjectNotFound(LookupError):
    """Raised for a project that does not exist or is not active. The MCP layer turns it into a scope refusal."""


def project_context(engine: Engine, project_slug: str) -> dict[str, Any]:
    with engine.connect() as conn:
        project = conn.execute(
            select(projects.c.id, projects.c.name).where(projects.c.slug == project_slug, projects.c.status == "active")
        ).first()
        if project is None:
            raise ProjectNotFound(project_slug)
        rows = conn.execute(
            select(targets.c.id, targets.c.key, targets.c.label, targets.c.environment, targets.c.region_label)
            .where(targets.c.project_id == project.id, targets.c.status == "active")
            .order_by(targets.c.key)
        ).all()
        restricted = {
            row.target_id
            for row in conn.execute(
                select(target_memberships.c.target_id).where(target_memberships.c.project_id == project.id)
            ).all()
        }
    return {
        "project": project_slug,
        "name": project.name,
        "targets": [
            {
                "key": row.key,
                "label": row.label,
                "environment": row.environment,
                "region_label": row.region_label,
                "restricted": row.id in restricted,
            }
            for row in rows
        ],
        "resource_types": sorted(t for t in ENABLED if not t.startswith(BLOCKED_PREFIXES)),
    }
