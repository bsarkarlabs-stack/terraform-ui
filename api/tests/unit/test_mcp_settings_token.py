"""SBE_MCP_TOKEN is stripped, and an empty or whitespace-only value is no token (fail closed).
Pure: no server, no I/O."""

from __future__ import annotations

import pytest

from app.settings import McpSettings


@pytest.mark.parametrize("raw", ["", "   ", "\t \n", "  \r\n  "])
def test_an_empty_or_whitespace_only_token_is_no_token(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", raw)
    assert McpSettings.from_env().token is None


def test_an_unset_token_is_no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SBE_MCP_TOKEN", raising=False)
    assert McpSettings.from_env().token is None


def test_surrounding_whitespace_is_removed_from_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_MCP_TOKEN", "  test-token-not-a-secret-0123456789 \n")
    assert McpSettings.from_env().token == "test-token-not-a-secret-0123456789"  # noqa: S105 - test fixture
