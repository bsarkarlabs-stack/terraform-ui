"""Unit tests for the Stage D inventory fixes (phase 02d): B6, B7, B12 (service side), R1, R5, R6, R7.

Host-only: no database, no network, no AWS. The run tests replace the database reads and writes of execute_run with
stubs, so the rules in the service run unchanged. The account-ID shape is a generated placeholder (nine digits
repeated), never a real or moto account number.
"""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import HTTPException
from sqlalchemy import Engine

from app.discovery.reconcile import ReconcileScope
from app.integrations import aws_discovery as ad
from app.integrations.aws_discovery import AwsDiscoveryResult, DiscoveredItem
from app.integrations.interfaces import NotConfiguredError
from app.routers import inventory_api
from app.services import inventory, inventory_scheduler
from app.services.inventory import SourceFacts
from app.services.inventory_scheduler import DiscoveryScheduler

NOW = datetime(2030, 3, 1, 12, 7, tzinfo=UTC)
FAKE_ENGINE = cast(Engine, object())  # every database read in execute_run is replaced by a stub in these tests
ACCOUNT_SHAPE = "9" * 12  # a placeholder with the shape of an account ID; it is not one
ACCOUNT_SHAPE_HYPHENATED = "9999-9999-9999"


def _empty_result(status: str = "succeeded", error_code: str | None = None) -> AwsDiscoveryResult:
    return AwsDiscoveryResult(status=status, error_code=error_code, items=(), outcomes=())


def _ok(read_role: str | None, region: str) -> AwsDiscoveryResult:
    return _empty_result()


def _run_row(project_id: uuid.UUID, target_id: uuid.UUID, status: str = "running") -> SimpleNamespace:
    return SimpleNamespace(
        project_id=project_id,
        target_id=target_id,
        account_ref="ref-test",
        region="us-east-1",
        status=status,
    )


class _Store:
    """Stands in for the run rows: loads them, and records what _finish was asked to write."""

    def __init__(self, runs: dict[uuid.UUID, SimpleNamespace]) -> None:
        self.runs = runs
        self.finished: list[tuple[uuid.UUID, dict[str, Any]]] = []
        self.sources: list[tuple[str, Any]] = []


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> _Store:
    holder = _Store({})

    def fake_load(engine: Engine, run_id: uuid.UUID) -> tuple[Any, None] | None:
        row = holder.runs.get(run_id)
        return None if row is None else (row, None)

    def fake_finish(engine: Engine, run_id: uuid.UUID, **kwargs: Any) -> None:
        holder.finished.append((run_id, kwargs))

    def fake_source_facts(scope: ReconcileScope, root: Any) -> SourceFacts:
        holder.sources.append((scope.project_id, root))
        return SourceFacts()

    monkeypatch.setattr(inventory, "_load_run", fake_load)
    monkeypatch.setattr(inventory, "_finish", fake_finish)
    monkeypatch.setattr(inventory, "_source_facts", fake_source_facts)
    return holder


# ---------------------------------------------------------------------------------------------------------------------
# B6: the Terraform source is the project's own, never the global one for a connected project


def test_B6_a_connected_project_never_gets_the_global_source(tmp_path: Any) -> None:
    environ = {"APP_ENV": "local", "SBE_SOURCE_REPO": str(tmp_path / "global-sample")}

    assert inventory.source_root_for_project(True, environ) is None


def test_B6_an_unconnected_project_gets_the_local_default_only_in_the_local_setting(tmp_path: Any) -> None:
    global_path = tmp_path / "global-sample"

    local = inventory.source_root_for_project(False, {"APP_ENV": "local", "SBE_SOURCE_REPO": str(global_path)})
    production = inventory.source_root_for_project(
        False, {"APP_ENV": "production", "SBE_SOURCE_REPO": str(global_path)}
    )

    assert local == global_path
    assert production is None


def test_B6_two_projects_use_two_different_sources(
    monkeypatch: pytest.MonkeyPatch, store: _Store, tmp_path: Any
) -> None:
    project_a, project_b = uuid.uuid4(), uuid.uuid4()
    run_a, run_b = uuid.uuid4(), uuid.uuid4()
    store.runs = {run_a: _run_row(project_a, uuid.uuid4()), run_b: _run_row(project_b, uuid.uuid4())}
    roots = {project_a: tmp_path / "project-a-src", project_b: tmp_path / "project-b-src"}
    resolved: list[uuid.UUID] = []

    def project_root(engine: Engine, project_id: uuid.UUID) -> Any:
        resolved.append(project_id)
        return roots[project_id]

    monkeypatch.setattr(inventory, "project_source_root", project_root)

    inventory.execute_run(FAKE_ENGINE, run_a, collect=_ok)
    inventory.execute_run(FAKE_ENGINE, run_b, collect=_ok)

    assert resolved == [project_a, project_b]
    assert dict(store.sources) == {str(project_a): roots[project_a], str(project_b): roots[project_b]}
    assert roots[project_a] != roots[project_b]


def test_B6_an_explicit_source_override_still_wins(store: _Store, tmp_path: Any) -> None:
    run_id = uuid.uuid4()
    store.runs = {run_id: _run_row(uuid.uuid4(), uuid.uuid4())}

    inventory.execute_run(FAKE_ENGINE, run_id, collect=_ok, source=lambda: tmp_path)

    assert store.sources[0][1] == tmp_path


# ---------------------------------------------------------------------------------------------------------------------
# B7: a succeeded scan of a type retires the AWS-only rows of that type that it did not see


def _row(identifier: str, resource_type: str = "subnet") -> tuple[uuid.UUID, str, str]:
    return (uuid.uuid4(), resource_type, identifier)


def test_B7_an_unseen_aws_row_of_a_covered_type_is_retired() -> None:
    gone = _row("subnet-0000gone")
    kept = _row("subnet-0000kept")

    retire = inventory.unseen_aws_rows_to_retire([gone, kept], frozenset({"subnet"}), {("subnet", "subnet-0000kept")})

    assert retire == [gone[0]]


def test_B7_rows_of_a_type_that_was_not_covered_are_left_alone() -> None:
    partial_type = _row("vpc-0000unseen", resource_type="vpc")

    retire = inventory.unseen_aws_rows_to_retire([partial_type], frozenset({"subnet"}), set())

    assert retire == []


def test_B7_a_row_is_kept_only_when_its_own_type_and_identifier_were_seen() -> None:
    subnet = _row("shared-0000id", resource_type="subnet")
    route_table = _row("shared-0000id", resource_type="route_table")

    retire = inventory.unseen_aws_rows_to_retire(
        [subnet, route_table], frozenset({"subnet", "route_table"}), {("subnet", "shared-0000id")}
    )

    assert retire == [route_table[0]]


# ---------------------------------------------------------------------------------------------------------------------
# R1: one lock per target and a bounded collector call


def test_R1_a_hung_collector_blocks_only_its_own_target(store: _Store) -> None:
    project = uuid.uuid4()
    target_a, target_b = uuid.uuid4(), uuid.uuid4()
    run_a, run_b = uuid.uuid4(), uuid.uuid4()
    store.runs = {run_a: _run_row(project, target_a), run_b: _run_row(project, target_b)}
    entered = threading.Event()
    release = threading.Event()

    def hung(read_role: str | None, region: str) -> AwsDiscoveryResult:
        entered.set()
        release.wait(10)
        return _empty_result()

    first = threading.Thread(
        target=inventory.execute_run,
        args=(FAKE_ENGINE, run_a),
        kwargs={"collect": hung, "source": lambda: None, "collect_timeout": 30.0},
    )
    first.start()
    try:
        assert entered.wait(5), "the hung collector never started"
        second = threading.Thread(
            target=inventory.execute_run, args=(FAKE_ENGINE, run_b), kwargs={"collect": _ok, "source": lambda: None}
        )
        second.start()
        second.join(5)
        assert not second.is_alive(), "another target was blocked by the hung collector"
        assert [run_id for run_id, _ in store.finished] == [run_b]
    finally:
        release.set()
        first.join(5)


def test_R1_a_collector_that_never_returns_fails_the_run_with_timeout(store: _Store) -> None:
    run_id = uuid.uuid4()
    store.runs = {run_id: _run_row(uuid.uuid4(), uuid.uuid4())}
    release = threading.Event()

    def never(read_role: str | None, region: str) -> AwsDiscoveryResult:
        release.wait(10)
        return _empty_result()

    try:
        inventory.execute_run(FAKE_ENGINE, run_id, collect=never, source=lambda: None, collect_timeout=0.05)
    finally:
        release.set()

    (finished_id, kwargs) = store.finished[0]
    assert finished_id == run_id
    assert kwargs["status"] == "failed"
    assert kwargs["error_code"] == "Timeout"
    assert kwargs["items"] is None


def test_R1_the_target_is_free_again_after_a_timeout(store: _Store) -> None:
    project, target = uuid.uuid4(), uuid.uuid4()
    timed_out, next_run = uuid.uuid4(), uuid.uuid4()
    store.runs = {timed_out: _run_row(project, target), next_run: _run_row(project, target)}
    release = threading.Event()

    def never(read_role: str | None, region: str) -> AwsDiscoveryResult:
        release.wait(10)
        return _empty_result()

    try:
        inventory.execute_run(FAKE_ENGINE, timed_out, collect=never, source=lambda: None, collect_timeout=0.05)
    finally:
        release.set()
    inventory.execute_run(FAKE_ENGINE, next_run, collect=_ok, source=lambda: None)

    assert [run_id for run_id, _ in store.finished] == [timed_out, next_run]
    assert store.finished[1][1]["status"] == "succeeded"


@pytest.mark.parametrize(
    ("exc", "code"),
    [(NotConfiguredError("x"), "NotConfigured"), (RuntimeError("secret detail"), "InternalError")],
)
def test_R1_collector_failures_are_still_recorded_by_code_only(store: _Store, exc: Exception, code: str) -> None:
    run_id = uuid.uuid4()
    store.runs = {run_id: _run_row(uuid.uuid4(), uuid.uuid4())}

    def failing(read_role: str | None, region: str) -> AwsDiscoveryResult:
        raise exc

    inventory.execute_run(FAKE_ENGINE, run_id, collect=failing, source=lambda: None)

    kwargs = store.finished[0][1]
    assert kwargs["status"] == "failed"
    assert kwargs["error_code"] == code
    assert "secret detail" not in repr(kwargs)


# ---------------------------------------------------------------------------------------------------------------------
# R5: a caller key with the scheduler prefix is refused before anything is written


def test_R5_a_caller_key_with_the_scheduler_prefix_is_refused_with_400() -> None:
    assert inventory.SCHEDULER_KEY_PREFIX == "slot:"
    with pytest.raises(HTTPException) as refused:
        inventory_api.start_discovery_run(
            inventory_api.RunIn(target="uat"),
            request=cast(Any, None),
            response=cast(Any, None),
            background=cast(Any, None),
            idempotency_key="slot:" + str(uuid.uuid4()),
            ctx=cast(Any, None),
        )

    assert refused.value.status_code == 400


# ---------------------------------------------------------------------------------------------------------------------
# R6: runs still `running` after N minutes are swept; the scheduler sweeps on every tick, before it starts runs


def test_R6_the_stale_cutoff_is_now_minus_the_configured_minutes() -> None:
    assert inventory.stale_before(NOW, 45) == NOW - timedelta(minutes=45)


def test_R6_the_scheduler_sweeps_before_it_starts_this_slots_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, datetime, int]] = []

    def sweep(engine: Engine, now: datetime, minutes: int) -> list[uuid.UUID]:
        calls.append(("sweep", now, minutes))
        return []

    def start(engine: Engine, now: datetime, minutes: int) -> list[uuid.UUID]:
        calls.append(("start", now, minutes))
        return []

    monkeypatch.setattr(inventory_scheduler, "sweep_stale_runs", sweep)
    monkeypatch.setattr(inventory_scheduler, "start_scheduled_runs", start)

    DiscoveryScheduler(FAKE_ENGINE, 60, clock=lambda: NOW, stale_minutes=45).run_once()

    assert calls == [("sweep", NOW, 45), ("start", NOW, 60)]


def test_R6_a_non_positive_stale_threshold_is_refused() -> None:
    with pytest.raises(ValueError):
        DiscoveryScheduler(FAKE_ENGINE, 60, stale_minutes=0)


def test_R6_the_default_threshold_is_well_above_the_collector_timeout() -> None:
    assert inventory.STALE_RUN_MINUTES * 60 > inventory.COLLECT_TIMEOUT_SECONDS * 2


# ---------------------------------------------------------------------------------------------------------------------
# R7: an account-ID shape in any name is dropped; identifiers are not names and are never checked


def _account_names() -> list[str]:
    return [ACCOUNT_SHAPE, ACCOUNT_SHAPE_HYPHENATED, f"prod-{ACCOUNT_SHAPE}", f"{ACCOUNT_SHAPE} web"]


@pytest.mark.parametrize("name", _account_names())
def test_R7_a_name_tag_with_an_account_shape_is_dropped_and_the_item_kept(name: str) -> None:
    item = ad._vpc(
        {
            "VpcId": "vpc-0123456789abcdef0",
            "CidrBlock": "10.0.0.0/16",
            "Tags": [{"Key": "Name", "Value": name}],
        }
    )

    assert item is not None
    assert item.name is None
    assert item.identifier == "vpc-0123456789abcdef0"


def test_R7_an_ami_name_with_an_account_shape_is_dropped() -> None:
    item = ad._ami({"ImageId": "ami-0123456789abcdef0", "Name": f"sbe-app-{ACCOUNT_SHAPE}"})

    assert item is not None and item.name is None and item.identifier == "ami-0123456789abcdef0"


def test_R7_a_security_group_name_with_an_account_shape_is_dropped() -> None:
    item = ad._security_group({"GroupId": "sg-0123456789abcdef0", "GroupName": f"web-{ACCOUNT_SHAPE_HYPHENATED}"})

    assert item is not None and item.name is None and item.identifier == "sg-0123456789abcdef0"


def test_R7_a_key_pair_name_with_an_account_shape_is_dropped_and_the_pair_kept() -> None:
    item = ad._key_pair({"KeyPairId": "key-0123456789abcdef0", "KeyName": f"deploy-{ACCOUNT_SHAPE}"})

    assert item is not None and item.name is None and item.identifier == "key-0123456789abcdef0"


def test_R7_a_role_name_with_an_account_shape_is_dropped_and_the_profile_kept() -> None:
    item = ad._instance_profile(
        {"InstanceProfileName": "sbe-app-profile", "Roles": [{"RoleName": f"role-{ACCOUNT_SHAPE}"}]}
    )

    assert item is not None
    assert item.identifier == "sbe-app-profile"
    assert item.attributes == {}


def test_R7_an_instance_profile_whose_name_is_the_account_shape_is_refused() -> None:
    assert ad._instance_profile({"InstanceProfileName": ACCOUNT_SHAPE, "Roles": []}) is None


def test_R7_a_name_with_eleven_digits_or_a_thirteen_digit_run_is_kept() -> None:
    eleven = "9" * 11
    thirteen = "9" * 13

    assert ad._clean_name(eleven) == eleven
    assert ad._clean_name(thirteen) == thirteen


def test_R7_identifiers_with_twelve_digits_in_a_row_are_not_dropped() -> None:
    # A valid hex ID that contains twelve digits in a row (built here, so no such literal is committed).
    hex_identifier = f"vpc-{ACCOUNT_SHAPE}abcd"
    item = ad._subnet(
        {
            "SubnetId": f"subnet-{ACCOUNT_SHAPE}abcd",
            "VpcId": hex_identifier,
            "CidrBlock": "10.20.1.0/24",
            "AvailabilityZone": "us-east-1a",
        }
    )

    assert item is not None
    assert item.identifier == f"subnet-{ACCOUNT_SHAPE}abcd"
    assert item.attributes["vpc_id"] == hex_identifier


def test_R7_discovered_item_refuses_an_account_shape_in_its_name() -> None:
    with pytest.raises(ValueError, match="account-ID"):
        DiscoveredItem("ami", "ami-0123456789abcdef0", f"sbe-{ACCOUNT_SHAPE}", "unmanaged", {})
    with pytest.raises(ValueError, match="account-ID"):
        DiscoveredItem(
            "instance_profile", "sbe-app-profile", "sbe-app-profile", "unmanaged", {"role_name": ACCOUNT_SHAPE}
        )


def test_R7_a_clean_name_is_kept_as_it_is() -> None:
    item = ad._ami({"ImageId": "ami-0123456789abcdef0", "Name": "sbe-app-2026"})

    assert item is not None and item.name == "sbe-app-2026"
