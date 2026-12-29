"""Stage G approval model tests (simulated), strict xfail until Stage G is built.

Source: docs/design/stage-g-plan.md section 7. Covers T5-02, T5-03, T5-04, T-G2-01 to T-G2-04.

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


@pytest.mark.xfail(strict=True, reason="G.T5-02 not implemented")
def test_t5_02_sbe_apply_refused_without_approval() -> None:
    """T5-02 (G2, G7), simulated. SBE target: apply refused without approval."""
    _stage_g("apply")
    raise AssertionError("T5-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-03 not implemented")
def test_t5_03_expired_approval_refused() -> None:
    """T5-03 (G2-3, G7-4), simulated. An expired approval is refused."""
    _stage_g("approval")
    raise AssertionError("T5-03 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T5-04 not implemented")
def test_t5_04_plan_hash_mismatch_refused() -> None:
    """T5-04 (G7-3, G2-2), simulated. Plan hash mismatch is refused."""
    _stage_g("apply")
    raise AssertionError("T5-04 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G2-01 not implemented")
def test_t_g2_01_stored_decision_cannot_be_updated_or_deleted() -> None:
    """T-G2-01 (G2-1), simulated. A stored approval decision cannot be updated or deleted (write-once)."""
    _stage_g("approval")
    raise AssertionError("T-G2-01 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G2-02 not implemented")
def test_t_g2_02_approval_for_plan_hash_a_refused_for_hash_b() -> None:
    """T-G2-02 (G2-2), simulated. An approval for plan hash A cannot be used for plan hash B."""
    _stage_g("approval")
    raise AssertionError("T-G2-02 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G2-03 not implemented")
def test_t_g2_03_expired_approval_refused() -> None:
    """T-G2-03 (G2-3), simulated. An expired approval is refused (also T5-03)."""
    _stage_g("approval")
    raise AssertionError("T-G2-03 pass condition not checked: Stage G module is not built")


@pytest.mark.xfail(strict=True, reason="G.T-G2-04 not implemented")
def test_t_g2_04_reject_ends_approval_path_and_apply_refused() -> None:
    """T-G2-04 (G2-2), simulated. A reject ends the approval path and the apply is refused."""
    _stage_g("approval")
    raise AssertionError("T-G2-04 pass condition not checked: Stage G module is not built")
