"""DEF-10: the verified-identity gate (app.domain.inventory_verification). Pure, no database, no network.

Owner rule (docs/decisions.md item 8, S4 option D): Deployed and Managed are shown only with verified identity evidence.
Otherwise the status is not_verified. Names and tags are hints only and never reach the gate.
The matrix test covers every combination of the stored fields and the observing run status.
"""

from __future__ import annotations

import itertools

import pytest

from app.domain.inventory_verification import (
    NO_VERIFIED_IDENTITY,
    NOT_VERIFIED,
    RUN_NOT_SUCCEEDED,
    effective_status,
)

RUN_STATUSES = (None, "running", "succeeded", "failed", "partial")
DEPLOYMENTS = ("deployed", "not_deployed", "unknown", "not_verified", "pending")
OWNERSHIPS = ("managed", "unmanaged", "unknown", "not_verified", "pending")
SOURCES = ("ok", "partial", "failed", "not_run", "pending")
LINKAGES = (("stack", "aws_subnet.app"), (None, None), ("stack", None), (None, "aws_subnet.app"))


def _gate(
    deployment: str = "deployed",
    ownership: str = "managed",
    source: str = "ok",
    stack: str | None = "network",
    address: str | None = "aws_subnet.app",
    run: str | None = "succeeded",
):
    return effective_status(
        deployment_status=deployment,
        ownership_status=ownership,
        source_status=source,
        stack=stack,
        terraform_address=address,
        run_status=run,
    )


@pytest.mark.parametrize(
    ("kwargs", "deployment", "deployment_reason", "ownership", "ownership_reason"),
    [
        # Deployed needs a succeeded observing run. The stored value alone is not evidence.
        ({"run": "succeeded"}, "deployed", None, "managed", None),
        ({"run": "partial"}, NOT_VERIFIED, RUN_NOT_SUCCEEDED, "managed", None),
        ({"run": None}, NOT_VERIFIED, RUN_NOT_SUCCEEDED, "managed", None),
        # Managed is the Terraform identity (Git-defined, complete scan). It does not wait for the AWS run.
        ({"deployment": "unknown", "run": "partial"}, "unknown", None, "managed", None),
        # An AWS-only item (no stack, no address) is never managed, whatever the run.
        ({"stack": None, "address": None, "run": "succeeded"}, "deployed", None, NOT_VERIFIED, NO_VERIFIED_IDENTITY),
        # A partial source scan is not a complete identity, so managed is not verified.
        ({"source": "partial", "run": "succeeded"}, "deployed", None, NOT_VERIFIED, NO_VERIFIED_IDENTITY),
        # not_deployed is an absence claim, so it needs the same run evidence.
        ({"deployment": "not_deployed", "run": "partial"}, NOT_VERIFIED, RUN_NOT_SUCCEEDED, "managed", None),
        ({"deployment": "not_deployed", "run": "succeeded"}, "not_deployed", None, "managed", None),
        # Unknown, not_verified and pending are kept as stored, with no reason.
        ({"deployment": "unknown", "ownership": "unknown", "run": "partial"}, "unknown", None, "unknown", None),
        ({"deployment": "pending", "ownership": "pending", "run": "succeeded"}, "pending", None, "pending", None),
        # Unmanaged is kept as stored. It is an AWS observation, never a Terraform claim.
        (
            {"ownership": "unmanaged", "stack": None, "address": None, "run": "partial"},
            NOT_VERIFIED,
            RUN_NOT_SUCCEEDED,
            "unmanaged",
            None,
        ),
    ],
)
def test_explicit_cases(
    kwargs: dict[str, object],
    deployment: str,
    deployment_reason: str | None,
    ownership: str,
    ownership_reason: str | None,
) -> None:
    result = _gate(**kwargs)  # type: ignore[arg-type]
    assert result.deployment_status == deployment
    assert result.deployment_reason == deployment_reason
    assert result.ownership_status == ownership
    assert result.ownership_reason == ownership_reason


def test_matrix_over_every_stored_combination_and_run_status() -> None:
    """Every stored status pair, source status, linkage and run status. The gate only lowers a status, and it never
    shows deployed, managed or not_deployed without the evidence it needs."""
    cases = 0
    for deployment, ownership, source, (stack, address), run in itertools.product(
        DEPLOYMENTS, OWNERSHIPS, SOURCES, LINKAGES, RUN_STATUSES
    ):
        result = effective_status(
            deployment_status=deployment,
            ownership_status=ownership,
            source_status=source,
            stack=stack,
            terraform_address=address,
            run_status=run,
        )
        cases += 1
        run_ok = run == "succeeded"
        source_identity = source == "ok" and stack is not None and address is not None

        # Deployment: stored, or not_verified. Deployed and not_deployed need a succeeded run.
        assert result.deployment_status in (deployment, NOT_VERIFIED)
        if result.deployment_status == "deployed":
            assert deployment == "deployed" and run_ok
        if result.deployment_status == "not_deployed":
            assert deployment == "not_deployed" and run_ok
        if deployment in ("deployed", "not_deployed") and not run_ok:
            assert result.deployment_status == NOT_VERIFIED
            assert result.deployment_reason == RUN_NOT_SUCCEEDED
        if deployment not in ("deployed", "not_deployed"):
            assert result.deployment_status == deployment
            assert result.deployment_reason is None

        # Ownership: managed only with a complete source identity. The AWS run does not decide it. An AWS-only item
        # is never managed.
        assert result.ownership_status in (ownership, NOT_VERIFIED)
        if result.ownership_status == "managed":
            assert ownership == "managed" and source_identity
            assert result.ownership_reason is None
        if ownership == "managed" and result.ownership_status == NOT_VERIFIED:
            assert result.ownership_reason == NO_VERIFIED_IDENTITY
            assert not source_identity
        if ownership == "managed" and source_identity:
            assert result.ownership_status == "managed"
        if ownership != "managed":
            assert result.ownership_status == ownership
            assert result.ownership_reason is None

        # A reason is present exactly when the status was lowered.
        assert (result.deployment_reason is None) == (result.deployment_status == deployment)
        assert (result.ownership_reason is None) == (result.ownership_status == ownership)
    assert cases == len(DEPLOYMENTS) * len(OWNERSHIPS) * len(SOURCES) * len(LINKAGES) * len(RUN_STATUSES)


def test_names_and_tags_have_no_input() -> None:
    """The gate takes only stored fields and the run status. A name or tag cannot change its answer."""
    import inspect

    parameters = set(inspect.signature(effective_status).parameters)
    assert parameters == {
        "deployment_status",
        "ownership_status",
        "source_status",
        "stack",
        "terraform_address",
        "run_status",
    }
