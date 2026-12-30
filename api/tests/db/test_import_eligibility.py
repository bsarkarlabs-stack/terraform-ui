"""D.12 import eligibility on real PostgreSQL 16 (phase 02d, D.12).

GET /api/v1/projects/{slug}/inventory/{item_id}/import-eligibility returns eligible, locked or unknown with a fixed
reason. Names and tags are never used. Unmanaged items stay import-only; a Git-defined configuration-only modify does
not make an item eligible.

T-D12-01: an unmanaged item with a verified identity and a scanned source is eligible.
T-D12-02: an item that is already Terraform-managed, in any deployment state, is locked (no duplicate import).
T-D12-03: two inventory items of the project that match the same identity give unknown (ambiguous_identity).
T-D12-04: an item of another project is refused as not found, the same answer as an unknown id.
T-D12-05: the endpoint makes no AWS call and writes no state (every table keeps its row count).
Also: unclear ownership and an unscanned source are unknown, never eligible.

No real AWS call: boto3 is patched to fail if it is reached. Fresh project, users and targets per test.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, insert, select

from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import metadata
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_inventory_api import _client, _connected_target, _foreign_item


def _item(
    engine: Engine,
    project: dict[str, Any],
    target: dict[str, Any],
    *,
    identifier: str,
    resource_type: str = "subnet",
    ownership: str = "unmanaged",
    deployment: str = "deployed",
    source: str = "ok",
    stack: str | None = None,
    address: str | None = None,
) -> uuid.UUID:
    # DEF-10: a managed item is Git-defined (stack and address), so it stays locked as already managed.
    if ownership == "managed":
        stack = stack or "stacks/network"
        address = address or "aws_subnet.app"
    """One inventory item of the target, written directly with a finished run (not through the API)."""
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project["id"],
                target_id=target["id"],
                account_ref="ref-d12",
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
                account_ref="ref-d12",
                region="us-east-1",
                resource_type=resource_type,
                identifier=identifier,
                name="a-name-hint-only",
                source_status=source,
                deployment_status=deployment,
                ownership_status=ownership,
                stack=stack,
                terraform_address=address,
                observed_run_id=run_id,
            )
            .returning(inventory_items.c.id)
        ).scalar_one()
    return uuid.UUID(str(item_id))


def _eligibility(client: Any, slug: str, item_id: uuid.UUID) -> Any:
    return client.get(f"/api/v1/projects/{slug}/inventory/{item_id}/import-eligibility")


def _wait_for_scheduler_not_configured(engine: Engine, target_id: uuid.UUID, timeout: float = 8.0) -> None:
    """The TestClient starts the discovery scheduler. Wait until that run has finished as NotConfigured."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with engine.connect() as conn:
            rows = conn.execute(
                select(discovery_runs.c.status, discovery_runs.c.error_code).where(
                    discovery_runs.c.target_id == target_id,
                    discovery_runs.c.requested_by == "scheduler",
                )
            ).all()
        if rows and all(row.status != "running" for row in rows):
            assert all(row.status == "failed" and row.error_code == "NotConfigured" for row in rows)
            return
        time.sleep(0.1)
    raise AssertionError("the startup scheduler did not finish a NotConfigured run for the seeded target")


# --- T-D12-01: an unmanaged item with a verified identity is eligible ------------------------------------------------


def test_T_D12_01_an_unmanaged_item_with_a_verified_identity_is_eligible(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(app_engine, project, target, identifier=f"subnet-{uid()}")

    with _client(tmp_path, app_engine, user["login"]) as client:
        _wait_for_scheduler_not_configured(app_engine, target["id"])
        response = _eligibility(client, project["slug"], item)
        detail = client.get(f"/api/v1/projects/{project['slug']}/inventory/{item}")
    assert response.status_code == 200, response.text
    assert response.json() == {"item_id": str(item), "status": "eligible", "reason": None, "message": None}
    assert detail.status_code == 200, detail.text
    assert (detail.json()["freshness"], detail.json()["freshness_reason"]) == ("current", None)


@pytest.mark.parametrize(
    ("ownership", "source", "reason"),
    [
        ("unknown", "ok", "ownership_unclear"),
        ("not_verified", "ok", "ownership_unclear"),
        ("unmanaged", "not_run", "source_not_scanned"),
        ("unmanaged", "partial", "source_not_scanned"),
        ("unmanaged", "failed", "source_not_scanned"),
    ],
)
def test_unclear_ownership_or_an_unscanned_source_is_unknown_never_eligible(
    tmp_path: Path, app_engine: Engine, ownership: str, source: str, reason: str
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(app_engine, project, target, identifier=f"subnet-{uid()}", ownership=ownership, source=source)

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("unknown", reason)
    assert body["message"]


# --- T-D12-02: a managed item, in any state, is locked ----------------------------------------------------------------


@pytest.mark.parametrize("deployment", ["deployed", "not_deployed", "unknown", "not_verified"])
def test_T_D12_02_a_managed_item_is_locked_whatever_its_deployment(
    tmp_path: Path, app_engine: Engine, deployment: str
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(app_engine, project, target, identifier=f"subnet-{uid()}", ownership="managed", deployment=deployment)

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("locked", "already_managed")
    assert body["message"]


def test_T_D12_02_a_git_defined_item_is_locked_and_is_not_an_import_path(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(
        app_engine,
        project,
        target,
        identifier=f"tf-{uid()}",
        ownership="managed",
        deployment="not_verified",
        stack=".",
        address="aws_subnet.private",
    )

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("locked", "already_managed")


# --- T-D12-03: two matching identities give unknown -------------------------------------------------------------------


def test_T_D12_03_two_items_with_the_same_identity_are_unknown_for_both(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    first, second = _connected_target(app_engine, project), _connected_target(app_engine, project)
    identifier = f"subnet-{uid()}"
    item_a = _item(app_engine, project, first, identifier=identifier)
    item_b = _item(app_engine, project, second, identifier=identifier)

    with _client(tmp_path, app_engine, user["login"]) as client:
        _wait_for_scheduler_not_configured(app_engine, first["id"])
        _wait_for_scheduler_not_configured(app_engine, second["id"])
        for item in (item_a, item_b):
            body = _eligibility(client, project["slug"], item).json()
            assert (body["status"], body["reason"]) == ("unknown", "ambiguous_identity")


def test_T_D12_03_a_different_resource_type_with_the_same_identifier_is_not_a_match(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    first, second = _connected_target(app_engine, project), _connected_target(app_engine, project)
    identifier = f"id-{uid()}"
    item = _item(app_engine, project, first, identifier=identifier, resource_type="subnet")
    _item(app_engine, project, second, identifier=identifier, resource_type="vpc")

    with _client(tmp_path, app_engine, user["login"]) as client:
        _wait_for_scheduler_not_configured(app_engine, first["id"])
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("eligible", None)


# --- T-D12-04: another project's item is refused as not found ---------------------------------------------------


def test_T_D12_04_an_item_of_another_project_is_not_found_like_an_unknown_one(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    other = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    foreign = _foreign_item(app_engine, other, _connected_target(app_engine, other))

    with _client(tmp_path, app_engine, user["login"]) as client:
        foreign_response = _eligibility(client, project["slug"], foreign)
        unknown_response = _eligibility(client, project["slug"], uuid.uuid4())
    assert foreign_response.status_code == 404
    assert unknown_response.status_code == 404
    assert foreign_response.json() == unknown_response.json()


# --- T-D12-05: no AWS call and no write -------------------------------------------------------------------------------


def _row_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            table.name: int(conn.execute(select(func.count()).select_from(table)).scalar_one())
            for table in metadata.sorted_tables
        }


def test_T_D12_05_the_endpoint_makes_no_aws_call_and_writes_no_state(
    tmp_path: Path, app_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse_aws(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("the import eligibility endpoint must not call AWS")

    monkeypatch.setattr("boto3.Session", refuse_aws)
    monkeypatch.setattr("boto3.client", refuse_aws)
    # The app's startup scheduler may write its own run and events; it is not the endpoint, so it is off here.
    monkeypatch.setattr("app.main.start_scheduler", lambda *_args, **_kwargs: None)
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(app_engine, project, target, identifier=f"subnet-{uid()}")

    with _client(tmp_path, app_engine, user["login"]) as client:
        before = _row_counts(app_engine)  # after startup, before the one request under test
        response = _eligibility(client, project["slug"], item)
        after = _row_counts(app_engine)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "eligible"
    assert after == before


# --- access: a non-member and a target-restricted user get 404 -------------------------------------------------------


def test_T_D12_04_a_non_member_gets_404_on_the_import_eligibility_route(tmp_path: Path, app_engine: Engine) -> None:
    project = make_project(app_engine)
    target = _connected_target(app_engine, project)
    item = _item(app_engine, project, target, identifier=f"subnet-{uid()}")
    outsider = make_user(app_engine, make_project(app_engine), "requester")  # a member of another project only

    with _client(tmp_path, app_engine, outsider["login"]) as client:
        response = _eligibility(client, project["slug"], item)
        unknown = _eligibility(client, project["slug"], uuid.uuid4())
    assert response.status_code == 404
    assert response.json() == unknown.json()


def test_T_D12_04_a_target_restricted_user_gets_404_for_another_targets_item(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    other = make_user(app_engine, project, "requester")
    make_target(app_engine, project, restricted_to=[(user, "requester")])
    hidden = make_target(app_engine, project, restricted_to=[(other, "requester")])
    item = _item(app_engine, project, {"id": hidden["id"]}, identifier=f"subnet-{uid()}")

    with _client(tmp_path, app_engine, user["login"]) as client:
        response = _eligibility(client, project["slug"], item)
        unknown = _eligibility(client, project["slug"], uuid.uuid4())
    assert response.status_code == 404
    assert response.json() == unknown.json()


# --- T-D12-03 (access): only items in targets the caller can read count as a match ------------------------------


def test_T_D12_03_a_match_in_a_hidden_target_is_not_revealed_and_does_not_block(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    other = make_user(app_engine, project, "requester")
    visible = make_target(app_engine, project, restricted_to=[(user, "requester")])
    hidden = make_target(app_engine, project, restricted_to=[(other, "requester")])
    identifier = f"subnet-{uid()}"
    item = _item(app_engine, project, {"id": visible["id"]}, identifier=identifier)
    _item(app_engine, project, {"id": hidden["id"]}, identifier=identifier)

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("eligible", None)


def test_T_D12_03_a_match_in_a_visible_target_is_ambiguous_for_a_restricted_user(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    first = make_target(app_engine, project, restricted_to=[(user, "requester")])
    second = make_target(app_engine, project, restricted_to=[(user, "requester")])
    identifier = f"subnet-{uid()}"
    item = _item(app_engine, project, {"id": first["id"]}, identifier=identifier)
    _item(app_engine, project, {"id": second["id"]}, identifier=identifier)

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert (body["status"], body["reason"]) == ("unknown", "ambiguous_identity")


# --- the fixed messages are exact ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ownership", "source", "deployment", "status", "reason", "message"),
    [
        (
            "managed",
            "ok",
            "deployed",
            "locked",
            "already_managed",
            "this item is already managed by Terraform, so it cannot be imported again",
        ),
        (
            "unknown",
            "ok",
            "unknown",
            "unknown",
            "ownership_unclear",
            "the Terraform ownership of this item is not clear, so it cannot be imported yet",
        ),
        (
            "unmanaged",
            "failed",
            "deployed",
            "unknown",
            "source_not_scanned",
            "the Terraform source of this target has not been scanned, so it cannot be imported yet",
        ),
    ],
)
def test_the_fixed_message_for_each_reason_is_exact(
    tmp_path: Path,
    app_engine: Engine,
    ownership: str,
    source: str,
    deployment: str,
    status: str,
    reason: str,
    message: str,
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    item = _item(
        app_engine,
        project,
        target,
        identifier=f"subnet-{uid()}",
        ownership=ownership,
        source=source,
        deployment=deployment,
    )

    with _client(tmp_path, app_engine, user["login"]) as client:
        body = _eligibility(client, project["slug"], item).json()
    assert body == {"item_id": str(item), "status": status, "reason": reason, "message": message}
