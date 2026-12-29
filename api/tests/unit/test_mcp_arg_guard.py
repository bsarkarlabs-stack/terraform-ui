"""MCP argument guard for agent session credentials (E.23, E23-1). Pure: no network, no database, no route.

The token used here comes from AgentSessionAuth.issue(), so it has the real format. It is never printed,
logged or written to a file.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.services.agent_session_auth import AgentSessionAuth, InMemorySessionStore
from app.services.mcp_arg_guard import SessionCredentialInArgsError, refuse_session_credential_in_args

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
PROJECT = "project-alpha"
WINDOW = 12


def _issued_token() -> str:
    auth = AgentSessionAuth(InMemorySessionStore(), clock=lambda: T0)
    return auth.issue(PROJECT, timedelta(minutes=30)).token


TOKEN = _issued_token()


def test_token_at_top_level_is_refused() -> None:
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"project_id": PROJECT, "credential": TOKEN})


def test_token_embedded_in_longer_text_is_refused() -> None:
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"note": f"Authorization: Bearer {TOKEN} please"})


def test_token_nested_in_dict_is_refused() -> None:
    args = {"request": {"options": {"auth": {"value": TOKEN}}}}
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args(args)


def test_token_nested_in_list_is_refused() -> None:
    args = {"items": ["plain", {"deep": [TOKEN]}]}
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args(args)


def test_token_in_tuple_and_set_is_refused() -> None:
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"pair": ("x", TOKEN)})
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"tags": {TOKEN}})


@pytest.mark.parametrize(
    "near_miss",
    [
        "sbe_agent_",
        "sbe_agent_" + "a" * 32,
        "sbe_agent_" + "a" * 32 + ".",
        "sbe_agent_" + "a" * 31 + "." + "B" * 43,
        "sbe_agent_" + "A" * 32 + "." + "B" * 43,
        "sbe_agent_" + "a" * 32 + "." + "B" * 42,
        "sbe_agent_" + "a" * 32 + "-" + "B" * 43,
        "sbe-agent_" + "a" * 32 + "." + "B" * 43,
        "The sbe_agent_ prefix marks an agent session token.",
        "project-alpha",
        "",
    ],
)
def test_near_miss_strings_pass(near_miss: str) -> None:
    refuse_session_credential_in_args({"value": near_miss, "nested": {"list": [near_miss]}})


def test_empty_arguments_pass() -> None:
    refuse_session_credential_in_args({})


@pytest.mark.parametrize("value", [None, True, 0, 3.5, [1, 2, 3], {"count": 7}])
def test_non_string_values_pass(value: object) -> None:
    refuse_session_credential_in_args({"value": value})


def test_self_referencing_arguments_terminate() -> None:
    cyclic: dict[str, object] = {"name": "loop"}
    cyclic["self"] = cyclic
    refuse_session_credential_in_args(cyclic)


def test_error_message_contains_no_part_of_the_token(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(SessionCredentialInArgsError) as excinfo:
        refuse_session_credential_in_args({"nested": {"credential": TOKEN}})

    error = excinfo.value
    rendered = " | ".join([str(error), repr(error), repr(error.args), caplog.text])
    for start in range(len(TOKEN) - WINDOW + 1):
        fragment = TOKEN[start : start + WINDOW]
        assert fragment not in rendered, f"error or log text echoes a {WINDOW}-character slice of the token"
    assert TOKEN not in rendered
    assert "sbe_agent_" not in rendered
    assert caplog.records == []


def test_token_used_as_a_mapping_key_is_refused() -> None:
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({TOKEN: "value"})


def test_token_used_as_a_nested_mapping_key_is_refused() -> None:
    with pytest.raises(SessionCredentialInArgsError):
        refuse_session_credential_in_args({"configuration": {"tags": [{TOKEN: 1}]}})


def test_key_near_miss_passes() -> None:
    refuse_session_credential_in_args({"sbe_agent_" + "a" * 32: 1, "The sbe_agent_ prefix": "x"})


def test_error_for_a_token_key_echoes_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(SessionCredentialInArgsError) as excinfo:
        refuse_session_credential_in_args({"nested": {TOKEN: "x"}})
    rendered = " | ".join([str(excinfo.value), repr(excinfo.value.args), caplog.text])
    assert TOKEN not in rendered
    assert "sbe_agent_" not in rendered
