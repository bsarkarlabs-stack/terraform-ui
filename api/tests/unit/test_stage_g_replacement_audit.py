"""Stage G replacement gate and audit tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T5-09, T5-11, T-G10-01, T-G11-01.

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


@pytest.mark.xfail(strict=True, reason="G.T5-09 not implemented")
def test_t5_09_replacement_requires_explicit_approval() -> None:
    """T5-09 (G11-1), simulated. A replacement requires explicit approval."""
    _stage_g("apply")
    raise AssertionError("T5-09 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-11 not implemented")
def test_t5_11_audit_entry_complete_for_approval_apply_result_and_verification() -> None:
    """T5-11 (G10), simulated. Audit entries are complete for approval, apply start, result and verification."""
    _stage_g("audit")
    raise AssertionError("T5-11 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G10-01 not implemented")
def test_t_g10_01_every_uat_step_writes_audit_row() -> None:
    """T-G10-01 (G10), simulated. Every UAT step writes its audit row."""
    _stage_g("audit")
    raise AssertionError("T-G10-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G11-01 not implemented")
def test_t_g11_01_uat_auto_apply_with_replace_still_needs_approval() -> None:
    """T-G11-01 (G11-1), simulated. A listed UAT auto-apply stack with a replace still needs approval."""
    _stage_g("classifier")
    raise AssertionError("T-G11-01 pass condition not checked: Stage G module is not built")
