"""Stage E.12 host-only rules (no database): SBE_AGENT_SESSION_HOURS parsing and the session-live lease rule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.config import AGENT_SESSION_HOURS_DEFAULT, ConfigError, parse_agent_session_hours
from app.domain.leases import Lease, digest, is_active, renew, require_active
from app.services.agent_enrollment import ENROLLMENT_TTL, code_digest, new_code

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def test_session_hours_default_is_12_and_blank_means_default() -> None:
    assert AGENT_SESSION_HOURS_DEFAULT == 12
    assert parse_agent_session_hours("") == 12
    assert parse_agent_session_hours("   ") == 12


@pytest.mark.parametrize("raw", ["1", "12", "168"])
def test_session_hours_accepts_whole_hours_in_range(raw: str) -> None:
    assert parse_agent_session_hours(raw) == int(raw)


@pytest.mark.parametrize("raw", ["0", "169", "-1", "2.5", "twelve", "1e2"])
def test_session_hours_refuses_out_of_range_or_non_numbers(raw: str) -> None:
    with pytest.raises(ConfigError, match="SBE_AGENT_SESSION_HOURS"):
        parse_agent_session_hours(raw)


def _lease(*, session_live: bool = True, expires_in: timedelta = timedelta(minutes=15)) -> Lease:
    token = "lease-token-for-unit-test"  # noqa: S105 - test value, not a credential
    return Lease(
        request_id="REQ-1",
        holder="agent",
        token_digest=digest(token),
        expires_at=NOW + expires_in,
        session_live=session_live,
    )


def test_lease_of_a_live_session_is_active_until_its_expiry() -> None:
    lease = _lease()
    assert is_active(lease, NOW)
    assert not is_active(lease, NOW + timedelta(minutes=15))


def test_lease_of_a_closed_or_expired_session_is_not_active_even_before_its_expiry() -> None:
    lease = _lease(session_live=False)
    assert not is_active(lease, NOW)
    with pytest.raises(ValueError, match="expired"):
        require_active(lease, "lease-token-for-unit-test", NOW)


def test_renew_keeps_the_session_state() -> None:
    lease = _lease(session_live=False)
    with pytest.raises(ValueError):
        renew(lease, "lease-token-for-unit-test", NOW, timedelta(minutes=15))


def test_enrollment_code_digest_is_sha256_and_codes_are_unique() -> None:
    code = new_code()
    assert len(code_digest(code)) == 64
    assert code_digest(code) != code
    assert new_code() != new_code()
    assert ENROLLMENT_TTL == timedelta(hours=24)
