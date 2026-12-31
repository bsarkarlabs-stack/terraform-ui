"""T-D02 (master 7.1 and 17.15): S4 routing of configuration-only modify, and controlled import. No AWS call."""

from __future__ import annotations

import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.db.inventory import discovery_runs, inventory_items, terraform_roots
from app.db.schema import repository_connections, requests, stacks
from app.services.inventory import ModifyReferenceError, import_eligibility, resolve_import_item, resolve_modify_item
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_inventory_modify import REPOSITORY, REVISION, STACK, _item, _stack
from tests.db.test_inventory_modify_api import URL_TEMPLATE, _modify_body, _target
from tests.db.test_requests_api import _client, _headers, _project
from tests.db.test_terraform_root_persistence import _discover

ADDRESS = "aws_subnet.imported"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "terraform-sample"


def _setup(engine: Engine, **stack: str) -> tuple[dict[str, Any], dict[str, Any]]:
    project = make_project(engine)
    target = make_target(engine, project)
    _stack(engine, project, target, **stack)
    return project, target


def _config_item(engine: Engine, project: dict[str, Any], target: dict[str, Any], **kwargs: Any) -> uuid.UUID:
    values: dict[str, Any] = {
        "deployment": "unknown",
        "terraform_address": "aws_subnet.app_a",
        "source_revision": REVISION,
        **kwargs,
    }
    return _item(engine, project, target, **values)[0]


def _aws_only(engine: Engine, project: dict[str, Any], target: dict[str, Any], **kwargs: Any) -> uuid.UUID:
    return _item(engine, project, target, ownership="unmanaged", **kwargs)[0]


def _root(engine: Engine, project: dict[str, Any], target: dict[str, Any], observed_at: datetime) -> None:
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
                idempotency_key=f"root-{uid()}",
                requested_by="seed",
                finished_at=observed_at,
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
        conn.execute(
            insert(terraform_roots).values(
                observed_run_id=run_id,
                project_id=project["id"],
                target_id=target["id"],
                stack=STACK,
                providers=[],
                lock_file_present=True,
                source_revision=REVISION,
                observed_at=observed_at,
            )
        )


def _modify(engine: Engine, project: dict[str, Any], target: dict[str, Any], item: uuid.UUID) -> Any:
    with engine.connect() as conn:
        return resolve_modify_item(conn, project["id"], target["id"], "aws_subnet", item)


def _import(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    item: uuid.UUID,
    stack: str = STACK,
    address: str = ADDRESS,
) -> Any:
    user = make_user(engine, project, "requester")
    ctx = ProjectContext(project["id"], project["slug"], Identity(user["id"], user["login"]), "requester")
    with engine.connect() as conn:
        return resolve_import_item(conn, ctx, target["id"], "aws_subnet", item, stack=stack, terraform_address=address)


def _code(call: Any) -> str:
    with pytest.raises(ModifyReferenceError) as refused:
        call()
    return refused.value.code


def test_T_D02_verified_source_with_unknown_deployment_and_no_resource_id_is_accepted(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    item = _config_item(app_engine, project, target)
    assert _modify(app_engine, project, target, item).reference_mode == "config_only"


def test_T_D02_a_missing_revision_is_denied(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    item = _config_item(app_engine, project, target, source_revision=None)
    assert _code(lambda: _modify(app_engine, project, target, item)) == "not_verified"


@pytest.mark.parametrize("revision", ["main", "abc123", "Z" * 40])
def test_T_D02_an_invalid_revision_cannot_even_be_stored(app_engine: Engine, revision: str) -> None:
    project, target = _setup(app_engine)
    with pytest.raises(IntegrityError, match="ck_inventory_items_source_revision"):
        _config_item(app_engine, project, target, source_revision=revision)


def test_T_D02_an_inactive_connection_is_denied(app_engine: Engine) -> None:
    project, target = _setup(app_engine, repo_status="disabled")
    item = _config_item(app_engine, project, target)
    assert _code(lambda: _modify(app_engine, project, target, item)) == "not_verified"


@pytest.mark.parametrize("deployment", ["unknown", "deployed"])
def test_T_D02_an_address_the_latest_source_read_no_longer_saw_is_denied(app_engine: Engine, deployment: str) -> None:
    project, target = _setup(app_engine)
    item = _config_item(app_engine, project, target, deployment=deployment)
    _root(app_engine, project, target, datetime.now(UTC) + timedelta(minutes=5))
    assert _code(lambda: _modify(app_engine, project, target, item)) == "stale_source"


def test_T_D02_an_item_seen_by_the_latest_source_read_is_not_stale(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    item = _config_item(app_engine, project, target)
    seen = datetime.now(UTC)
    with app_engine.begin() as conn:
        conn.execute(update(inventory_items).where(inventory_items.c.id == item).values(observed_at=seen))
    _root(app_engine, project, target, seen)
    assert _modify(app_engine, project, target, item).reference_mode == "config_only"


def test_T_D02_aws_only_is_import_only_and_a_name_match_changes_nothing(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    _config_item(app_engine, project, target)
    item = _aws_only(app_engine, project, target)
    with app_engine.begin() as conn:  # same name as the declared resource: a hint, never ownership
        conn.execute(update(inventory_items).where(inventory_items.c.id == item).values(name="app_a"))
    assert _code(lambda: _modify(app_engine, project, target, item)) == "not_managed"


def test_T_D02_a_tag_only_match_changes_nothing(app_engine: Engine) -> None:
    """Tags are hints, never ownership or identity. An AWS-only item whose tags name a declared resource stays
    import-only, its import eligibility is the same as without the tags, and the mapping still comes only from the
    caller's explicit stack and address."""
    project, target = _setup(app_engine)
    _root(app_engine, project, target, datetime.now(UTC))
    _config_item(app_engine, project, target)  # the declared aws_subnet.app_a
    item = _aws_only(app_engine, project, target)
    user = make_user(app_engine, project, "requester")
    ctx = ProjectContext(project["id"], project["slug"], Identity(user["id"], user["login"]), "requester")
    with app_engine.connect() as conn:
        before = import_eligibility(conn, ctx, item)
    with app_engine.begin() as conn:  # tags name the declared resource; no other field changes
        conn.execute(
            update(inventory_items).where(inventory_items.c.id == item).values(attributes={"tags": {"Name": "app_a"}})
        )
    assert _code(lambda: _modify(app_engine, project, target, item)) == "not_managed"
    with app_engine.connect() as conn:
        after = import_eligibility(conn, ctx, item)
    assert before is not None and before.status == "eligible"
    assert after == before
    resolved = _import(app_engine, project, target, item)
    assert (resolved.stack, resolved.terraform_address) == (STACK, ADDRESS)


def test_T_D02_controlled_import_needs_an_explicit_mapping_and_returns_it(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    _root(app_engine, project, target, datetime.now(UTC))
    item = _aws_only(app_engine, project, target)
    resolved = _import(app_engine, project, target, item)
    assert (resolved.stack, resolved.terraform_address) == (STACK, ADDRESS)
    assert (resolved.repository_ref, resolved.source_revision) == (REPOSITORY, REVISION)


@pytest.mark.parametrize(
    ("stack", "address", "code"),
    [
        ("stacks/other", ADDRESS, "not_verified"),
        (STACK, "aws_security_group.web", "invalid_mapping"),
        (STACK, "subnet", "invalid_mapping"),
        (STACK, "aws_subnet.app_a", "address_in_use"),
    ],
)
def test_T_D02_controlled_import_refuses_a_bad_or_duplicate_mapping(
    app_engine: Engine, stack: str, address: str, code: str
) -> None:
    project, target = _setup(app_engine)
    _root(app_engine, project, target, datetime.now(UTC) - timedelta(minutes=5))
    _config_item(app_engine, project, target)
    item = _aws_only(app_engine, project, target)
    assert _code(lambda: _import(app_engine, project, target, item, stack, address)) == code


def test_T_D02_controlled_import_refuses_a_managed_or_foreign_item(app_engine: Engine) -> None:
    project, target = _setup(app_engine)
    managed = _config_item(app_engine, project, target)
    assert _code(lambda: _import(app_engine, project, target, managed)) == "not_importable"
    other_project, other_target = _setup(app_engine)
    foreign = _aws_only(app_engine, other_project, other_target)
    assert _code(lambda: _import(app_engine, project, target, foreign)) == "not_found"


def test_T_D02_http_a_resource_removed_from_the_source_is_refused_after_the_next_discovery(
    tmp_path: Path, app_engine: Engine
) -> None:
    """The whole path: real source reader and discovery run, then the real request route. Only AWS is a stub.
    The source is a copy of the benign fixture; its .git files only name a revision."""
    project = _project(app_engine, "requester")
    owner = {"id": project["project_id"]}
    target = _target(app_engine, project)
    source = tmp_path / "source"
    shutil.copytree(FIXTURE, source, ignore=shutil.ignore_patterns("broken"))  # a complete scan, as S4 needs
    heads = source / ".git" / "refs" / "heads"
    heads.mkdir(parents=True)
    (source / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (heads / "main").write_text(REVISION + "\n", encoding="utf-8")

    _discover(app_engine, owner["id"], target["id"], source)
    with app_engine.begin() as conn:
        item = conn.execute(
            select(inventory_items.c.id, inventory_items.c.stack, inventory_items.c.terraform_address).where(
                inventory_items.c.target_id == target["id"], inventory_items.c.terraform_address == "aws_subnet.private"
            )
        ).one()
        connection_id = conn.execute(
            insert(repository_connections)
            .values(project_id=owner["id"], label=f"repo-{uid()}", repo_ref=REPOSITORY, status="active")
            .returning(repository_connections.c.id)
        ).scalar_one()
        conn.execute(
            insert(stacks).values(
                project_id=owner["id"],
                target_id=target["id"],
                source_dir=item.stack,
                repository_connection_id=connection_id,
                status="active",
            )
        )

    url = URL_TEMPLATE.format(slug=project["slug"])
    # The approved modify rule takes resource_reference from the stored Terraform address. _modify_body names
    # aws_subnet.app_a, which is the address of the seeded D.7 item, not the fixture declaration this run stored.
    modify = _modify_body(item.id)
    modify["configuration"] = {**modify["configuration"], "resource_reference": item.terraform_address}
    with _client(tmp_path, app_engine, project["login"]) as client:
        accepted = client.post(url, json=modify, headers=_headers("d02a"))
        assert accepted.status_code == 201, accepted.text

        (source / "main.tf").unlink()  # the declaration leaves the source
        _discover(app_engine, owner["id"], target["id"], source)
        body = {**modify, "summary": "Change a removed subnet"}
        refused = client.post(url, json=body, headers=_headers("d02b"))

    assert refused.status_code == 409, refused.text
    assert "no longer saw" in refused.json()["detail"]
    with app_engine.connect() as conn:
        stored = conn.execute(select(requests.c.code).where(requests.c.project_id == owner["id"])).all()
    assert [row.code for row in stored] == [accepted.json()["code"]]
