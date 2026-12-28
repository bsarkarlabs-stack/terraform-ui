"""Unit tests for discovery connection detail and the discovery interval setting (phase 02d, D.1). No network, no
database, no AWS. Fake values only: the 12-digit numbers below are placeholders, not account IDs."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import AppSettings, ConfigError, parse_discovery_minutes
from app.discovery.config import (
    AwsAccountConnectionDetail,
    ConnectionDetailError,
    RepositoryConnectionDetail,
    local_source_path,
    source_repo_from_environ,
)

FAKE_ACCOUNT_ID = "0" * 11 + "7"  # twelve digits for the refusal test only; not an account, not in any real form


# ---------------------------------------------------------------------------------------------------------------------
# D1-1: AWS account connection detail


def test_D1_1_valid_account_detail_is_accepted() -> None:
    detail = AwsAccountConnectionDetail.create(
        read_role_ref="sbe-discovery-read", region_label="us-east-1", environment="uat"
    )
    assert detail.public() == {
        "read_role_ref": "sbe-discovery-read",
        "region_label": "us-east-1",
        "environment": "uat",
    }


def test_D1_1_read_role_reference_may_be_absent_until_the_owner_approves_it() -> None:
    detail = AwsAccountConnectionDetail.create(read_role_ref=None, region_label="eu-west-2", environment="production")
    assert detail.read_role_ref is None


@pytest.mark.parametrize(
    ("field_name", "values"),
    [
        (
            "read_role_ref",
            {"read_role_ref": f"role-{FAKE_ACCOUNT_ID}", "region_label": "us-east-1", "environment": "uat"},
        ),
        (
            "region_label",
            {"read_role_ref": "sbe-read", "region_label": f"us-east-1-{FAKE_ACCOUNT_ID}", "environment": "uat"},
        ),
        (
            "environment",
            {"read_role_ref": "sbe-read", "region_label": "us-east-1", "environment": FAKE_ACCOUNT_ID},
        ),
    ],
)
def test_D1_1_twelve_digit_account_id_is_refused_in_every_field(field_name: str, values: dict[str, str]) -> None:
    with pytest.raises(ConnectionDetailError, match="account ID") as excinfo:
        AwsAccountConnectionDetail.create(**values)
    assert excinfo.value.field == field_name
    assert FAKE_ACCOUNT_ID not in str(excinfo.value), "the rejected value must not be echoed"


def test_D1_1_account_id_inside_a_role_reference_is_refused_even_when_not_at_the_start() -> None:
    with pytest.raises(ConnectionDetailError, match="account ID"):
        AwsAccountConnectionDetail.create(
            read_role_ref=f"sbe-{FAKE_ACCOUNT_ID}-read", region_label="us-east-1", environment="uat"
        )


@pytest.mark.parametrize(
    "role_ref",
    ["arn:aws:iam::role/sbe-read", "role/with-slash", "scheme:with-colon", ""],
)
def test_D1_1_role_reference_that_is_an_arn_or_malformed_is_refused(role_ref: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        AwsAccountConnectionDetail.create(read_role_ref=role_ref, region_label="us-east-1", environment="uat")
    assert excinfo.value.field == "read_role_ref"


@pytest.mark.parametrize("region", ["", "US-EAST-1", "us-east", "mock-region", "us-east-1; rm"])
def test_D1_1_malformed_region_label_is_refused(region: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        AwsAccountConnectionDetail.create(read_role_ref="sbe-read", region_label=region, environment="uat")
    assert excinfo.value.field == "region_label"


@pytest.mark.parametrize("environment", ["", "dev", "Production", "prod"])
def test_D1_1_environment_outside_the_allowed_list_is_refused(environment: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        AwsAccountConnectionDetail.create(read_role_ref="sbe-read", region_label="us-east-1", environment=environment)
    assert excinfo.value.field == "environment"


# ---------------------------------------------------------------------------------------------------------------------
# D1-2: repository connection detail (local source only)


def test_D1_2_repository_detail_returns_reference_and_branch_only(tmp_path: Path) -> None:
    detail = RepositoryConnectionDetail.create(
        repo_ref="sbe-org/sbe-terraform-sample", default_branch="main", source_repo=str(tmp_path)
    )
    assert detail.public() == {"repo_ref": "sbe-org/sbe-terraform-sample", "default_branch": "main"}
    assert detail.source_path == tmp_path
    assert str(tmp_path) not in str(detail.public())


def test_D1_2_repository_detail_without_a_source_path_is_allowed() -> None:
    detail = RepositoryConnectionDetail.create(
        repo_ref="sbe-org/sbe-terraform-sample", default_branch="main", source_repo=None
    )
    assert detail.source_path is None


@pytest.mark.parametrize(
    "source",
    [
        "https://example.invalid/sbe/sbe-terraform-source.git",
        "git@example.invalid:sbe/sbe-terraform-source.git",
        "ssh://example.invalid/sbe/source",
        "file://C:/sbe/source",
    ],
)
def test_D1_2_remote_source_is_refused_because_github_is_not_connected_in_this_stage(source: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        local_source_path(source)
    assert excinfo.value.field == "source_repo"


def test_D1_2_relative_local_path_is_refused() -> None:
    with pytest.raises(ConnectionDetailError, match="absolute"):
        local_source_path("sbe-terraform-sample")


def test_D1_2_blank_source_is_treated_as_not_configured() -> None:
    assert local_source_path("   ") is None
    assert local_source_path(None) is None


def test_D1_2_source_repo_is_read_from_the_environment_mapping_only() -> None:
    assert source_repo_from_environ({"SBE_SOURCE_REPO": "/srv/sample"}) == "/srv/sample"
    assert source_repo_from_environ({}) is None


@pytest.mark.parametrize("repo_ref", ["sbe-org", "a/b/c", "owner/", "/name", f"owner/{FAKE_ACCOUNT_ID}"])
def test_D1_2_malformed_repository_reference_is_refused(repo_ref: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        RepositoryConnectionDetail.create(repo_ref=repo_ref, default_branch="main", source_repo=None)
    assert excinfo.value.field == "repo_ref"
    assert FAKE_ACCOUNT_ID not in str(excinfo.value)


@pytest.mark.parametrize("branch", ["", "-main", "release..1", "main/", "feat branch", "main.", f"b{FAKE_ACCOUNT_ID}"])
def test_D1_2_malformed_default_branch_is_refused(branch: str) -> None:
    with pytest.raises(ConnectionDetailError) as excinfo:
        RepositoryConnectionDetail.create(repo_ref="sbe-org/sample", default_branch=branch, source_repo=None)
    assert excinfo.value.field == "default_branch"


# ---------------------------------------------------------------------------------------------------------------------
# D1-3: SBE_DISCOVERY_MINUTES


def test_D1_3_default_interval_is_60_minutes_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SBE_DISCOVERY_MINUTES", raising=False)
    assert AppSettings.from_env().discovery_minutes == 60


def test_D1_3_blank_value_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "  ")
    assert AppSettings.from_env().discovery_minutes == 60


def test_D1_3_zero_disables_the_scheduled_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "0")
    assert AppSettings.from_env().discovery_minutes == 0


@pytest.mark.parametrize(("raw", "expected"), [("1", 1), ("15", 15), ("10080", 10080)])
def test_D1_3_positive_interval_within_one_week_is_accepted(raw: str, expected: int) -> None:
    assert parse_discovery_minutes(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "1.5", "-5", "-0", "10081", "99999999", "1e3", "\u00b2", "5 minutes"])
def test_D1_3_invalid_interval_is_refused_at_startup(raw: str) -> None:
    with pytest.raises(ConfigError, match="SBE_DISCOVERY_MINUTES"):
        parse_discovery_minutes(raw)


def test_D1_3_invalid_interval_is_refused_by_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_DISCOVERY_MINUTES", "soon")
    with pytest.raises(ConfigError, match="SBE_DISCOVERY_MINUTES"):
        AppSettings.from_env()
