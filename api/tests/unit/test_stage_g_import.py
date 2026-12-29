"""Stage G Terraform import tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7 and .claude/tasks/06-approval-apply.md (G-IMP-4).
Covers T-G-IMP-01, T-G-IMP-02, T-G5-01, T-G5-02, T-G6-01, T-G6-02.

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


@pytest.mark.xfail(strict=True, reason="G.T-G-IMP-01 not implemented")
def test_t_g_imp_01_plan_with_destroy_or_replace_blocked() -> None:
    """T-G-IMP-01 (G5-1), simulated. An import plan containing a destroy or replace is blocked."""
    _stage_g("import_plan")
    raise AssertionError("T-G-IMP-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G-IMP-02 not implemented")
def test_t_g_imp_02_ownership_unchanged_until_state_verification_passes() -> None:
    """T-G-IMP-02 (G6-2), simulated. Ownership stays unchanged until state verification passes."""
    _stage_g("ownership")
    raise AssertionError("T-G-IMP-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G5-01 not implemented")
def test_t_g5_01_duplicate_import_refused() -> None:
    """T-G5-01 (G5), simulated. A duplicate import is refused."""
    _stage_g("import_plan")
    raise AssertionError("T-G5-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G5-02 not implemented")
def test_t_g5_02_ambiguous_ownership_blocks_import() -> None:
    """T-G5-02 (G5), simulated. Ambiguous ownership blocks the import."""
    _stage_g("import_plan")
    raise AssertionError("T-G5-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G6-01 not implemented")
def test_t_g6_01_raw_state_absent_everywhere() -> None:
    """T-G6-01 (G6), simulated. Raw Terraform state is absent from the database, API responses and logs."""
    _stage_g("ownership")
    raise AssertionError("T-G6-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G6-02 not implemented")
def test_t_g6_02_failed_verification_keeps_ownership() -> None:
    """T-G6-02 (G6), simulated. A failed state verification keeps the current ownership."""
    _stage_g("ownership")
    raise AssertionError("T-G6-02 pass condition not checked: Stage G module is not built")
