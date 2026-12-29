"""D.7 on real PostgreSQL 16: a modify request references an inventory item of its own project and target.

The four eligibility cases of the owner rule (decisions.md, 29 Dec 2026, item 6):
(a) T-D7-03: deployed and Terraform-managed, direct modify, stored with the observed run.
(b) T-D7-05 (S4 rule, decisions item 8): Terraform-managed and Git-defined, deployment unknown, not_verified or
    not_deployed, configuration-only change. No observed run, cloud ID or confirmed not_deployed is needed. The
    source identity (complete scan, repository, stack, Terraform address, 40-hex revision) must be verified and is
    stored on the row.
(c) T-D7-04: unmanaged, refused with not_managed (the item belongs to the Import workflow, D.12).
(d) T-D7-02: unverified (pending deployment, or ownership or deployment not verified), refused with not_verified.
T-D7-01: an item from another project (or another target, or an unknown id) is refused with the same code and message,
and no reference row is written. T-D7-06: a deployed item without an observed run is a controlled refusal
(no_observed_run, 409 at the API), never an exception. Migration 0004c round trip at the end.

Modify request rows are written with the shared new_request fixture, because create_request refuses a modify without an
inventory item (D7-1). These tests exercise record_modify_reference on its own; the HTTP and create_request paths are
covered in test_inventory_modify_api.py and test_modify_reference.py. No AWS call: inventory rows are written directly.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine, insert, select, text
from sqlalchemy.exc import IntegrityError

from app.db.inventory import discovery_runs, inventory_items, request_inventory_refs
from app.db.schema import metadata, repository_connections, stacks
from app.services.inventory import (
    ModifyReference,
    ModifyReferenceError,
    modify_reference_for_request,
    record_modify_reference,
)
from tests.db.helpers import new_request, uid
from tests.db.stage_b_support import GOOD_CONFIG, make_project, make_target, make_user

API_ROOT = Path(__file__).resolve().parents[2]
REVISION = "0123456789abcdef0123456789abcdef01234567"  # a 40-hex Terraform source commit (test value)
REPOSITORY = "acme/infra"  # owner/name test value
STACK = "stacks/network"
_DEFAULT_STACK: Any = object()  # sentinel: a managed item gets STACK unless the caller passes stack (None included)


def _modify_request(
    conn: Any,
    project: dict[str, Any],
    target: dict[str, Any],
    user: dict[str, Any],
    resource_type: str = "aws_subnet",
    operation: str = "modify",
) -> uuid.UUID:
    """A request row for record_modify_reference. Written directly: create_request refuses a modify without an item.

    The owner rule (D7-1) is enforced by create_request and tested through the HTTP API; the reference rules under test
    here start from a stored request.
    """
    configuration = dict(GOOD_CONFIG)
    if operation == "modify":
        configuration["resource_reference"] = f"{resource_type}.web"
    request_id = new_request(
        conn,
        project["id"],
        target["id"],
        user_id=user["id"],
        operation=operation,
        resource_type=resource_type,
        summary="D.7 modify",
        configuration=configuration,
    )
    return uuid.UUID(str(request_id))


def _item(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    resource_type: str = "subnet",
    *,
    deployment: str = "deployed",
    ownership: str = "managed",
    stack: Any = _DEFAULT_STACK,
    terraform_address: str | None = None,
    source_revision: str | None = None,
    source_status: str = "ok",
) -> tuple[uuid.UUID, uuid.UUID]:
    """(item id, observed run id) for one inventory item of the target."""
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"seed-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        item_id = conn.execute(
            insert(inventory_items)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                resource_type=resource_type,
                identifier=f"{resource_type}-{uid()}",
                source_status=source_status,
                deployment_status=deployment,
                ownership_status=ownership,
                # DEF-10: a managed item is Git-defined, so it carries its stack (the verified identity) unless the
                # caller passes stack explicitly (None included). AWS-only managed rows are tested separately.
                stack=(STACK if ownership == "managed" else None) if stack is _DEFAULT_STACK else stack,
                # A deployed, managed item is Terraform-declared, so it has a stored address (the approved modify rule
                # takes resource_reference from it). The default matches the modify bodies in these tests.
                # Configuration-only fixtures pass their address explicitly, including None, as before.
                terraform_address=terraform_address
                or (f"aws_{resource_type}.app_a" if deployment == "deployed" and ownership == "managed" else None),
                source_revision=source_revision,
                observed_run_id=run_id,
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id)), uuid.UUID(str(run_id))


def _stack(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    *,
    repo_status: str = "active",
    stack_status: str = "active",
) -> None:
    """An active stack of the target, backed by a repository connection (the source identity check reads these)."""
    with engine.begin() as conn:
        connection_id = conn.execute(
            insert(repository_connections)
            .values(project_id=project["id"], label=f"repo-{uid()}", repo_ref=REPOSITORY, status=repo_status)
            .returning(repository_connections.c.id)
        ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=project["id"],
                target_id=target["id"],
                source_dir=STACK,
                repository_connection_id=connection_id,
                status=stack_status,
            )
        )


def _refs_for(engine: Engine, request_id: uuid.UUID) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(select(request_inventory_refs).where(request_inventory_refs.c.request_id == request_id)).all()
        )


def _refuse(engine: Engine, project: dict[str, Any], request_id: uuid.UUID, item_id: uuid.UUID) -> str:
    with pytest.raises(ModifyReferenceError) as refused:
        with engine.begin() as conn:
            record_modify_reference(conn, project["id"], request_id, item_id)
    return refused.value.code


@contextmanager
def _null_run_transaction(owner_engine: Engine) -> Iterator[Connection]:
    """An owner transaction in which observed_run_id may be NULL (the column is NOT NULL, so it is dropped here).

    Everything done through the yielded connection is rolled back at the end. A reference row is append-only, so a
    row that points at a NULL item is never committed and never deleted; the test leaves nothing behind.
    """
    conn = owner_engine.connect()
    transaction = conn.begin()
    try:
        conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN observed_run_id DROP NOT NULL"))
        yield conn
    finally:
        transaction.rollback()
        conn.close()


@contextmanager
def _without_observed_run_column(owner_engine: Engine) -> Iterator[None]:
    """Committed variant, for a test whose NULL item is refused and so has no reference row (the HTTP test)."""
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN observed_run_id DROP NOT NULL"))
    try:
        yield
    finally:
        with owner_engine.begin() as conn:
            conn.execute(text("DELETE FROM inventory_items WHERE observed_run_id IS NULL"))
            conn.execute(text("ALTER TABLE inventory_items ALTER COLUMN observed_run_id SET NOT NULL"))


def _null_run_item(
    conn: Connection,
    project: dict[str, Any],
    target: dict[str, Any],
    deployment: str,
    *,
    stack: str | None = None,
    terraform_address: str | None = None,
    source_revision: str | None = None,
) -> uuid.UUID:
    """A managed item with no observed run. Only usable inside _null_run_transaction or _without_observed_run_column."""
    item_id = conn.execute(
        insert(inventory_items)
        .values(
            project_id=project["id"],
            target_id=target["id"],
            account_ref="ref-d7",
            region="us-east-1",
            resource_type="subnet",
            identifier=f"subnet-{uid()}",
            source_status="ok",
            deployment_status=deployment,
            ownership_status="managed",
            stack=stack,
            terraform_address=terraform_address,
            source_revision=source_revision,
            observed_run_id=None,
        )
        .returning(inventory_items.c.id)
    ).scalar_one()
    return uuid.UUID(str(item_id))


def _refuse_on(conn: Connection, project: dict[str, Any], request_id: uuid.UUID, item_id: uuid.UUID) -> str:
    with pytest.raises(ModifyReferenceError) as refused:
        record_modify_reference(conn, project["id"], request_id, item_id)
    return refused.value.code


# --- T-D7-01: an item of another project, another target or unknown is refused the same way ------------------------


def test_T_D7_01_an_item_from_another_project_is_refused_like_an_unknown_one(app_engine: Engine) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    target = make_target(app_engine, project)
    other_target = make_target(app_engine, other)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    foreign_item, _ = _item(app_engine, other, other_target)
    same_project_other_target, _ = _item(app_engine, project, make_target(app_engine, project))

    codes = {
        _refuse(app_engine, project, request_id, foreign_item),
        _refuse(app_engine, project, request_id, uuid.uuid4()),
        _refuse(app_engine, project, request_id, same_project_other_target),
    }
    assert codes == {"not_found"}
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_01_a_foreign_request_id_is_not_found(app_engine: Engine) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    other_target = make_target(app_engine, other)
    user = make_user(app_engine, other, "requester")
    with app_engine.begin() as conn:
        foreign_request = _modify_request(conn, other, other_target, user)
    item, _ = _item(app_engine, project, make_target(app_engine, project))

    assert _refuse(app_engine, project, foreign_request, item) == "not_found"


# --- T-D7-02 (case d): an unverified item is refused with not_verified -----------------------------------------------


@pytest.mark.parametrize(
    ("deployment", "ownership"),
    [
        ("pending", "managed"),  # S4: a pending deployment is never configuration-only eligible
        ("deployed", "unknown"),
        ("deployed", "not_verified"),
        ("not_deployed", "unknown"),
        ("not_verified", "not_verified"),
    ],
)
def test_T_D7_02_unverified_items_are_refused(app_engine: Engine, deployment: str, ownership: str) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment=deployment,
        ownership=ownership,
        stack=STACK,
        terraform_address="aws_subnet.web",
        source_revision=REVISION,
    )

    assert _refuse(app_engine, project, request_id, item) == "not_verified"
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_02_a_reference_must_match_the_resource_type(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user, resource_type="aws_subnet")
    instance, _ = _item(app_engine, project, target, "instance")

    assert _refuse(app_engine, project, request_id, instance) == "type_mismatch"


def test_T_D7_02_only_a_modify_request_takes_a_reference(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user, operation="create")
    item, _ = _item(app_engine, project, target)

    assert _refuse(app_engine, project, request_id, item) == "not_modify"


# --- T-D7-03 (case a): a managed, deployed item is stored for a direct modify with its observed run ------------------


def test_T_D7_03_a_valid_item_is_stored_with_the_observed_run_id(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, run_id = _item(app_engine, project, target, deployment="deployed", ownership="managed")

    with app_engine.begin() as conn:
        stored = record_modify_reference(conn, project["id"], request_id, item)
    assert stored == ModifyReference(
        request_id=request_id,
        target_id=uuid.UUID(str(target["id"])),
        item_id=item,
        reference_mode="direct",
        observed_run_id=run_id,
    )

    with app_engine.connect() as conn:
        row = modify_reference_for_request(conn, project["id"], request_id)
    assert row is not None
    assert (row.item_id, row.observed_run_id, row.target_id, row.reference_mode) == (
        item,
        run_id,
        target["id"],
        "direct",
    )

    # One reference per request: a second one is refused and the first stays.
    assert _refuse(app_engine, project, request_id, item) == "already_referenced"
    assert [r.item_id for r in _refs_for(app_engine, request_id)] == [item]


def test_T_D7_03_the_reference_row_keeps_its_run_after_a_later_run(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    item, first_run = _item(app_engine, project, target)
    with app_engine.begin() as conn:
        record_modify_reference(conn, project["id"], request_id, item)

    # A later run observes the same item; the reference still names the run it was stored with.
    with app_engine.begin() as conn:
        later_run = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d7",
                region="us-east-1",
                kind="aws",
                status="succeeded",
                idempotency_key=f"later-{uid()}",
                requested_by="seed",
                item_count=1,
                finished_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        conn.execute(inventory_items.update().where(inventory_items.c.id == item).values(observed_run_id=later_run))
    assert first_run != later_run
    assert [r.observed_run_id for r in _refs_for(app_engine, request_id)] == [first_run]


# --- T-D7-04 (case c): an unmanaged item is refused with not_managed, whatever its deployment ------------------------


@pytest.mark.parametrize("deployment", ["deployed", "not_deployed", "not_verified"])
def test_T_D7_04_an_unmanaged_item_is_refused_whatever_its_deployment(app_engine: Engine, deployment: str) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment=deployment,
        ownership="unmanaged",
        stack=STACK,
        terraform_address="aws_subnet.web",
        source_revision=REVISION,
    )

    assert _refuse(app_engine, project, request_id, item) == "not_managed"
    assert _refs_for(app_engine, request_id) == []


# --- T-D7-05 (case b): a managed, not-deployed item is allowed for a configuration-only change -----------------------


def test_T_D7_05_a_managed_not_deployed_item_is_allowed_for_a_config_only_change(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment="not_deployed",
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.web",
        source_revision=REVISION,
    )

    with app_engine.begin() as conn:
        stored = record_modify_reference(conn, project["id"], request_id, item)
    assert stored == ModifyReference(
        request_id=request_id,
        target_id=uuid.UUID(str(target["id"])),
        item_id=item,
        reference_mode="config_only",
        observed_run_id=None,
        repository_ref=REPOSITORY,
        stack=STACK,
        terraform_address="aws_subnet.web",
        source_revision=REVISION,
    )
    [row] = _refs_for(app_engine, request_id)
    assert (row.reference_mode, row.observed_run_id, row.repository_ref, row.stack) == (
        "config_only",
        None,
        REPOSITORY,
        STACK,
    )
    assert (row.terraform_address, row.source_revision) == ("aws_subnet.web", REVISION)


@pytest.mark.parametrize("deployment", ["unknown", "not_verified"])
def test_T_D7_05_a_verified_git_source_is_accepted_whatever_its_unverified_deployment(
    app_engine: Engine, deployment: str
) -> None:
    # S4: the source identity is verified; deployment Unknown or Not Verified does not block a config-only change.
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target)
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment=deployment,
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.web",
        source_revision=REVISION,
    )

    with app_engine.begin() as conn:
        stored = record_modify_reference(conn, project["id"], request_id, item)
    assert (stored.reference_mode, stored.observed_run_id, stored.repository_ref) == ("config_only", None, REPOSITORY)
    assert [r.reference_mode for r in _refs_for(app_engine, request_id)] == ["config_only"]


def test_T_D7_05_a_config_only_change_needs_no_observed_run(app_engine: Engine, owner_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target)
    with _null_run_transaction(owner_engine) as conn:
        item = _null_run_item(
            conn,
            project,
            target,
            "not_deployed",
            stack=STACK,
            terraform_address="aws_subnet.web",
            source_revision=REVISION,
        )
        stored = record_modify_reference(conn, project["id"], request_id, item)
        assert (stored.reference_mode, stored.observed_run_id, stored.source_revision) == (
            "config_only",
            None,
            REVISION,
        )
    # The transaction is rolled back: the reference row is not committed.
    assert _refs_for(app_engine, request_id) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"stack": None},  # the item names no stack
        {"stack": "stacks/unregistered"},  # the stack is not registered for this target
        {"terraform_address": None},
        {"source_revision": None},
        {"repo_status": "unverified"},  # the repository connection is not active
        {"stack_status": "disabled"},  # the stack is disabled
        {"source_status": "partial"},  # the source scan is partial: identity is not fully verified
    ],
    ids=[
        "no-stack",
        "unregistered-stack",
        "no-address",
        "no-revision",
        "repo-unverified",
        "stack-disabled",
        "partial-source",
    ],
)
def test_T_D7_05_a_config_only_change_needs_a_verified_source_identity(
    app_engine: Engine, overrides: dict[str, Any]
) -> None:
    settings: dict[str, Any] = {
        "stack": STACK,
        "terraform_address": "aws_subnet.web",
        "source_revision": REVISION,
        "repo_status": "active",
        "stack_status": "active",
        "source_status": "ok",
    }
    settings.update(overrides)
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    _stack(app_engine, project, target, repo_status=settings["repo_status"], stack_status=settings["stack_status"])
    item, _ = _item(
        app_engine,
        project,
        target,
        deployment="not_deployed",
        ownership="managed",
        stack=settings["stack"],
        terraform_address=settings["terraform_address"],
        source_revision=settings["source_revision"],
        source_status=settings["source_status"],
    )

    assert _refuse(app_engine, project, request_id, item) == "not_verified"
    assert _refs_for(app_engine, request_id) == []


def test_T_D7_05_the_database_refuses_a_source_revision_that_is_not_a_commit(app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    with pytest.raises(IntegrityError):
        _item(app_engine, project, target, deployment="not_deployed", stack=STACK, source_revision="abc123")


# --- T-D7-06: a deployed item without an observed run is a controlled refusal, not an error --------------------------


def test_T_D7_06_a_deployed_item_without_an_observed_run_is_refused_with_a_code(
    app_engine: Engine, owner_engine: Engine
) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, "requester")
    with app_engine.begin() as conn:
        request_id = _modify_request(conn, project, target, user)
    with _null_run_transaction(owner_engine) as conn:
        item = _null_run_item(conn, project, target, "deployed")
        assert _refuse_on(conn, project, request_id, item) == "no_observed_run"
    assert _refs_for(app_engine, request_id) == []


# --- migration 0004c (0004b and 0004a are its ancestors) -------------------------------------------------------------


def test_D7_migration_0004c_round_trip(owner_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL_MIGRATE", os.environ["TEST_OWNER_DATABASE_URL"])
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("path_separator", "os")

    def table_exists() -> bool:
        with owner_engine.connect() as conn:
            return bool(
                conn.execute(text("SELECT to_regclass('public.request_inventory_refs') IS NOT NULL")).scalar_one()
            )

    def revision_column_exists() -> bool:
        with owner_engine.connect() as conn:
            return bool(
                conn.execute(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                        "WHERE table_name = 'inventory_items' AND column_name = 'source_revision')"
                    )
                ).scalar_one()
            )

    command.upgrade(cfg, "head")
    assert table_exists()
    assert revision_column_exists()
    command.downgrade(cfg, "0004b")
    assert table_exists()
    assert not revision_column_exists()
    command.downgrade(cfg, "0004a")
    assert not table_exists()
    command.upgrade(cfg, "head")
    assert table_exists()
    assert revision_column_exists()

    with owner_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    assert [
        entry for entry in diff if "request_inventory_refs" in repr(entry) or "source_revision" in repr(entry)
    ] == []
