"""Stage G policy file and change classification tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T-G1-01 to T-G1-03.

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


@pytest.mark.xfail(strict=True, reason="G.T-G1-01 not implemented")
def test_t_g1_01_unknown_plan_format_refused() -> None:
    """T-G1-01 (G1-3), simulated. An unknown or unparseable plan JSON is refused and never auto-applied."""
    _stage_g("classifier")
    raise AssertionError("T-G1-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G1-02 not implemented")
def test_t_g1_02_classifier_counts_match_fixed_fixture_plan() -> None:
    """T-G1-02 (G1-2), simulated. Classifier counts creates, updates, deletes, replacements, no-ops and imports."""
    _stage_g("classifier")
    raise AssertionError("T-G1-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G1-03 not implemented")
def test_t_g1_03_stack_not_in_policy_requires_approval() -> None:
    """T-G1-03 (G1-1), simulated. A stack not listed in the policy file requires approval (default deny)."""
    _stage_g("policy")
    raise AssertionError("T-G1-03 pass condition not checked: Stage G module is not built")
