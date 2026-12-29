"""Unit tests for the D.4 reconciliation rules (phase 02d). Pure function: no database, no network, no boto3.
Identifiers and references are fake placeholders in the shape of AWS identifiers."""

from __future__ import annotations

import dataclasses

import pytest

from app.discovery.reconcile import (
    DEPLOYMENT_STATUSES,
    OWNERSHIP_STATUSES,
    SOURCE_STATUSES,
    AwsObservation,
    AwsScan,
    ReconciledResource,
    ReconcileScope,
    TerraformDeclaration,
    reconcile,
)

SCOPE = ReconcileScope(project_id="proj-demo", target_id="unified-uat", account_ref="acct-ref-uat", region="us-east-1")
OTHER_REGION_SCOPE = ReconcileScope(
    project_id="proj-demo", target_id="unified-uat", account_ref="acct-ref-uat", region="us-west-2"
)
OTHER_TARGET_SCOPE = ReconcileScope(
    project_id="proj-demo", target_id="client-staging", account_ref="acct-ref-stg", region="us-east-1"
)
SUBNET_ID = "subnet-0000test1"
OTHER_SUBNET_ID = "subnet-0000test2"
ADDRESS = "module.net.aws_subnet.private"


def decl(
    *,
    identifier: str | None = SUBNET_ID,
    name: str = "private",
    stack: str = "network",
    address: str = ADDRESS,
    scope: ReconcileScope = SCOPE,
) -> TerraformDeclaration:
    return TerraformDeclaration(
        scope=scope, stack=stack, resource_type="subnet", name=name, address=address, identifier=identifier
    )


def obs(identifier: str, name: str | None = None, *, scope: ReconcileScope = SCOPE) -> AwsObservation:
    return AwsObservation(scope=scope, resource_type="subnet", identifier=identifier, name=name)


def run(
    declarations: list[TerraformDeclaration],
    observations: list[AwsObservation],
    aws_states: dict[str, str],
    source_scan: dict[str, str],
    *,
    scan_scope: ReconcileScope = SCOPE,
) -> tuple[ReconciledResource, ...]:
    return reconcile(SCOPE, declarations, observations, AwsScan(scope=scan_scope, states=aws_states), source_scan)


def _tf(results: tuple[ReconciledResource, ...]) -> ReconciledResource:
    (row,) = [r for r in results if r.origin == "terraform"]
    return row


def _aws(results: tuple[ReconciledResource, ...]) -> list[ReconciledResource]:
    return [r for r in results if r.origin == "aws"]


# ---------------------------------------------------------------------------------------------------------------------
# The six table rows, with the three separate status fields (T-D4-01 to T-D4-06)


def test_T_D4_01_verified_identity_found_after_a_succeeded_scan_is_deployed_and_managed() -> None:
    results = run([decl()], [obs(SUBNET_ID, "sbe-private-a")], {"subnet": "succeeded"}, {"network": "ok"})
    row = _tf(results)
    assert row.identifier == SUBNET_ID
    assert (row.source_status, row.deployment_status, row.ownership_status) == ("ok", "deployed", "managed")
    assert _aws(results) == []


def test_T_D4_02_verified_identity_absent_after_a_covering_succeeded_scan_with_ok_source_is_not_deployed() -> None:
    row = _tf(run([decl()], [], {"subnet": "succeeded"}, {"network": "ok"}))
    assert (row.source_status, row.deployment_status, row.ownership_status) == ("ok", "not_deployed", "managed")


def test_T_D4_02a_name_tag_only_declaration_absent_is_not_verified_never_not_deployed() -> None:
    row = _tf(run([decl(identifier=None)], [], {"subnet": "succeeded"}, {"network": "ok"}))
    assert row.deployment_status == "not_verified"
    assert row.deployment_status != "not_deployed"


@pytest.mark.parametrize(
    ("aws_states", "source_scan", "expected"),
    [
        ({"subnet": "failed"}, {"network": "ok"}, "unknown"),
        ({}, {"network": "ok"}, "unknown"),
        ({"subnet": "partial"}, {"network": "ok"}, "not_verified"),
        ({"subnet": "succeeded"}, {"network": "failed"}, "not_verified"),
        ({"subnet": "succeeded"}, {}, "not_verified"),
        ({"subnet": "succeeded"}, {"network": "partial"}, "not_verified"),
    ],
)
def test_T_D4_03_absence_is_never_not_deployed_unless_every_condition_holds(
    aws_states: dict[str, str], source_scan: dict[str, str], expected: str
) -> None:
    row = _tf(run([decl()], [], aws_states, source_scan))
    assert row.deployment_status == expected
    assert row.deployment_status != "not_deployed"


def test_T_D4_04_found_but_not_declared_after_a_succeeded_scan_with_ok_sources_is_unmanaged() -> None:
    results = run([], [obs(OTHER_SUBNET_ID, "hand-made")], {"subnet": "succeeded"}, {"network": "ok"})
    (item,) = _aws(results)
    assert item.identifier == OTHER_SUBNET_ID
    assert item.address is None
    assert (item.source_status, item.deployment_status, item.ownership_status) == ("ok", "deployed", "unmanaged")


def test_T_D4_04_found_but_not_declared_after_a_partial_scan_is_not_verified() -> None:
    results = run([], [obs(OTHER_SUBNET_ID)], {"subnet": "partial"}, {"network": "ok"})
    (item,) = _aws(results)
    assert (item.deployment_status, item.ownership_status) == ("not_verified", "not_verified")


def test_T_D4_05_declaration_with_no_scan_result_is_unknown_and_its_stack_without_a_source_is_not_run() -> None:
    row = _tf(run([decl()], [], {}, {}))
    assert row.deployment_status == "unknown"
    assert row.source_status == "not_run"
    assert row.ownership_status == "managed"


def test_T_D4_05_nothing_declared_and_nothing_found_gives_no_rows() -> None:
    assert run([], [], {}, {}) == ()


def test_T_D4_06_every_field_is_pending_while_the_run_is_running() -> None:
    results = run(
        [decl(), decl(identifier=OTHER_SUBNET_ID, address="module.net.aws_subnet.public", name="public")],
        [obs(SUBNET_ID, "sbe-private-a"), obs("subnet-0000test3")],
        {"subnet": "running"},
        {"network": "ok"},
    )
    assert len(results) == 3
    for row in results:
        assert (row.source_status, row.deployment_status, row.ownership_status) == ("pending",) * 3


# ---------------------------------------------------------------------------------------------------------------------
# Rule tests


def test_three_status_fields_are_separate_attributes_with_their_own_vocabularies() -> None:
    fields = {f.name for f in dataclasses.fields(ReconciledResource)}
    assert {"source_status", "deployment_status", "ownership_status"} <= fields
    assert "status" not in fields

    row = _tf(run([decl()], [obs(SUBNET_ID)], {"subnet": "succeeded"}, {"network": "partial"}))
    assert (row.source_status, row.deployment_status, row.ownership_status) == ("partial", "deployed", "managed")
    assert row.source_status in SOURCE_STATUSES
    assert row.deployment_status in DEPLOYMENT_STATUSES
    assert row.ownership_status in OWNERSHIP_STATUSES


def test_rule_2_succeeded_scan_of_a_different_region_gives_not_verified_not_not_deployed() -> None:
    row = _tf(run([decl()], [], {"subnet": "succeeded"}, {"network": "ok"}, scan_scope=OTHER_REGION_SCOPE))
    assert row.deployment_status == "not_verified"
    assert row.deployment_status != "not_deployed"


def test_rule_2_succeeded_scan_of_a_different_target_gives_not_verified_not_not_deployed() -> None:
    row = _tf(run([decl()], [], {"subnet": "succeeded"}, {"network": "ok"}, scan_scope=OTHER_TARGET_SCOPE))
    assert row.deployment_status == "not_verified"


def test_rule_1_partial_scan_match_is_not_verified_never_deployed() -> None:
    row = _tf(run([decl()], [obs(SUBNET_ID)], {"subnet": "partial"}, {"network": "ok"}))
    assert row.deployment_status == "not_verified"


def test_rule_4_tag_name_unique_match_is_at_most_not_verified_never_deployed() -> None:
    results = run(
        [decl(identifier=None, name="private")],
        [obs(SUBNET_ID, "private")],
        {"subnet": "succeeded"},
        {"network": "ok"},
    )
    row = _tf(results)
    (item,) = _aws(results)
    assert row.deployment_status == "not_verified"
    assert (item.deployment_status, item.ownership_status) == ("not_verified", "not_verified")
    assert "deployed" not in {r.deployment_status for r in results}


def test_rule_5_ambiguous_name_tag_is_not_verified_never_deployed() -> None:
    results = run(
        [decl(identifier=None, name="private")],
        [obs(SUBNET_ID, "private"), obs(OTHER_SUBNET_ID, "private")],
        {"subnet": "succeeded"},
        {"network": "ok"},
    )
    assert _tf(results).deployment_status == "not_verified"
    aws_rows = _aws(results)
    assert len(aws_rows) == 2
    assert {(r.deployment_status, r.ownership_status) for r in aws_rows} == {("not_verified", "not_verified")}
    assert "deployed" not in {r.deployment_status for r in results}


def test_rule_2_one_cloud_identifier_claimed_by_two_declarations_is_not_verified() -> None:
    results = run(
        [decl(stack="network"), decl(stack="app", address="module.app.aws_subnet.private")],
        [obs(SUBNET_ID, "sbe-private-a")],
        {"subnet": "succeeded"},
        {"network": "ok", "app": "ok"},
    )
    rows = [r for r in results if r.origin == "terraform"]
    assert len(rows) == 2
    assert {r.deployment_status for r in rows} == {"not_verified"}
    assert "deployed" not in {r.deployment_status for r in results}


@pytest.mark.parametrize(
    "source_scan",
    [{}, {"network": "failed"}, {"network": "not_run"}, {"network": "ok", "app": "failed"}],
)
def test_rule_4_source_unavailable_or_failed_makes_ownership_unknown_never_unmanaged(
    source_scan: dict[str, str],
) -> None:
    results = run([], [obs(OTHER_SUBNET_ID, "hand-made")], {"subnet": "succeeded"}, source_scan)
    (item,) = _aws(results)
    assert item.ownership_status == "unknown"
    assert item.ownership_status != "unmanaged"


def test_rule_4_partial_source_makes_ownership_not_verified() -> None:
    results = run([], [obs(OTHER_SUBNET_ID)], {"subnet": "succeeded"}, {"network": "partial"})
    assert _aws(results)[0].ownership_status == "not_verified"


def test_rule_4_source_unavailable_does_not_change_the_ownership_of_a_declared_resource() -> None:
    row = _tf(run([decl()], [obs(SUBNET_ID)], {"subnet": "succeeded"}, {"network": "failed"}))
    assert row.ownership_status == "managed"
    assert row.source_status == "failed"


def test_rule_5_running_scan_gives_pending_on_all_three_fields_for_unmatched_items_too() -> None:
    results = run([], [obs(OTHER_SUBNET_ID)], {"subnet": "running"}, {"network": "ok"})
    (item,) = _aws(results)
    assert (item.source_status, item.deployment_status, item.ownership_status) == ("pending",) * 3


def test_scope_is_checked_so_another_target_cannot_be_matched() -> None:
    with pytest.raises(ValueError, match="outside the reconcile scope"):
        run([decl()], [obs(SUBNET_ID, scope=OTHER_TARGET_SCOPE)], {"subnet": "succeeded"}, {"network": "ok"})
    with pytest.raises(ValueError, match="outside the reconcile scope"):
        run([decl(scope=OTHER_TARGET_SCOPE)], [], {"subnet": "succeeded"}, {"network": "ok"})


def test_unknown_scan_states_are_refused_for_both_scans() -> None:
    with pytest.raises(ValueError, match="AWS scan state"):
        run([], [], {"subnet": "done"}, {})
    with pytest.raises(ValueError, match="source scan state"):
        run([], [], {}, {"network": "succeeded"})


def test_rows_keep_stack_and_address_and_only_the_allowlisted_fields() -> None:
    row = _tf(run([decl()], [], {"subnet": "succeeded"}, {"network": "ok"}))
    assert row.stack == "network"
    assert row.address == ADDRESS
    assert {f.name for f in dataclasses.fields(ReconciledResource)} == {
        "origin",
        "resource_type",
        "stack",
        "address",
        "identifier",
        "source_status",
        "deployment_status",
        "ownership_status",
    }


# ---------------------------------------------------------------------------------------------------------------------
# DEF-10 regression: a name or tag match alone never yields Deployed or Managed (owner decision H1, 29 Dec 2026).
# A declaration has no verified identifier in Stage D (services/inventory.py sets identifier=None), so only the Name tag
# links it to AWS. The Name tag is a hint, never identity.


@pytest.mark.parametrize(
    ("aws_items", "aws_state", "scan_scope"),
    [
        ([obs(SUBNET_ID, "private")], "succeeded", SCOPE),  # unique Name match after a covering succeeded scan
        ([obs(SUBNET_ID, "private"), obs(OTHER_SUBNET_ID, "private")], "succeeded", SCOPE),  # ambiguous Name match
        ([obs(SUBNET_ID, "private")], "partial", SCOPE),  # Name match after a partial scan
        ([obs(SUBNET_ID, "private")], "succeeded", OTHER_REGION_SCOPE),  # Name match, scan of another region
        ([obs(SUBNET_ID, "private")], "running", SCOPE),  # Name match while the scan is running
    ],
)
def test_name_match_alone_never_gives_deployed_or_managed(
    aws_items: list[AwsObservation], aws_state: str, scan_scope: ReconcileScope
) -> None:
    results = run(
        [decl(identifier=None, name="private")],
        aws_items,
        {"subnet": aws_state},
        {"network": "ok"},
        scan_scope=scan_scope,
    )
    row = _tf(results)
    assert row.deployment_status in {"not_verified", "pending"}
    assert row.deployment_status != "deployed"
    for item in _aws(results):
        assert item.deployment_status != "deployed"
        assert item.ownership_status != "managed"
    assert "deployed" not in {r.deployment_status for r in results}


def test_name_match_on_a_found_item_never_makes_it_managed() -> None:
    # Found in AWS, not declared: the Name tag matches a declared Name, but the item stays unmanaged or not verified.
    results = run(
        [decl(identifier=None, name="private")],
        [obs(OTHER_SUBNET_ID, "private")],
        {"subnet": "succeeded"},
        {"network": "ok"},
    )
    (item,) = _aws(results)
    assert item.ownership_status != "managed"
    assert item.deployment_status != "deployed"
    assert (item.deployment_status, item.ownership_status) == ("not_verified", "not_verified")


def test_tag_only_item_with_no_declaration_is_never_managed() -> None:
    # No declaration at all: a Name tag cannot make an item Terraform-managed, whatever the name says.
    results = run([], [obs(OTHER_SUBNET_ID, "private")], {"subnet": "succeeded"}, {"network": "ok"})
    (item,) = _aws(results)
    assert item.ownership_status == "unmanaged"
    assert item.ownership_status != "managed"
