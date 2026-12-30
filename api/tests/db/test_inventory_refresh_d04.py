"""T-D04 on real PostgreSQL 16 (master 7.1, 17.15): a refresh that fails never erases or relabels the last good data, a
stale item is held from import, and the change-impact preview stays inside the project and the caller's targets.

Every run goes through execute_run and every read through the HTTP routes. The AWS collector is a stub (simulated): no
AWS call. The Terraform source is a benign folder written by the test.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, insert, select, update

from app.db.inventory import discovery_runs, inventory_items, request_inventory_refs
from app.db.schema import metadata, platform_events, requests
from app.integrations.aws_discovery import AwsDiscoveryResult, CollectorOutcome, DiscoveredItem
from app.services.inventory import execute_run, sweep_stale_runs
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_inventory_api import _client, _connected_target
from tests.db.test_inventory_stage_d_fixes import _new_run, _no_catalog

SG = "sg-0123456789abcdef0"
SG_OTHER = "sg-0123456789abcdef1"
PROVIDER_TEXT = "arn:aws:iam::999999999999:role/never-shown"
Json = dict[str, Any]

SOURCE_TF = """
provider "aws" {
  region = "us-east-1"
}
resource "aws_security_group" "shared" {
  name = "shared"
}
resource "aws_security_group" "single" {
  name = "single"
}
resource "aws_instance" "one" {
  vpc_security_group_ids = [aws_security_group.shared.id]
}
resource "aws_instance" "two" {
  vpc_security_group_ids = [aws_security_group.shared.id, aws_security_group.single.id]
}
"""


def _groups(*identifiers: str, status: str = "succeeded") -> AwsDiscoveryResult:
    complete = status == "succeeded"
    return AwsDiscoveryResult(
        status=status,
        error_code=None if complete else "AccessDenied",
        items=tuple(DiscoveredItem("security_group", item, "web", "unverified", {}) for item in identifiers),
        outcomes=(CollectorOutcome("security_group", complete, 1 if identifiers or complete else 0, 0, None),),
    )


def _source(tmp_path: Path) -> Path:
    root = tmp_path / f"source-{uid()}"
    root.mkdir()
    (root / "main.tf").write_text(SOURCE_TF, encoding="utf-8")
    return root


def _refresh(
    engine: Engine,
    project: Json,
    target: Json,
    collect: Callable[[], AwsDiscoveryResult],
    source: Path | None = None,
) -> uuid.UUID:
    run_id = _new_run(engine, project, target)
    execute_run(
        engine,
        run_id,
        collect=lambda read_role, region: collect(),
        source=lambda: source,
        catalog_collect=_no_catalog,
    )
    return run_id


def _provider_down() -> AwsDiscoveryResult:
    raise RuntimeError(PROVIDER_TEXT)


def _items(client: Any, project: Json, **params: str) -> list[Json]:
    response = client.get(f"/api/v1/projects/{project['slug']}/inventory", params=params)
    assert response.status_code == 200, response.text
    items: list[Json] = response.json()["items"]
    return items


def _by_identifier(client: Any, project: Json, identifier: str) -> Json:
    (found,) = [item for item in _items(client, project) if item["identifier"] == identifier]
    return found


def _get(client: Any, project: Json, item_id: str, view: str) -> Any:
    return client.get(f"/api/v1/projects/{project['slug']}/inventory/{item_id}/{view}")


def _request(engine: Engine, project: Json, target: Json, user: Json, configuration: Json, **values: Any) -> Json:
    code = f"req-{uid()}"
    with engine.begin() as conn:
        request_id = conn.execute(
            insert(requests)
            .values(
                **{
                    "code": code,
                    "project_id": project["id"],
                    "target_id": target["id"],
                    "origin": "dashboard",
                    "execution_mode": "manual_ide",
                    "operation": "create",
                    "resource_type": "aws_instance",
                    "summary": "D04 fixture",
                    "configuration": configuration,
                    "state": "Pending",
                    "idempotency_key": f"d04-{uid()}",
                    "input_hash": uuid.uuid4().hex * 2,
                    "created_by_user_id": user["id"],
                    **values,
                }
            )
            .returning(requests.c.id)
        ).scalar_one()
    return {"id": request_id, "code": code}


# --- refresh and provider failure: the last good data stays, and it is labelled stale --------------------------------


@pytest.mark.parametrize(
    ("collect", "reason"),
    [(_provider_down, "refresh_failed"), (lambda: _groups(status="partial"), "refresh_incomplete")],
    ids=["provider-failed", "provider-partial"],
)
def test_a_failed_refresh_keeps_the_last_good_row_and_labels_it_stale(
    app_engine: Engine, tmp_path: Path, collect: Callable[[], AwsDiscoveryResult], reason: str
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    source = _source(tmp_path)
    client = _client(tmp_path, app_engine, user["login"])

    _refresh(app_engine, project, target, lambda: _groups(SG), source)
    good = _by_identifier(client, project, SG)
    assert (good["freshness"], good["freshness_reason"]) == ("current", None)

    _refresh(app_engine, project, target, collect)
    after = _by_identifier(client, project, SG)
    assert (after["freshness"], after["freshness_reason"]) == ("stale", reason)
    unchanged = {key: value for key, value in good.items() if not key.startswith("freshness")}
    assert {key: after[key] for key in unchanged} == unchanged  # nothing erased, no newer time, no other status
    assert client.get(f"/api/v1/projects/{project['slug']}/inventory/{good['id']}").json() == after
    runs = client.get(f"/api/v1/projects/{project['slug']}/discovery/runs").text
    assert "arn:" not in runs and "999999999999" not in runs

    _refresh(app_engine, project, target, lambda: _groups(SG), source)
    assert _by_identifier(client, project, SG)["freshness"] == "current"


def test_a_running_refresh_does_not_change_the_label(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, target, lambda: _groups(SG))
    _new_run(app_engine, project, target)
    assert _by_identifier(client, project, SG)["freshness"] == "current"


def test_an_item_the_latest_refresh_did_not_see_is_stale_and_another_target_is_not_affected(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    first, second = _connected_target(app_engine, project), _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, first, lambda: _groups(SG))
    _refresh(app_engine, project, second, lambda: _groups(SG_OTHER))
    _refresh(app_engine, project, first, lambda: _groups())

    gone = _by_identifier(client, project, SG)
    assert (gone["freshness"], gone["freshness_reason"]) == ("stale", "not_seen")
    assert gone["deployment_status"] == "not_deployed"
    assert _by_identifier(client, project, SG_OTHER)["freshness"] == "current"


def test_a_run_that_was_ended_while_it_collected_writes_nothing(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, target, lambda: _groups(SG))
    before = _by_identifier(client, project, SG)

    late = _new_run(app_engine, project, target, started_at=datetime.now(UTC) - timedelta(hours=3))

    def slow() -> AwsDiscoveryResult:
        assert late in sweep_stale_runs(app_engine, datetime.now(UTC), 60)
        return _groups(SG, SG_OTHER)

    execute_run(app_engine, late, collect=lambda role, region: slow(), source=lambda: None, catalog_collect=_no_catalog)

    with app_engine.connect() as conn:
        run = conn.execute(select(discovery_runs).where(discovery_runs.c.id == late)).one()
        events = conn.execute(
            select(func.count())
            .select_from(platform_events)
            .where(platform_events.c.project_id == project["id"], platform_events.c.event_type == "inventory.updated")
        ).scalar_one()
    assert (run.status, run.error_code) == ("failed", "Interrupted")
    assert events == 1  # the first refresh only
    items = _items(client, project)
    assert [item["identifier"] for item in items] == [SG]
    assert items[0]["observed_run_id"] == before["observed_run_id"]
    assert items[0]["freshness"] == "stale"


# --- import-only treatment under stale evidence ----------------------------------------------------------------------


def test_a_stale_aws_item_is_held_from_import_until_a_refresh_sees_it(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    source = _source(tmp_path)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, target, lambda: _groups(SG), source)
    item = _by_identifier(client, project, SG)
    assert item["ownership_status"] == "unmanaged"
    assert _get(client, project, item["id"], "import-eligibility").json()["status"] == "eligible"

    _refresh(app_engine, project, target, _provider_down)
    held = _get(client, project, item["id"], "import-eligibility").json()
    assert (held["status"], held["reason"]) == ("unknown", "stale_evidence")
    assert held["message"]

    _refresh(app_engine, project, target, lambda: _groups(SG), source)
    assert _get(client, project, item["id"], "import-eligibility").json()["status"] == "eligible"


# --- shared security-group impact ------------------------------------------------------------------------------------


def test_a_security_group_named_by_two_resources_is_shared_and_one_user_is_unknown(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, target, lambda: _groups(), _source(tmp_path))
    declared = {item["terraform_address"]: item for item in _items(client, project)}

    shared = _get(client, project, declared["aws_security_group.shared"]["id"], "impact").json()
    assert shared["sharing"] == "shared"
    assert shared["declared_users"] == ["aws_instance.one", "aws_instance.two"]
    assert shared["declared_users_read"] is True
    assert shared["declared_user_count"] == 2
    assert shared["attachments"] == "not_collected"

    single = _get(client, project, declared["aws_security_group.single"]["id"], "impact").json()
    assert (single["sharing"], single["declared_users"], single["declared_users_read"]) == (
        "unknown",
        ["aws_instance.two"],
        True,
    )
    # A type whose users are not read says so. Its empty list alone would look like "nothing uses it".
    instance = _get(client, project, declared["aws_instance.one"]["id"], "impact").json()
    assert (instance["sharing"], instance["declared_users_read"], instance["declared_user_count"]) == (
        "unknown",
        False,
        None,
    )
    assert instance["declared_users"] == []  # the flag, not a null, says the users were not read


def test_impact_lists_open_requests_that_name_the_group_and_nothing_else(app_engine: Engine, tmp_path: Path) -> None:
    project, other = make_project(app_engine), make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target, foreign_target = _connected_target(app_engine, project), _connected_target(app_engine, other)
    client = _client(tmp_path, app_engine, user["login"])
    _refresh(app_engine, project, target, lambda: _groups(SG))
    _refresh(app_engine, other, foreign_target, lambda: _groups(SG))  # the same group id in another project
    item = _by_identifier(client, project, SG)
    config = {"vpc_security_group_ids": [SG]}

    named = _request(app_engine, project, target, user, config)
    _request(app_engine, project, target, user, config, state="Completed")
    _request(app_engine, project, target, user, {"vpc_security_group_ids": [f"{SG}9"]})
    _request(app_engine, other, foreign_target, make_user(app_engine, other, "requester"), config)
    referenced = _request(app_engine, project, target, user, {}, operation="modify", resource_type="aws_security_group")
    with app_engine.begin() as conn:
        conn.execute(
            insert(request_inventory_refs).values(
                project_id=project["id"],
                request_id=referenced["id"],
                target_id=target["id"],
                item_id=uuid.UUID(item["id"]),
                observed_run_id=uuid.UUID(item["observed_run_id"]),
            )
        )

    impact = _get(client, project, item["id"], "impact").json()
    assert {entry["code"] for entry in impact["open_requests"]} == {named["code"], referenced["code"]}
    assert impact["open_request_count"] == 2
    assert impact["other_targets"] == []  # the other project's copy is never mentioned
    assert "configuration" not in impact["open_requests"][0]


# --- no bleed between projects or targets ----------------------------------------------------------------------------


def test_impact_is_404_across_projects_and_silent_about_hidden_targets(app_engine: Engine, tmp_path: Path) -> None:
    project, other = make_project(app_engine), make_project(app_engine)
    user, admin = make_user(app_engine, project, "requester"), make_user(app_engine, project, "admin")
    outsider = make_user(app_engine, other, "requester")
    visible = _connected_target(app_engine, project)
    hidden = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    _refresh(app_engine, project, visible, lambda: _groups(SG))
    _refresh(app_engine, project, hidden, lambda: _groups(SG))
    secret = _request(app_engine, project, hidden, admin, {"vpc_security_group_ids": [SG]})

    client = _client(tmp_path, app_engine, user["login"])
    item = _by_identifier(client, project, SG)
    response = _get(client, project, item["id"], "impact")
    assert response.json()["sharing"] == "unknown"
    assert hidden["key"] not in response.text and secret["code"] not in response.text

    as_admin = _get(_client(tmp_path, app_engine, admin["login"]), project, item["id"], "impact").json()
    assert (as_admin["sharing"], as_admin["other_targets"]) == ("shared", [hidden["key"]])
    assert [entry["code"] for entry in as_admin["open_requests"]] == [secret["code"]]

    foreign = _client(tmp_path, app_engine, outsider["login"])
    for slug_owner in (project, other):  # through the item's project and through the caller's own
        answer = _get(foreign, slug_owner, item["id"], "impact")
        assert answer.status_code == 404
        assert answer.json() == _get(foreign, slug_owner, str(uuid.uuid4()), "impact").json()


def test_a_hidden_target_filter_answers_like_an_unknown_one(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    user, admin = make_user(app_engine, project, "requester"), make_user(app_engine, project, "admin")
    hidden = make_target(app_engine, project, restricted_to=[(admin, "requester")])
    client = _client(tmp_path, app_engine, user["login"])
    url = f"/api/v1/projects/{project['slug']}/inventory"
    refused, unknown = client.get(url, params={"target": hidden["key"]}), client.get(url, params={"target": "no-such"})
    assert refused.status_code == unknown.status_code == 404
    assert refused.json() == unknown.json()


def test_the_impact_route_writes_nothing(app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.main.start_scheduler", lambda *_args, **_kwargs: None)
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    _refresh(app_engine, project, target, lambda: _groups(SG))

    def counts() -> dict[str, int]:
        with app_engine.connect() as conn:
            return {
                table.name: int(conn.execute(select(func.count()).select_from(table)).scalar_one())
                for table in metadata.sorted_tables
            }

    with _client(tmp_path, app_engine, user["login"]) as client:
        item = _by_identifier(client, project, SG)
        before = counts()
        assert _get(client, project, item["id"], "impact").status_code == 200
        assert counts() == before


def test_provenance_carries_the_source_revision(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    user = make_user(app_engine, project, "requester")
    target = _connected_target(app_engine, project)
    run_id = _refresh(app_engine, project, target, lambda: _groups(SG))
    revision = "0123456789abcdef0123456789abcdef01234567"
    with app_engine.begin() as conn:
        conn.execute(
            update(inventory_items).where(inventory_items.c.observed_run_id == run_id).values(source_revision=revision)
        )
    item = _by_identifier(_client(tmp_path, app_engine, user["login"]), project, SG)
    assert (item["source_revision"], item["observed_run_id"]) == (revision, str(run_id))
