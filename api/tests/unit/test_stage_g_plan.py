"""Stage G plan job tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T-G3-01 to T-G3-04.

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


@pytest.mark.xfail(strict=True, reason="G.T-G3-01 not implemented")
def test_t_g3_01_plan_hash_equals_saved_plan_file() -> None:
    """T-G3-01 (G3), simulated. The recorded plan hash equals the SHA-256 of the saved plan file."""
    _stage_g("plan_job")
    raise AssertionError("T-G3-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G3-02 not implemented")
def test_t_g3_02_lock_file_gate_refuses_plan() -> None:
    """T-G3-02 (G3-3), simulated. The lock file gate in the plan job refuses a root stack that fails the lock rule."""
    _stage_g("plan_job")
    raise AssertionError("T-G3-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G3-03 not implemented")
def test_t_g3_03_no_plan_content_stored() -> None:
    """T-G3-03 (G3), simulated. Plan content is not stored in the application database."""
    _stage_g("plan_job")
    raise AssertionError("T-G3-03 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G3-04 not implemented")
def test_t_g3_04_ref_gate_refuses_disallowed_ref() -> None:
    """T-G3-04 (G3), simulated. The plan job refuses a ref outside the allowed set."""
    _stage_g("plan_job")
    raise AssertionError("T-G3-04 pass condition not checked: Stage G module is not built")
