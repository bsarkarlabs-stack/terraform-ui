"""AWS CLI profile access: references only, credentials read at call time, the read-only allowlist still applies.

No network and no real AWS. The profile session is a fake and the EC2 client answers from botocore's Stubber.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from botocore.stub import Stubber

from app.integrations.aws_discovery import (
    NotConfiguredRoleResolver,
    ReadOnlyViolationError,
    create_read_only_client,
    create_session,
)
from app.integrations.aws_profile import (
    PROFILES_FILE_ENV,
    ProfileRoleResolver,
    ProfilesFileError,
    load_profiles,
    parse_profiles,
    resolver_from_environment,
)
from app.integrations.interfaces import NotConfiguredError


class FakeCredentials:
    def get_frozen_credentials(self) -> SimpleNamespace:
        # Test-only fake keys; they are never sent anywhere.
        return SimpleNamespace(access_key="AKIATESTONLY", secret_key="test-secret-only", token=None)  # noqa: S106


def fake_factory(seen: list[str]):
    def factory(profile_name: str):  # the profile name is only recorded, never returned
        seen.append(profile_name)
        return SimpleNamespace(get_credentials=lambda: FakeCredentials())

    return factory


def test_only_well_formed_references_and_profile_names_are_kept() -> None:
    mapped = parse_profiles(
        {
            "profiles": {
                "prod-read": {"profile": "sbe-read"},
                "Bad Ref": {"profile": "ok"},
                "arn-like": {"profile": "arn:aws:iam::123456789012:role/x"},
                "no-entry": "sbe-read",
            }
        }
    )
    assert mapped == {"prod-read": "sbe-read"}


def test_a_profiles_file_that_is_missing_or_malformed_is_refused(tmp_path: Path) -> None:
    assert load_profiles({}) == {}
    with pytest.raises(ProfilesFileError):
        load_profiles({PROFILES_FILE_ENV: str(tmp_path / "missing.json")})
    bad = tmp_path / "profiles.json"
    bad.write_text("[]", encoding="utf-8")
    with pytest.raises(ProfilesFileError):
        load_profiles({PROFILES_FILE_ENV: str(bad)})


def test_a_mapped_reference_reads_its_profile_and_an_unmapped_one_is_not_configured() -> None:
    seen: list[str] = []
    resolver = ProfileRoleResolver({"prod-read": "sbe-read"}, session_factory=fake_factory(seen))

    credentials = resolver.resolve("prod-read")

    assert seen == ["sbe-read"]
    assert credentials.access_key_id == "AKIATESTONLY"
    with pytest.raises(NotConfiguredError):
        resolver.resolve("other")


def test_an_unreadable_profile_is_not_configured_and_does_not_echo_the_error() -> None:
    def broken(profile_name: str):
        raise RuntimeError(f"cannot read {profile_name} from C:/Users/someone/.aws/credentials")

    with pytest.raises(NotConfiguredError) as caught:
        ProfileRoleResolver({"prod-read": "sbe-read"}, session_factory=broken).resolve("prod-read")
    assert "someone" not in str(caught.value)
    assert ".aws" not in str(caught.value)


def test_with_no_file_the_installation_stays_not_configured(tmp_path: Path) -> None:
    assert isinstance(resolver_from_environment({}), NotConfiguredRoleResolver)
    broken = tmp_path / "x.json"
    broken.write_text("nope", encoding="utf-8")
    assert isinstance(resolver_from_environment({PROFILES_FILE_ENV: str(broken)}), NotConfiguredRoleResolver)


def test_the_profile_session_serves_only_allowlisted_reads() -> None:
    seen: list[str] = []
    resolver = ProfileRoleResolver({"prod-read": "sbe-read"}, session_factory=fake_factory(seen))

    session = create_session(resolver, "prod-read", "us-east-1")
    client = create_read_only_client(session, "ec2", "us-east-1")

    with Stubber(client) as stub:
        stub.add_response("describe_vpcs", {"Vpcs": []})
        assert client.describe_vpcs() == {"Vpcs": []}
    with pytest.raises(ReadOnlyViolationError):
        client.create_vpc(CidrBlock="10.0.0.0/16")
