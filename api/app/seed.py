"""Demo data for the local stack, run by the `migrate` service after `alembic upgrade head`.

Runs only when APP_ENV=local and SBE_SEED_DEMO=1, and uses the owner connection (DATABASE_URL_MIGRATE).
It is idempotent: every insert is ON CONFLICT DO NOTHING on its natural key. It creates no secrets and no
AWS, GitHub or Cursor data. Demo requests (req-0101, req-0202, req-0303) are seeded as Pending, the same as the
in-memory demo set, so the agent test loop has work to claim.
"""

from __future__ import annotations

import os
import sys
import uuid
from typing import Any

from sqlalchemy import Connection, Table, and_, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.engine import make_engine
from app.db.schema import (
    aws_accounts,
    jobs,
    project_memberships,
    projects,
    request_events,
    requests,
    targets,
    users,
)
from app.services.requests_db import input_hash

DEMO_PROJECTS: tuple[dict[str, str], ...] = (
    {"slug": "proj-demo", "name": "Demo project"},
    {"slug": "proj-other", "name": "Other project (isolation check)"},
)
DEMO_TARGETS: tuple[dict[str, str], ...] = (
    {"project": "proj-demo", "key": "unified-uat", "label": "Unified UAT", "environment": "uat"},
    {"project": "proj-demo", "key": "client-staging", "label": "Client staging", "environment": "staging"},
    {"project": "proj-other", "key": "other-uat", "label": "Other UAT", "environment": "uat"},
    # T-D10-02 (E2E): a target with an AWS account that has no read role. A discovery run here fails with
    # NotConfigured before any AWS call. It is separate from client-staging, whose pending panel T-D10-01 checks.
    {"project": "proj-demo", "key": "client-sandbox", "label": "Client sandbox", "environment": "staging"},
)
# Test-only AWS account reference: an opaque label, no account ID, no role. It is linked to the target below.
DEMO_ACCOUNTS: tuple[dict[str, str], ...] = (
    {
        "project": "proj-demo",
        "label": "Sandbox account (no read role)",
        "environment": "staging",
        "account_ref": "acct-sandbox-demo",
        "target": "client-sandbox",
    },
)


def _ensure(conn: Connection, table: Table, values: dict[str, Any], natural_key: list[str]) -> uuid.UUID:
    """Insert the row unless its natural key exists, then return its id."""
    conn.execute(pg_insert(table).values(**values).on_conflict_do_nothing(index_elements=natural_key))
    condition = and_(*(table.c[column] == values[column] for column in natural_key))
    row_id = conn.execute(select(table.c.id).where(condition)).scalar_one()
    return uuid.UUID(str(row_id))


DEMO_REQUESTS: tuple[dict[str, Any], ...] = (
    {
        "code": "req-0101",
        "project": "proj-demo",
        "target": "unified-uat",
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Mock: private subnet in the mock VPC",
        "configuration": {
            "vpc_id": "vpc-mock-01",
            "cidr_block": "10.10.3.0/24",
            "availability_zone": "mock-az-a",
            "route_table_id": "rtb-mock-private",
            "subnet_name": "demo-private-c",
        },
    },
    {
        "code": "req-0202",
        "project": "proj-other",
        "target": "other-uat",
        "operation": "create",
        "resource_type": "aws_subnet",
        "summary": "Mock: request in another project (scope test)",
        "configuration": {"vpc_id": "vpc-mock-01", "cidr_block": "10.10.4.0/24"},
    },
    {
        "code": "req-0303",
        "project": "proj-demo",
        "target": "unified-uat",
        "operation": "create",  # a new security group: a modify would need an inventory item (D.7, D-3)
        "resource_type": "aws_security_group",
        "summary": "Mock: security group for the mock VPC",
        "configuration": {
            "vpc_id": "vpc-mock-01",
            "name": "demo-app-sg",
            "description": "Demo security group (mock)",
            "ingress_port": "443",
            "ingress_cidr": "10.10.0.0/16",
        },
    },
)


def _seed_requests(conn: Connection, login: str) -> None:
    """Demo requests for the Postgres store. Skips a code that already exists, so re-running changes nothing.

    req-0303 is a security-group request, which is not enabled in the catalog. It is seeded directly here, for
    the agent loop only; the API still refuses to create such a request from the dashboard.
    """
    user_id = conn.execute(select(users.c.id).where(users.c.login == login)).scalar_one()
    for item in DEMO_REQUESTS:
        exists = conn.execute(select(requests.c.id).where(requests.c.code == item["code"])).first()
        if exists is not None:
            continue
        project_id, target_id = conn.execute(
            select(projects.c.id, targets.c.id)
            .join(targets, targets.c.project_id == projects.c.id)
            .where(projects.c.slug == item["project"], targets.c.key == item["target"])
        ).one()
        request_id = conn.execute(
            insert(requests)
            .values(
                code=item["code"],
                project_id=project_id,
                target_id=target_id,
                origin="dashboard",
                execution_mode="manual_ide",
                operation=item["operation"],
                resource_type=item["resource_type"],
                summary=item["summary"],
                configuration=item["configuration"],
                state="Pending",
                idempotency_key=f"seed-{item['code']}",
                input_hash=input_hash(item),
                created_by_user_id=user_id,
            )
            .returning(requests.c.id)
        ).scalar_one()
        conn.execute(
            insert(jobs).values(
                project_id=project_id, request_id=request_id, execution_mode="manual_ide", status="queued"
            )
        )
        conn.execute(
            insert(request_events).values(
                project_id=project_id,
                request_id=request_id,
                from_state=None,
                to_state="Pending",
                actor_type="system",
                actor_id="seed",
                execution_mode="manual_ide",
                reason="demo request",
            )
        )


def seed(conn: Connection, login: str) -> None:
    user_id = _ensure(conn, users, {"login": login, "display_name": "Local owner (test identity)"}, ["login"])
    # Local development only (seed runs only with APP_ENV=local): the test identity is a platform admin (owner rule).
    conn.execute(users.update().where(users.c.id == user_id).values(platform_admin=True))
    project_ids: dict[str, uuid.UUID] = {}
    for project in DEMO_PROJECTS:
        project_ids[project["slug"]] = _ensure(conn, projects, dict(project), ["slug"])
    # The local test identity administers the demo project only; the other project is for isolation tests.
    _ensure(
        conn,
        project_memberships,
        {"project_id": project_ids["proj-demo"], "user_id": user_id, "role": "admin"},
        ["project_id", "user_id"],
    )
    for target in DEMO_TARGETS:
        project_id = project_ids[target["project"]]
        values = {
            "project_id": project_id,
            "key": target["key"],
            "label": target["label"],
            "environment": target["environment"],
            "region_label": "mock-region",
        }
        _ensure(conn, targets, values, ["project_id", "key"])
    for account in DEMO_ACCOUNTS:
        project_id = project_ids[account["project"]]
        account_id = _ensure(
            conn,
            aws_accounts,
            {
                "project_id": project_id,
                "label": account["label"],
                "environment": account["environment"],
                "account_ref": account["account_ref"],
                "read_role_ref": None,
                "connection_status": "unverified",
                "status": "active",
            },
            ["project_id", "label"],
        )
        # Link the target once; an existing link is kept, so a second seed changes nothing.
        conn.execute(
            targets.update()
            .where(
                targets.c.project_id == project_id,
                targets.c.key == account["target"],
                targets.c.aws_account_id.is_(None),
            )
            .values(aws_account_id=account_id)
        )
    _seed_requests(conn, login)


def main() -> int:
    if os.environ.get("APP_ENV") != "local" or os.environ.get("SBE_SEED_DEMO") != "1":
        print("seed skipped: needs APP_ENV=local and SBE_SEED_DEMO=1")
        return 0
    url = os.environ.get("DATABASE_URL_MIGRATE")
    if not url:
        print("seed refused: DATABASE_URL_MIGRATE is not set", file=sys.stderr)
        return 1
    login = os.environ.get("SBE_DEV_USER", "local-owner")
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            seed(conn, login)
    finally:
        engine.dispose()
    print("seed ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
