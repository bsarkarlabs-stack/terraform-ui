"""D.3 persistence on real PostgreSQL 16 (phase 02d, D.3): Terraform source discovery stores results in the inventory.

The approved fixture is tests/fixtures/terraform-sample (copied to a temporary folder; `broken/` is left out for a clean
source). The commit is read from a `.git` ref written into the copy (no git process). No AWS call: the collector is a
stub, and the source comes from an explicit resolver.

T-D3P-01: discovery stores each Terraform-defined resource with its stack, address, source revision (40-hex) and source
file metadata; managed, not_verified. The repository is not copied: it comes from the stack (S4, one source of truth).
T-D3P-02: the inventory lists those items (display).
T-D3P-03: a configuration-only modify of a verified Git-defined item is accepted (S4): 201, config_only, no
observed run, the reference stores the repository, stack, address and revision, and the request is Pending.
T-D3P-04: a stack without a repository connection is not verified; a configuration-only modify is refused.
T-D3P-05: a source without a commit stores no revision; a configuration-only modify is refused.
T-D3P-09: a verified Git source whose deployment is unknown (no AWS scan for its type) is accepted for config-only.
T-D3P-10: an error inside one stack marks only that stack partial; the other stack stays configuration-only eligible.
T-D3P-06: a partial source marks the Terraform rows partial and keeps them managed.
T-D3P-07: an AWS item outside the source is unmanaged only with a clean source; with no source it is unknown (rule 4).
T-D3P-08: case a: a deployed, managed item with a fixture identifier takes a direct modify (the deployed path).
"""

from __future__ import annotations

import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import repository_connections, stacks
from app.integrations.aws_discovery import AwsDiscoveryResult, CollectorOutcome, DiscoveredItem
from app.services.inventory import MODIFY_REFERENCE_MESSAGES, execute_run
from tests.db.helpers import uid
from tests.db.test_inventory_modify import REPOSITORY, _item
from tests.db.test_inventory_modify_api import URL_TEMPLATE, _modify_body, _stored_for, _target
from tests.db.test_requests_api import _client, _headers, _project

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "terraform-sample"
REVISION = "0123456789abcdef0123456789abcdef01234567"  # test value written into the copy's .git ref
ACCOUNT_REF = "ref-d3"
REGION = "us-east-1"
ROOT_SUBNET = "aws_subnet.private"
MODULE_VPC = "module.network.aws_vpc.main"
MODULE_SUBNET = "module.network.aws_subnet.private"


def _source(tmp_path: Path, *, clean: bool = True, revision: bool = True) -> Path:
    """A copy of the approved sample. `clean` leaves out the broken folder; `revision` writes a .git ref."""
    root = tmp_path / f"source-{uid()}"
    shutil.copytree(SAMPLE, root, ignore=shutil.ignore_patterns("broken") if clean else None)
    if revision:
        git = root / ".git"
        (git / "refs" / "heads").mkdir(parents=True)
        (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (git / "refs" / "heads" / "main").write_text(REVISION + "\n", encoding="utf-8")
    return root


def _stack(engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID, *, repo_status: str | None) -> None:
    """The root stack of the target. repo_status gives its repository connection a status; None: no connection."""
    with engine.begin() as conn:
        connection_id = None
        if repo_status is not None:
            connection_id = conn.execute(
                insert(repository_connections)
                .values(
                    project_id=project_id,
                    label=f"repo-{uid()}",
                    repo_ref=REPOSITORY,
                    status=repo_status,
                )
                .returning(repository_connections.c.id)
            ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=project_id,
                target_id=target_id,
                source_dir=".",
                repository_connection_id=connection_id,
                status="active",
            )
        )


def _run(engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID) -> uuid.UUID:
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project_id,
                target_id=target_id,
                account_ref=ACCOUNT_REF,
                region=REGION,
                kind="aws",
                status="running",
                idempotency_key=f"d3-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    return uuid.UUID(str(run_id))


COMPLETE_SCAN = (
    CollectorOutcome("subnet", True, 1, 0, None),
    CollectorOutcome("vpc", True, 1, 0, None),
)


def _collector(items: tuple[DiscoveredItem, ...] = (), outcomes: tuple[CollectorOutcome, ...] = COMPLETE_SCAN) -> Any:
    """A stub AWS scan with the given items and per-type outcomes (default: subnet and vpc complete)."""

    def collect(read_role_ref: str | None, region: str) -> AwsDiscoveryResult:
        return AwsDiscoveryResult(status="succeeded", error_code=None, items=items, outcomes=outcomes)

    return collect


def _discover(
    engine: Engine,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    root: Path | None,
    items: Any = (),
    outcomes: tuple[CollectorOutcome, ...] = COMPLETE_SCAN,
) -> None:
    run_id = _run(engine, project_id, target_id)
    execute_run(engine, run_id, collect=_collector(items, outcomes), source=lambda: root)


def _git_rows(engine: Engine, target_id: uuid.UUID) -> dict[str, Any]:
    """The Terraform-defined rows of the target, keyed by their Terraform address."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(inventory_items).where(
                inventory_items.c.target_id == target_id, inventory_items.c.stack.is_not(None)
            )
        ).all()
    return {row.terraform_address: row for row in rows}


def _modify(client: Any, slug: str, item_id: uuid.UUID, key: str) -> Any:
    # The item's stored Terraform address is the resource reference. The caller may omit it (approved modify rule),
    # so the body names only the item. The typed mismatch case has its own test in test_modify_identity.py.
    body = _modify_body(item_id)
    body["configuration"].pop("resource_reference")
    return client.post(URL_TEMPLATE.format(slug=slug), json=body, headers=_headers(key))


# --- T-D3P-01: discovery stores the source identity ----------------------------------------------------------


def test_T_D3P_01_discovery_persists_each_terraform_resource_with_its_source_identity(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path))

    rows = _git_rows(app_engine, tid)
    assert set(rows) == {ROOT_SUBNET, MODULE_VPC, MODULE_SUBNET}
    root_subnet = rows[ROOT_SUBNET]
    assert (root_subnet.stack, root_subnet.resource_type) == (".", "subnet")
    assert (root_subnet.ownership_status, root_subnet.deployment_status, root_subnet.source_status) == (
        "managed",
        "not_verified",
        "ok",
    )
    assert root_subnet.source_revision == REVISION
    assert root_subnet.identifier.startswith("tf-") and root_subnet.identifier != "private"
    assert root_subnet.attributes == {"source_file": "main.tf", "declared_name": "private"}
    assert rows[MODULE_VPC].resource_type == "vpc"
    assert rows[MODULE_SUBNET].attributes["source_file"] == "modules/network/main.tf"


# --- T-D3P-02: the inventory displays the items --------------------------------------------------------------


def test_T_D3P_02_the_inventory_lists_the_git_defined_items(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path))

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.get(
            f"/api/v1/projects/{project['slug']}/inventory", params={"target": _target(app_engine, project)["key"]}
        )
    assert response.status_code == 200, response.text
    shown = {item["terraform_address"]: item for item in response.json()["items"] if item["stack"] is not None}
    assert set(shown) == {ROOT_SUBNET, MODULE_VPC, MODULE_SUBNET}
    assert shown[ROOT_SUBNET]["stack"] == "."
    assert shown[ROOT_SUBNET]["ownership_status"] == "managed"
    assert shown[ROOT_SUBNET]["deployment_status"] == "not_verified"
    assert shown[ROOT_SUBNET]["source_status"] == "ok"


# --- T-D3P-03 to 05 and 09: configuration-only modify of a Git-defined item (S4 rule) -------------------------------


def test_T_D3P_03_a_verified_git_defined_item_is_accepted_for_a_config_only_modify(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path))
    item = _git_rows(app_engine, tid)[ROOT_SUBNET]
    assert item.deployment_status == "not_verified"  # no cloud identifier: deployment is not verified

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = _modify(client, project["slug"], item.id, "d3m")
    assert created.status_code == 201, created.text
    assert created.json()["state"] == "Pending"
    stored = _stored_for(app_engine, created)
    assert [
        (r.item_id, r.reference_mode, r.observed_run_id, r.repository_ref, r.stack, r.terraform_address) for r in stored
    ] == [(item.id, "config_only", None, REPOSITORY, ".", ROOT_SUBNET)]
    assert stored[0].source_revision == REVISION


def test_T_D3P_09_a_verified_git_source_with_unknown_deployment_is_accepted_for_a_config_only_modify(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path), outcomes=())  # no AWS scan for the types: unknown
    item = _git_rows(app_engine, tid)[ROOT_SUBNET]
    assert (item.deployment_status, item.ownership_status, item.source_status) == ("unknown", "managed", "ok")

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = _modify(client, project["slug"], item.id, "d3k")
    assert created.status_code == 201, created.text
    assert [(r.reference_mode, r.observed_run_id) for r in _stored_for(app_engine, created)] == [("config_only", None)]


def test_T_D3P_04_a_stack_without_a_repository_connection_is_not_verified_and_refused(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status=None)
    _discover(app_engine, pid, tid, _source(tmp_path))
    item = _git_rows(app_engine, tid)[ROOT_SUBNET]

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = _modify(client, project["slug"], item.id, "d3r")
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_verified"]


def test_T_D3P_05_a_source_without_a_commit_stores_no_revision_and_is_refused(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path, revision=False))
    item = _git_rows(app_engine, tid)[ROOT_SUBNET]
    assert item.source_revision is None

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = _modify(client, project["slug"], item.id, "d3s")
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_verified"]


# --- T-D3P-06: a partial source ------------------------------------------------------------------------------


def test_T_D3P_06_a_partial_source_marks_the_terraform_rows_partial_and_keeps_them_managed(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    _discover(app_engine, pid, tid, _source(tmp_path, clean=False))

    row = _git_rows(app_engine, tid)[ROOT_SUBNET]
    assert (row.source_status, row.ownership_status, row.deployment_status) == ("partial", "managed", "not_verified")


# --- T-D3P-07: AWS items outside the source (D.4 rule 4) -----------------------------------------------------


def test_T_D3P_07_an_aws_item_outside_the_source_is_unmanaged_only_with_a_clean_source(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _stack(app_engine, pid, tid, repo_status="active")
    identifier = f"subnet-{uid()}"
    outside = DiscoveredItem("subnet", identifier, "sbe-outside", "unverified", {"cidr_block": "10.99.0.0/24"})

    def aws_row() -> Any:
        with app_engine.connect() as conn:
            return conn.execute(
                select(inventory_items.c.ownership_status, inventory_items.c.source_status).where(
                    inventory_items.c.target_id == tid, inventory_items.c.identifier == identifier
                )
            ).one()

    _discover(app_engine, pid, tid, _source(tmp_path), items=(outside,))
    assert tuple(aws_row()) == ("unmanaged", "ok")

    _discover(app_engine, pid, tid, None, items=(outside,))
    assert tuple(aws_row()) == ("unknown", "not_run")


# --- T-D3P-08: case a, the deployed path, with a fixture identifier ------------------------------------------


def test_T_D3P_08_a_deployed_managed_item_with_a_fixture_identifier_takes_a_direct_modify(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    item, run_id = _item(app_engine, {"id": pid}, {"id": tid}, deployment="deployed", ownership="managed")

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = _modify(client, project["slug"], item, "d3d")
    assert response.status_code == 201, response.text


# --- T-D3P-10: an error in one stack refuses only that stack's configuration-only modify -----------------------------

STACK_MAIN = (
    'terraform {\n  backend "s3" {}\n}\n\nprovider "aws" {\n  region = "us-east-1"\n}\n\n'
    'resource "aws_subnet" "private" {\n  cidr_block = "10.0.1.0/24"\n}\n'
)


def _two_stack_source(tmp_path: Path) -> Path:
    """Two root stacks, stacks/a and stacks/b, each with a main.tf. stacks/a also has a file that does not parse."""
    root = tmp_path / f"two-{uid()}"
    for stack in ("stacks/a", "stacks/b"):
        (root / stack).mkdir(parents=True)
        (root / stack / "main.tf").write_text(STACK_MAIN, encoding="utf-8")
    (root / "stacks" / "a" / "broken.tf").write_text('resource "aws_subnet" "broken" {\n', encoding="utf-8")
    git = root / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "refs" / "heads" / "main").write_text(REVISION + "\n", encoding="utf-8")
    return root


def _register_stack(engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID, source_dir: str) -> None:
    with engine.begin() as conn:
        connection_id = conn.execute(
            insert(repository_connections)
            .values(project_id=project_id, label=f"repo-{uid()}", repo_ref=REPOSITORY, status="active")
            .returning(repository_connections.c.id)
        ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=project_id,
                target_id=target_id,
                source_dir=source_dir,
                repository_connection_id=connection_id,
                status="active",
            )
        )


def _stack_item(engine: Engine, target_id: uuid.UUID, stack: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(inventory_items).where(inventory_items.c.target_id == target_id, inventory_items.c.stack == stack)
        ).one()


def test_T_D3P_10_an_error_in_one_stack_leaves_the_other_stack_configuration_only_eligible(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    pid, tid = project["project_id"], _target(app_engine, project)["id"]
    _register_stack(app_engine, pid, tid, "stacks/a")
    _register_stack(app_engine, pid, tid, "stacks/b")
    _discover(app_engine, pid, tid, _two_stack_source(tmp_path))

    broken, clean = _stack_item(app_engine, tid, "stacks/a"), _stack_item(app_engine, tid, "stacks/b")
    assert (broken.source_status, clean.source_status) == ("partial", "ok")

    with _client(tmp_path, app_engine, project["login"]) as client:
        accepted = _modify(client, project["slug"], clean.id, "d3sb")
        refused = _modify(client, project["slug"], broken.id, "d3sa")
    assert accepted.status_code == 201, accepted.text
    assert [r.reference_mode for r in _stored_for(app_engine, accepted)] == ["config_only"]
    assert refused.status_code == 400, refused.text
    assert refused.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_verified"]
