"""Stage I security review, token rotation, guardrail, and gate sign-off (SI-11, SI-12).

Covers T-SI-20 to T-SI-23. T-SI-22 and T-SI-23 read the review and decision records (read only). The others are
contract specs for helpers that are not built. No AWS or GitHub calls.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.xfail(strict=True, reason="T-SI-20 not implemented")
def test_guardrail_finds_no_queue_cache_search_or_second_ai_provider() -> None:
    from app.guardrails import forbidden_components  # SI-11.3, not built

    assert forbidden_components(repo_root=REPO_ROOT) == []


@pytest.mark.xfail(strict=True, reason="T-SI-21 not implemented")
def test_old_mcp_token_and_old_agent_session_are_refused_after_rotation() -> None:
    from app.auth.token_rotation import rotate_mcp_token, verify_mcp_token  # SI-11.2, not built

    old_token = secrets.token_urlsafe(32)
    rotation = rotate_mcp_token(current=old_token)
    assert verify_mcp_token(old_token) is False
    assert verify_mcp_token(rotation.new_token) is True
    assert rotation.old_agent_sessions_refused is True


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
