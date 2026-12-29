"""Stage G plan impact view tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T-G4-01 to T-G4-03.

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


@pytest.mark.xfail(strict=True, reason="G.T-G4-01 not implemented")
def test_t_g4_01_replacement_highlighted_in_plan_view() -> None:
    """T-G4-01 (G4), simulated. A replacement is highlighted in the plan impact view."""
    _stage_g("plan_view")
    raise AssertionError("T-G4-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G4-02 not implemented")
def test_t_g4_02_plan_view_redacts_sensitive_values() -> None:
    """T-G4-02 (G4), simulated. The plan impact view redacts sensitive values."""
    _stage_g("plan_view")
    raise AssertionError("T-G4-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G4-03 not implemented")
def test_t_g4_03_plan_view_updates_live() -> None:
    """T-G4-03 (G4), simulated. The plan impact view updates live when the plan state changes."""
    _stage_g("plan_view")
    raise AssertionError("T-G4-03 pass condition not checked: Stage G module is not built")
