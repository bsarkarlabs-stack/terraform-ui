"""DEF-10 on real PostgreSQL 16: the verified-identity gate on every inventory read path.

Owner rule (docs/decisions.md item 8, S4 option D): Deployed and Managed are shown only with verified identity evidence.
The gate is app.domain.inventory_verification, called from app.services.inventory (list, get, selectors, the agent read
and the modify reference). The HTTP routes, the status filter and the MCP read all return the same effective statuses.

Rows are written directly with the observing run's status (no AWS call). Each test uses a fresh project and targets.
The configuration-only modify (S4) is still accepted for an eligible Git-defined item, whatever its deployment is.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import projects, repository_connections, stacks
from app.main import create_app
from app.services.inventory import ModifyReferenceError, read_inventory_for_agent, resolve_modify_item
from app.settings import McpSettings
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user

REVISION = "0123456789abcdef0123456789abcdef01234567"  # a 40-hex Terraform source commit (test value)
REPOSITORY = "acme/infra"  # owner/name test value
STACK = "stacks/network"


def _client(tmp_path: Path, engine: Engine, login: str) -> TestClient:
    mcp = McpSettings(
        token=None,
        projects=frozenset(),
        work_dir=tmp_path,
        source_repo=None,
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=15),
    )
    return TestClient(create_app(mcp, app_settings=settings, engine=engine))


def _run(engine: Engine, project: dict[str, Any], target: dict[str, Any], status: str) -> uuid.UUID:
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-def10",
                region="us-east-1",
                kind="aws",
                status=status,
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    return uuid.UUID(str(run_id))


def _item(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    run_id: uuid.UUID,
    *,
    resource_type: str,
    identifier: str,
    deployment: str,
    ownership: str,
    source: str = "ok",
    stack: str | None = None,
    address: str | None = None,
    revision: str | None = None,
) -> uuid.UUID:
    with engine.begin() as conn:
        item_id = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-def10",
                region="us-east-1",
                stack=stack,
                terraform_address=address,
                resource_type=resource_type,
                identifier=identifier,
                name=f"name-{identifier}",
                source_status=source,
                deployment_status=deployment,
                ownership_status=ownership,
                source_revision=revision,
                attributes={},
                observed_run_id=run_id,
                observed_at=datetime.now(UTC),
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id))


def _stack(engine: Engine, project: dict[str, Any], target: dict[str, Any]) -> None:
    """An active stack of the target, backed by an active repository connection (the source identity check reads it)."""
    with engine.begin() as conn:
        connection_id = conn.execute(
            insert(repository_connections)
            .values(project_id=project["id"], label=f"repo-{uid()}", repo_ref=REPOSITORY, status="active")
            .returning(repository_connections.c.id)
        ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=project["id"],
                target_id=target["id"],
                source_dir=STACK,
                repository_connection_id=connection_id,
                status="active",
            )
        )


def _project_id(engine: Engine, slug: str) -> uuid.UUID:
    with engine.connect() as conn:
        return uuid.UUID(str(conn.execute(select(projects.c.id).where(projects.c.slug == slug)).scalar_one()))


def _by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["identifier"]: item for item in items}


def test_list_get_filter_selector_and_agent_never_show_an_unverified_deployed_or_managed_row(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = make_target(app_engine, project)
    partial = _run(app_engine, project, target, "partial")
    succeeded = _run(app_engine, project, target, "succeeded")
    tag = uid()
    git_partial = f"vpc-git-partial-{tag}"
    git_ok = f"vpc-git-ok-{tag}"
    aws_only = f"vpc-aws-only-{tag}"
    shared = f"vpc-shared-{tag}"
    ids = {
        # Git-defined and managed, but observed by a partial run: no verified evidence.
        git_partial: _item(
            app_engine,
            project,
            target,
            partial,
            resource_type="vpc",
            identifier=git_partial,
            deployment="deployed",
            ownership="managed",
            stack=STACK,
            address="aws_vpc.partial",
            revision=REVISION,
        ),
        # Git-defined, managed and observed by a succeeded run: verified.
        git_ok: _item(
            app_engine,
            project,
            target,
            succeeded,
            resource_type="vpc",
            identifier=git_ok,
            deployment="deployed",
            ownership="managed",
            stack=STACK,
            address="aws_vpc.ok",
            revision=REVISION,
        ),
        # AWS-only: stored as managed, but there is no Git identity, so it is never managed.
        aws_only: _item(
            app_engine,
            project,
            target,
            succeeded,
            resource_type="vpc",
            identifier=aws_only,
            deployment="deployed",
            ownership="managed",
        ),
        # AWS-only and unmanaged: its ownership is kept, and it is listed as a selector value.
        shared: _item(
            app_engine,
            project,
            target,
            succeeded,
            resource_type="vpc",
            identifier=shared,
            deployment="deployed",
            ownership="unmanaged",
        ),
    }
    client = _client(tmp_path, app_engine, user["login"])
    base = f"/api/v1/projects/{project['slug']}"

    listed = client.get(f"{base}/inventory?target={target['key']}")
    assert listed.status_code == 200
    rows = _by_id(listed.json()["items"])
    assert rows[git_partial]["deployment_status"] == "not_verified"
    assert rows[git_partial]["deployment_reason"] == "run_not_succeeded"
    # Managed is the Terraform identity (Git-defined, complete scan): the partial AWS run does not change it.
    assert rows[git_partial]["ownership_status"] == "managed"
    assert rows[git_partial]["ownership_reason"] is None
    assert rows[git_ok]["deployment_status"] == "deployed"
    assert rows[git_ok]["ownership_status"] == "managed"
    assert rows[git_ok]["deployment_reason"] is None and rows[git_ok]["ownership_reason"] is None
    assert rows[aws_only]["deployment_status"] == "deployed"
    assert rows[aws_only]["ownership_status"] == "not_verified"
    assert rows[aws_only]["ownership_reason"] == "no_verified_identity"
    assert rows[shared]["ownership_status"] == "unmanaged"

    # The detail route gives the same answer as the list.
    detail = client.get(f"{base}/inventory/{ids[git_partial]}")
    assert detail.status_code == 200
    assert detail.json()["deployment_status"] == "not_verified"
    assert detail.json()["ownership_status"] == "managed"

    # The status filter compares the effective status, so a refused "deployed" is not matched.
    deployed = client.get(f"{base}/inventory?target={target['key']}&deployment_status=deployed").json()["items"]
    assert {row["identifier"] for row in deployed} == {git_ok, aws_only, shared}
    managed = client.get(f"{base}/inventory?target={target['key']}&ownership_status=managed").json()["items"]
    assert {row["identifier"] for row in managed} == {git_ok, git_partial}

    # The selector offers only effective deployed values that are managed or unmanaged.
    selector = client.get(f"{base}/targets/{target['key']}/selectors/vpc")
    assert selector.status_code == 200
    assert sorted(option["value"] for option in selector.json()["options"]) == sorted([git_ok, shared])

    # The agent read (the MCP tool's path) gives the same effective statuses and never the stored ones.
    project_id = _project_id(app_engine, project["slug"])
    with app_engine.connect() as conn:
        agent = _by_id(read_inventory_for_agent(conn, project_id, target["id"], target["key"], "vpc"))
    assert agent[git_partial]["deployment_status"] == "not_verified"
    assert agent[git_partial]["ownership_status"] == "managed"
    assert agent[aws_only]["ownership_status"] == "not_verified"
    assert agent[git_ok]["ownership_status"] == "managed"
    for identifier, row in agent.items():
        assert set(row) >= {"deployment_reason", "ownership_reason"}
        assert "attributes" not in row and "observed_run_id" not in row, identifier


def test_an_eligible_configuration_only_modify_is_accepted_and_a_direct_modify_needs_verified_identity(
    app_engine: Engine,
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    _stack(app_engine, project, target)
    partial = _run(app_engine, project, target, "partial")
    succeeded = _run(app_engine, project, target, "succeeded")
    tag = uid()

    # Git-defined, managed, complete source identity, observed by a partial run, deployment not_deployed:
    # the configuration-only path is still open (S4 needs no AWS run for it).
    config_only = _item(
        app_engine,
        project,
        target,
        partial,
        resource_type="subnet",
        identifier=f"subnet-cfg-{tag}",
        deployment="not_deployed",
        ownership="managed",
        stack=STACK,
        address="aws_subnet.web",
        revision=REVISION,
    )
    # Git-defined and stored as deployed, but the observing run only partially succeeded: not a direct change.
    deployed_unverified = _item(
        app_engine,
        project,
        target,
        partial,
        resource_type="subnet",
        identifier=f"subnet-dpart-{tag}",
        deployment="deployed",
        ownership="managed",
        stack=STACK,
        address="aws_subnet.part",
        revision=REVISION,
    )
    # Git-defined and deployed with a succeeded run: the direct path, as before.
    direct = _item(
        app_engine,
        project,
        target,
        succeeded,
        resource_type="subnet",
        identifier=f"subnet-direct-{tag}",
        deployment="deployed",
        ownership="managed",
        stack=STACK,
        address="aws_subnet.app",
        revision=REVISION,
    )
    # AWS-only and stored as deployed with a succeeded run: no Git identity, so no direct change.
    aws_only = _item(
        app_engine,
        project,
        target,
        succeeded,
        resource_type="subnet",
        identifier=f"subnet-aws-{tag}",
        deployment="deployed",
        ownership="managed",
    )
    # Unmanaged: refused, whatever its deployment.
    unmanaged = _item(
        app_engine,
        project,
        target,
        succeeded,
        resource_type="subnet",
        identifier=f"subnet-um-{tag}",
        deployment="deployed",
        ownership="unmanaged",
    )

    project_id = project["id"]
    with app_engine.connect() as conn:
        assert resolve_modify_item(conn, project_id, target["id"], "aws_subnet", config_only).reference_mode == (
            "config_only"
        )
        resolved = resolve_modify_item(conn, project_id, target["id"], "aws_subnet", deployed_unverified)
        assert resolved.reference_mode == "config_only"
        direct_ref = resolve_modify_item(conn, project_id, target["id"], "aws_subnet", direct)
        assert direct_ref.reference_mode == "direct"
        assert direct_ref.observed_run_id == succeeded
        for item_id, code in ((aws_only, "not_verified"), (unmanaged, "not_managed")):
            with pytest.raises(ModifyReferenceError) as refused:
                resolve_modify_item(conn, project_id, target["id"], "aws_subnet", item_id)
            assert refused.value.code == code
