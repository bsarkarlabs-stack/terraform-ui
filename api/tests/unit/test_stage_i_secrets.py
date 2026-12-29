"""Stage I secret reference store and secret-leak scan (SI-6, SI-7).

Covers T-SI-12 to T-SI-14. The AWS Secrets Manager provider is tested with a stub client only (SI-6.1 says no real AWS
call in tests). The provider choice (OD-09) is open, so these are contract specs that fail until the helpers exist.
"""

from __future__ import annotations

import logging
import secrets
from pathlib import Path

import pytest


@pytest.mark.xfail(strict=True, reason="T-SI-12 not implemented")
def test_write_only_endpoint_refuses_an_oversized_body_and_returns_the_fingerprint_only() -> None:
    from app.secrets.write_only import PayloadTooLargeError, write_secret_value  # SI-6.2, not built

    with pytest.raises(PayloadTooLargeError):
        write_secret_value(reference="sbe-contract-test", value="x" * (64 * 1024 + 1))

    value = "contract-" + secrets.token_urlsafe(12)
    receipt = write_secret_value(reference="sbe-contract-test", value=value)
    assert set(receipt) == {"fingerprint"}
    assert value not in repr(receipt)


@pytest.mark.xfail(strict=True, reason="T-SI-13 not implemented")
def test_sentinel_in_secrets_manager_stub_never_leaks_and_a_revoked_reference_is_refused(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from app.secrets.aws_secrets_manager import AwsSecretsManagerProvider  # SI-6.1, stub client only
    from app.secrets.reference import ReferenceRevokedError, resolve_reference, revoke_reference  # SI-6.4
    from app.secrets.write_only import write_secret_value

    sentinel = "SBE-SENTINEL-" + secrets.token_hex(8)
    provider = AwsSecretsManagerProvider(client=_stub_client())
    with caplog.at_level(logging.DEBUG):
        receipt = write_secret_value(provider=provider, reference="sbe-contract-test", value=sentinel)
        observed = caplog.text + repr(receipt)
    assert sentinel not in observed

    revoke_reference("sbe-contract-test")
    with pytest.raises(ReferenceRevokedError):
        resolve_reference("sbe-contract-test")


@pytest.mark.xfail(strict=True, reason="T-SI-14 not implemented")
def test_secret_leak_scan_finds_planted_sentinels_and_reports_zero_on_clean_trees(tmp_path: Path) -> None:
    from app.security.secret_scan import scan  # SI-7.1, not built

    sentinel = "SBE-SENTINEL-" + secrets.token_hex(8)
    planted = tmp_path / "planted"
    planted.mkdir()
    (planted / "app.log").write_text(f"request ok {sentinel}\n", encoding="utf-8")
    (planted / "workspace.tf").write_text(f'variable "x" {{ default = "{sentinel}" }}\n', encoding="utf-8")
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "app.log").write_text("request ok\n", encoding="utf-8")

    assert len(scan(paths=[planted], sentinels=[sentinel]).hits) == 2
    assert len(scan(paths=[clean], sentinels=[sentinel]).hits) == 0


def _stub_client() -> object:
    """A stub that stores values in memory. It makes no network call."""

    class _StubClient:
        def __init__(self) -> None:
            self.values: dict[str, str] = {}

        def put_secret_value(self, name: str, value: str) -> dict[str, str]:
            self.values[name] = value
            return {"Name": name}

    return _StubClient()
