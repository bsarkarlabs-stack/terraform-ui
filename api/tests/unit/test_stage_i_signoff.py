"""Stage I sign-off records, T-SI-22 and T-SI-23. Moved unchanged from test_stage_i_security.py.

They pass only after a real independent sign-off. The team that built the work never records one.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.xfail(strict=True, reason="T-SI-22 not implemented")
def test_architect_review_reports_no_open_high_or_critical_finding() -> None:
    review = (REPO_ROOT / "docs" / "reviews" / "architect-review.md").read_text(encoding="utf-8")
    high = re.search(r"Confirmed findings, High \| (\d+) \|", review)
    critical = re.search(r"Confirmed findings, Critical \| (\d+) \|", review)
    assert high is not None
    assert int(high.group(1)) == 0
    assert critical is None or int(critical.group(1)) == 0


@pytest.mark.xfail(strict=True, reason="T-SI-23 not implemented")
def test_stage_i_gate_and_qa_acceptance_are_recorded_in_decisions() -> None:
    decisions = (REPO_ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    assert re.search(r"Stage I gate[^\n]*\b(accepted|signed)", decisions) is not None
    assert "Stage I QA acceptance" in decisions
