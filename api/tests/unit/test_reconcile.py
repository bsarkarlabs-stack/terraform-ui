"""Unit tests for the D.4 reconciliation rules (phase 02d). Pure function: no database, no network, no boto3.
Identifiers are fake placeholders in the shape of AWS IDs."""

from __future__ import annotations

import pytest

from app.discovery.reconcile import (
    RECONCILED_STATUSES,
    AwsObservation,
    ReconciledResource,
    TerraformDeclaration,
    reconcile,
)

SUBNET_ID = "subnet-0000test1"
OTHER_SUBNET_ID = "subnet-0000test2"
TF_SUBNET = TerraformDeclaration(
    resource_type="subnet",
    name="private",
    address="module.net.aws_subnet.private",
    identifier=SUBNET_ID,
)


def _by_address(results: tuple[ReconciledResource, ...]) -> dict[str, ReconciledResource]:
    return {r.address: r for r in results if r.address is not None}


def _aws_only(results: tuple[ReconciledResource, ...]) -> list[ReconciledResource]:
    return [r for r in results if r.origin == "aws"]


def test_T_D4_01_declared_and_found_by_identifier_is_deployed() -> None:
    results = reconcile(
        [TF_SUBNET],
        [AwsObservation("subnet", SUBNET_ID, "sbe-private-a")],
        {"subnet": "succeeded"},
    )
    assert _by_address(results)[TF_SUBNET.address].status == "deployed"
    assert _aws_only(results) == []


def test_T_D4_02_declared_but_absent_after_a_succeeded_scan_is_not_deployed() -> None:
    results = reconcile([TF_SUBNET], [], {"subnet": "succeeded"})
    assert _by_address(results)[TF_SUBNET.address].status == "not_deployed"


@pytest.mark.parametrize("scan_state", ["partial", "failed"])
def test_T_D4_03_declared_but_absent_after_a_partial_or_failed_scan_is_unverified(scan_state: str) -> None:
    results = reconcile([TF_SUBNET], [], {"subnet": scan_state})
    status = _by_address(results)[TF_SUBNET.address].status
    assert status == "unverified"
    assert status != "not_deployed"


def test_T_D4_03_no_scan_result_for_the_type_is_unverified_never_not_deployed() -> None:
    results = reconcile([TF_SUBNET], [], {})
    assert _by_address(results)[TF_SUBNET.address].status == "unverified"


def test_T_D4_04_found_but_not_declared_after_a_succeeded_scan_is_unmanaged() -> None:
    results = reconcile([], [AwsObservation("subnet", OTHER_SUBNET_ID, "hand-made")], {"subnet": "succeeded"})
    (item,) = _aws_only(results)
    assert item.status == "unmanaged"
    assert item.identifier == OTHER_SUBNET_ID
    assert item.address is None


@pytest.mark.parametrize("scan_state", ["partial", "failed"])
def test_T_D4_04_found_but_not_declared_after_a_partial_scan_is_unverified(scan_state: str) -> None:
    results = reconcile([], [AwsObservation("subnet", OTHER_SUBNET_ID)], {"subnet": scan_state})
    assert _aws_only(results)[0].status == "unverified"


@pytest.mark.parametrize(
    "scan_states",
    [{}, {"subnet": "failed"}],
)
def test_T_D4_05_not_declared_and_no_scan_result_is_unverified(scan_states: dict[str, str]) -> None:
    results = reconcile([], [], scan_states)
    assert results == ()

    # An unmatched declaration with no scan result is unverified; an item from a type without a scan is unverified too.
    results = reconcile([], [AwsObservation("subnet", OTHER_SUBNET_ID)], scan_states)
    assert _aws_only(results)[0].status == "unverified"


def test_T_D4_06_any_resource_while_the_run_is_running_is_pending() -> None:
    declared = TerraformDeclaration("subnet", "public", "module.net.aws_subnet.public", identifier=OTHER_SUBNET_ID)
    results = reconcile(
        [TF_SUBNET, declared],
        [AwsObservation("subnet", SUBNET_ID, "sbe-private-a"), AwsObservation("subnet", "subnet-0000test3")],
        {"subnet": "running"},
    )
    assert {r.status for r in results} == {"pending"}
    assert len(results) == 3


def test_ambiguous_name_tag_is_unverified_never_deployed() -> None:
    declared = TerraformDeclaration(
        "subnet", "private", "module.net.aws_subnet.private"
    )  # no identifier: Name fallback
    results = reconcile(
        [declared],
        [
            AwsObservation("subnet", "subnet-0000test1", "private"),
            AwsObservation("subnet", "subnet-0000test2", "private"),
        ],
        {"subnet": "succeeded"},
    )
    declared_result = _by_address(results)[declared.address]
    assert declared_result.status == "unverified"
    assert declared_result.status != "deployed"
    # Both items carry the ambiguous name, so neither is reported as an unmanaged item on its own.
    assert _aws_only(results) == []


def test_unique_name_tag_fallback_is_deployed() -> None:
    declared = TerraformDeclaration("subnet", "private", "module.net.aws_subnet.private")
    results = reconcile(
        [declared],
        [AwsObservation("subnet", "subnet-0000test1", "private")],
        {"subnet": "succeeded"},
    )
    matched = _by_address(results)[declared.address]
    assert matched.status == "deployed"
    assert matched.identifier == "subnet-0000test1"


def test_partial_scan_never_yields_deployed_or_not_deployed() -> None:
    results = reconcile(
        [TF_SUBNET, TerraformDeclaration("subnet", "gone", "module.net.aws_subnet.gone", identifier=OTHER_SUBNET_ID)],
        [AwsObservation("subnet", SUBNET_ID, "sbe-private-a"), AwsObservation("subnet", "subnet-0000test3")],
        {"subnet": "partial"},
    )
    statuses = [r.status for r in results]
    assert "deployed" not in statuses
    assert "not_deployed" not in statuses
    by_address = _by_address(results)
    assert by_address[TF_SUBNET.address].status == "unverified"
    assert by_address["module.net.aws_subnet.gone"].status == "unverified"
    assert [r.status for r in _aws_only(results)] == ["unverified"]


def test_every_status_is_one_of_the_five_reconciled_states() -> None:
    results = reconcile(
        [TF_SUBNET],
        [AwsObservation("subnet", "subnet-0000test3")],
        {"subnet": "succeeded"},
    )
    assert {r.status for r in results} <= RECONCILED_STATUSES


def test_unknown_scan_state_is_refused() -> None:
    with pytest.raises(ValueError, match="scan state"):
        reconcile([TF_SUBNET], [], {"subnet": "done"})
