"""Stage I: component guardrail, T-SI-20. Moved unchanged from the security tests."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.xfail(strict=True, reason="T-SI-20 not implemented")
def test_guardrail_finds_no_queue_cache_search_or_second_ai_provider() -> None:
    from app.guardrails import forbidden_components  # SI-11.3, not built

    assert forbidden_components(repo_root=REPO_ROOT) == []
