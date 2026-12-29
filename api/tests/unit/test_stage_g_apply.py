"""Stage G apply workflow tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T5-01, T5-05 to T5-08, T5-10, T5-12, T-G8-01, T-G9-01.
T5-10 is marked real in the plan (G14, owner-gated). Its placeholder makes no real call.

When Stage G lands, replace each body with real assertions. A strict xfail that then passes is reported as XPASS,
so the marker must be removed at that point.
"""

from __future__ import annotations

import importlib
from types import ModuleType

import pytest


def _stage_g(module: str) -> ModuleType:
    """Import a Stage G module. Stage G is not built, so this raises ModuleNotFoundError today."""
    return importlib.import_module(f"app.stage_g.{module}")


@pytest.mark.xfail(strict=True, reason="G.T5-01 not implemented")
def test_t5_01_uat_clean_plan_applies_without_approval_record() -> None:
    """T5-01 (G1, G7), simulated; real in G14. UAT clean plan, no conflict, policy allows: applies without approval."""
    _stage_g("apply")
    raise AssertionError("T5-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-05 not implemented")
def test_t5_05_commit_mismatch_refused_and_replan_required() -> None:
    """T5-05 (G7-4), simulated. Commit mismatch (branch moved) is refused; a re-plan is required."""
    _stage_g("apply")
    raise AssertionError("T5-05 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-06 not implemented")
def test_t5_06_non_main_ref_does_not_assume_apply_role() -> None:
    """T5-06 (G7-2), simulated. A non-main ref does not assume the apply role."""
    _stage_g("apply")
    raise AssertionError("T5-06 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-07 not implemented")
def test_t5_07_fork_or_pull_request_does_not_assume_apply_role() -> None:
    """T5-07 (G7-2), simulated. A fork or pull request does not assume the apply role."""
    _stage_g("apply")
    raise AssertionError("T5-07 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-08 not implemented")
def test_t5_08_apply_uses_saved_plan_only() -> None:
    """T5-08 (G7-3), simulated. Apply uses the saved plan only."""
    _stage_g("apply")
    raise AssertionError("T5-08 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-10 not implemented")
def test_t5_10_post_apply_verification_passes() -> None:
    """T5-10 (G8-1), real in G14 (owner-gated). Post-apply verification passes. No real call in this placeholder."""
    _stage_g("verification")
    raise AssertionError("T5-10 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-12 not implemented")
def test_t5_12_second_apply_queued_and_first_not_cancelled() -> None:
    """T5-12 (G9-1), simulated. A second apply is queued; the first apply is not cancelled."""
    _stage_g("apply")
    raise AssertionError("T5-12 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G8-01 not implemented")
def test_t_g8_01_mismatch_recorded_as_failed_without_second_apply() -> None:
    """T-G8-01 (G8), simulated. A post-apply mismatch is recorded as failed; no second apply starts."""
    _stage_g("verification")
    raise AssertionError("T-G8-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G9-01 not implemented")
def test_t_g9_01_failed_apply_starts_no_second_run() -> None:
    """T-G9-01 (G9-2), simulated. A failed apply starts no second run."""
    _stage_g("apply")
    raise AssertionError("T-G9-01 pass condition not checked: Stage G module is not built")
