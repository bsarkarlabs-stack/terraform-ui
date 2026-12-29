"""Agent session credentials (E.23, SEC-E1, design M7). Fixtures only: no network, no database, no real credential."""

from __future__ import annotations

import dataclasses
import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.services.agent_session_auth import (
    CREDENTIAL_PREFIX,
    AgentSessionAuth,
    AgentSessionDenied,
    AgentSessionRecord,
    DenyReason,
    InMemorySessionStore,
    token_digest,
)

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=30)
PROJECT = "project-alpha"
OTHER_PROJECT = "project-beta"


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


def _service(start: datetime = T0) -> tuple[AgentSessionAuth, FakeClock, InMemorySessionStore]:
    clock = FakeClock(start)
    store = InMemorySessionStore()
    return AgentSessionAuth(store, clock), clock, store


def _secret_part(token: str) -> str:
    return token[len(CREDENTIAL_PREFIX) :].partition(".")[2]


def test_issue_returns_prefixed_random_tokens() -> None:
    auth, _, _ = _service()
    first = auth.issue(PROJECT, TTL)
    second = auth.issue(PROJECT, TTL)

    assert first.token.startswith(CREDENTIAL_PREFIX)
    assert second.token.startswith(CREDENTIAL_PREFIX)
    assert first.token != second.token
    assert _secret_part(first.token) != _secret_part(second.token)
    assert first.expires_at == T0 + TTL


def test_store_keeps_only_the_sha256_digest_and_never_the_raw_token() -> None:
    auth, _, store = _service()
    issued = auth.issue(PROJECT, TTL)
    record = store.get(issued.session_id)

    assert record is not None
    assert record.token_digest == token_digest(issued.token)
    assert len(record.token_digest) == 64

    secret = _secret_part(issued.token)
    stored_values = [getattr(record, item.name) for item in dataclasses.fields(record)]
    assert all(issued.token not in str(value) for value in stored_values)
    assert all(secret not in str(value) for value in stored_values)
    assert secret not in repr(record)


def test_raw_token_is_hidden_from_repr_of_the_issued_session() -> None:
    auth, _, _ = _service()
    issued = auth.issue(PROJECT, TTL)

    assert issued.token not in repr(issued)
    assert _secret_part(issued.token) not in repr(issued)


def test_verify_accepts_matching_token_for_the_bound_project() -> None:
    auth, _, _ = _service()
    issued = auth.issue(PROJECT, TTL)

    verified = auth.verify(issued.token, PROJECT)

    assert verified.project_id == PROJECT
    assert verified.session_id == issued.session_id
    assert verified.expires_at == T0 + TTL


def test_verify_refuses_a_token_presented_for_another_project() -> None:
    auth, _, _ = _service()
    issued = auth.issue(PROJECT, TTL)

    with pytest.raises(AgentSessionDenied) as refused:
        auth.verify(issued.token, OTHER_PROJECT)
    assert refused.value.reason is DenyReason.WRONG_PROJECT

    with pytest.raises(AgentSessionDenied) as empty_project:
        auth.verify(issued.token, "")
    assert empty_project.value.reason is DenyReason.WRONG_PROJECT


def test_verify_refuses_a_tampered_token_by_digest_mismatch() -> None:
    auth, _, _ = _service()
    issued = auth.issue(PROJECT, TTL)
    last = issued.token[-1]
    tampered = issued.token[:-1] + ("A" if last != "A" else "B")

    with pytest.raises(AgentSessionDenied) as refused:
        auth.verify(tampered, PROJECT)
    assert refused.value.reason is DenyReason.MISMATCH


@pytest.mark.parametrize(
    "presented",
    [
        "",
        "not-a-token",
        CREDENTIAL_PREFIX,
        f"{CREDENTIAL_PREFIX}no-separator",
        f"{CREDENTIAL_PREFIX}{'0' * 32}.",
        f"{CREDENTIAL_PREFIX}{'0' * 32}.secret-that-was-never-issued",
        f"other_prefix_{'0' * 32}.secret",
        "x" * 300,
    ],
)
def test_verify_refuses_malformed_and_unknown_tokens(presented: str) -> None:
    auth, _, _ = _service()
    auth.issue(PROJECT, TTL)

    with pytest.raises(AgentSessionDenied) as refused:
        auth.verify(presented, PROJECT)
    assert refused.value.reason in (DenyReason.MALFORMED, DenyReason.UNKNOWN)


def test_session_expires_after_its_ttl() -> None:
    auth, clock, _ = _service()
    issued = auth.issue(PROJECT, TTL)

    clock.advance(TTL - timedelta(seconds=1))
    auth.verify(issued.token, PROJECT)

    clock.advance(timedelta(seconds=1))
    with pytest.raises(AgentSessionDenied) as expired:
        auth.verify(issued.token, PROJECT)
    assert expired.value.reason is DenyReason.EXPIRED


def test_revoked_session_is_refused_on_the_next_verify() -> None:
    auth, clock, _ = _service()
    issued = auth.issue(PROJECT, TTL)
    auth.verify(issued.token, PROJECT)

    clock.advance(timedelta(minutes=1))
    assert auth.revoke(issued.session_id) is True

    with pytest.raises(AgentSessionDenied) as refused:
        auth.verify(issued.token, PROJECT)
    assert refused.value.reason is DenyReason.REVOKED


def test_revoking_an_unknown_session_returns_false() -> None:
    auth, _, _ = _service()

    assert auth.revoke("f" * 32) is False


def test_revocation_keeps_the_first_revocation_time() -> None:
    auth, clock, store = _service()
    issued = auth.issue(PROJECT, TTL)

    auth.revoke(issued.session_id)
    first = store.get(issued.session_id)
    clock.advance(timedelta(minutes=5))
    auth.revoke(issued.session_id)
    second = store.get(issued.session_id)

    assert first is not None and second is not None
    assert first.revoked_at == T0
    assert second.revoked_at == T0


def test_clock_must_return_a_timezone_aware_datetime() -> None:
    naive_clock = FakeClock(datetime(2026, 12, 29, 10, 0))
    auth = AgentSessionAuth(InMemorySessionStore(), naive_clock)

    with pytest.raises(ValueError, match="timezone-aware"):
        auth.issue(PROJECT, TTL)


@pytest.mark.parametrize("ttl", [timedelta(0), timedelta(seconds=-1)])
def test_issue_rejects_a_non_positive_ttl(ttl: timedelta) -> None:
    auth, _, _ = _service()

    with pytest.raises(ValueError, match="ttl must be positive"):
        auth.issue(PROJECT, ttl)


def test_store_refuses_a_duplicate_session_id() -> None:
    store = InMemorySessionStore()
    record = AgentSessionRecord(
        session_id="a" * 32,
        project_id=PROJECT,
        token_digest="0" * 64,
        issued_at=T0,
        expires_at=T0 + TTL,
    )
    store.put(record)

    with pytest.raises(ValueError, match="already stored"):
        store.put(record)


def test_logs_never_contain_the_raw_token_its_secret_or_the_digest(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="sbe.agent_session_auth")
    auth, clock, store = _service()
    issued = auth.issue(PROJECT, TTL)
    record = store.get(issued.session_id)
    assert record is not None
    secret = _secret_part(issued.token)

    auth.verify(issued.token, PROJECT)
    with pytest.raises(AgentSessionDenied):
        auth.verify(issued.token, OTHER_PROJECT)
    with pytest.raises(AgentSessionDenied):
        auth.verify(issued.token.replace(secret, "x" * len(secret)), PROJECT)
    auth.revoke(issued.session_id)
    clock.advance(TTL * 2)
    with pytest.raises(AgentSessionDenied):
        auth.verify(issued.token, PROJECT)

    assert caplog.records, "the service should log its events"
    logged = caplog.text + " ".join(str(arg) for item in caplog.records for arg in item.args or ())
    assert issued.token not in logged
    assert secret not in logged
    assert record.token_digest not in logged
