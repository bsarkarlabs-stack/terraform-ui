"""Stage I token rotation (SI-12).

Covers T-SI-21 and related checks. T-SI-20 is in test_stage_i_guardrail.py; T-SI-22 and T-SI-23 are in
test_stage_i_signoff.py. No AWS or GitHub calls.
"""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.xfail(strict=True, reason="T-SI-21 not implemented")
def test_old_mcp_token_and_old_agent_session_are_refused_after_rotation() -> None:
    from app.auth.token_rotation import rotate_mcp_token, verify_mcp_token  # SI-11.2, not built

    old_token = secrets.token_urlsafe(32)
    rotation = rotate_mcp_token(current=old_token)
    assert verify_mcp_token(old_token) is False
    assert verify_mcp_token(rotation.new_token) is True
    assert rotation.old_agent_sessions_refused is True
