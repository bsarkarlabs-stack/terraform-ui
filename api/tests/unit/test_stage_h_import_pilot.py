"""Stage H: Terraform import pilot (H-IMP-1, H-IMP-2; docs/decisions.md rule 7, .claude/tasks/07-pilots.md).

Stage H is plan only. The pilot module does not exist yet, so every test is a strict xfail. The module is imported
inside each test body (not at module level), so a missing module fails the test instead of breaking collection.
When the pilot lands, a test that passes is reported as XPASS and fails the run; remove its xfail marker then.

The pilot interface used here (module name, PILOT_STEPS, run_import_pilot, select_pilot_source) is the planned
shape from the phase file. The owner has not locked it; confirm the names when Stage H is implemented.
No AWS, Git, GitHub or Cursor call is made in these tests.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from types import ModuleType

import pytest

PILOT_MODULE = "app.services.import_pilot"

EXPECTED_PILOT_STEPS = (
    "discover",
    "check_eligibility",
    "create_import_request",
    "generate_configuration",
    "validate",
    "approve",
    "import",
    "verify_state",
    "update_ownership",
)


def _pilot() -> ModuleType:
    return importlib.import_module(PILOT_MODULE)


# H-IMP-1 --------------------------------------------------------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="H-IMP-1 not implemented")
def test_h_imp_1_pilot_lists_the_end_to_end_steps_in_order() -> None:
    # Discover, check eligibility, create the import request, generate configuration with Cursor, validate,
    # approve, import, verify the state, update ownership.
    pilot = _pilot()
    assert tuple(pilot.PILOT_STEPS) == EXPECTED_PILOT_STEPS


@pytest.mark.xfail(strict=True, reason="H-IMP-1 not implemented")
def test_h_imp_1_a_failed_step_stops_the_pilot_before_import() -> None:
    # A failed validation must stop the run: no approval, no import, no ownership update.
    pilot = _pilot()
    calls: list[str] = []

    def runner_for(step: str) -> Callable[[], bool]:
        def run() -> bool:
            calls.append(step)
            return step != "validate"

        return run

    runners = {step: runner_for(step) for step in EXPECTED_PILOT_STEPS}
    pilot.run_import_pilot(runners, target_account_approved=True, data_sharing_verified=True)

    assert calls == list(EXPECTED_PILOT_STEPS[: EXPECTED_PILOT_STEPS.index("validate") + 1])
    assert "import" not in calls
    assert "update_ownership" not in calls


# H-IMP-2 --------------------------------------------------------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="H-IMP-2 not implemented")
def test_h_imp_2_no_import_runs_without_owner_approved_target_account() -> None:
    pilot = _pilot()
    result = pilot.run_import_pilot({}, target_account_approved=False, data_sharing_verified=True)
    assert result.executed is False


@pytest.mark.xfail(strict=True, reason="H-IMP-2 not implemented")
def test_h_imp_2_unverified_data_sharing_uses_sanitized_sample_source() -> None:
    # Until the data-sharing check in docs/decisions.md is verified, the pilot must use sanitized sample source.
    pilot = _pilot()
    source = pilot.select_pilot_source(data_sharing_verified=False)
    assert source.sanitized is True
