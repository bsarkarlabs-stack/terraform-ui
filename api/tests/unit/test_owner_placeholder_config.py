"""Unit tests for the owner placeholder configuration (dev-14; design docs/design/auth.md).

Every value here is a clearly fake placeholder or a fake override. No real person, GitHub login, organisation,
account ID or ARN appears in this file.
"""

from __future__ import annotations

import pytest

from app.config import (
    DEFAULT_APPROVERS,
    DEFAULT_AUTOMATION_REPO,
    DEFAULT_GITHUB_LOGINS,
    DEFAULT_IDP_NAME,
    DEFAULT_MEMBERSHIP,
    DEFAULT_TEAM,
    OWNER_ROLES,
    OWNER_SUPPLIED_STATUS,
    PLACEHOLDER_STATUS,
    AppSettings,
    ConfigError,
    OwnerConfig,
    OwnerValue,
)

OWNER_ENV_NAMES = (
    "SBE_OWNER_IDP_NAME",
    "SBE_OWNER_TEAM",
    "SBE_OWNER_GITHUB_LOGINS",
    "SBE_OWNER_MEMBERSHIP",
    "SBE_OWNER_APPROVERS",
    "SBE_OWNER_AUTOMATION_REPO",
)


def _clear_owner_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OWNER_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def _outside_local(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    # The autouse conftest sets SBE_STORE=memory, which is refused outside local and test. Use the real store mode.
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("SBE_STORE", "postgres")


def _outside_local(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    # The autouse conftest sets SBE_STORE=memory, which is refused outside local and test. Use the real store mode.
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("SBE_STORE", "postgres")


# ---------------------------------------------------------------------------------------------------------------------
# OWNER-1: defaults load


def test_OWNER_1_defaults_are_the_clearly_fake_placeholders() -> None:
    owner = OwnerConfig.from_environ({})
    assert owner.idp_name.value == "placeholder-idp" == DEFAULT_IDP_NAME
    assert owner.team.value == "placeholder-team" == DEFAULT_TEAM
    assert tuple(login.value for login in owner.github_logins) == DEFAULT_GITHUB_LOGINS
    assert DEFAULT_GITHUB_LOGINS == ("github-user-placeholder-1", "github-user-placeholder-2")
    assert tuple((line.github_login.value, line.role.value) for line in owner.membership) == DEFAULT_MEMBERSHIP
    assert tuple(approver.value for approver in owner.approvers) == DEFAULT_APPROVERS
    assert DEFAULT_APPROVERS == ("approver-placeholder-1", "approver-placeholder-2")
    assert owner.automation_repo.value == "placeholder-automation-repo" == DEFAULT_AUTOMATION_REPO


def test_OWNER_1_app_settings_load_the_defaults_when_no_owner_variable_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    settings = AppSettings.from_env()
    assert settings.owner == OwnerConfig.placeholders()
    assert settings.owner.idp_name.value == "placeholder-idp"
    assert settings.owner.automation_repo.value == "placeholder-automation-repo"


def test_OWNER_1_blank_owner_variables_mean_the_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OWNER_ENV_NAMES:
        monkeypatch.setenv(name, "   ")
    owner = AppSettings.from_env().owner
    assert owner == OwnerConfig.placeholders()


# ---------------------------------------------------------------------------------------------------------------------
# OWNER-2: environment override


def test_OWNER_2_env_values_override_the_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_IDP_NAME", "test-idp-override")
    monkeypatch.setenv("SBE_OWNER_TEAM", "test-team-override")
    monkeypatch.setenv("SBE_OWNER_GITHUB_LOGINS", "test-login-a, test-login-b")
    monkeypatch.setenv("SBE_OWNER_MEMBERSHIP", "test-login-a:viewer,test-login-b:admin")
    monkeypatch.setenv("SBE_OWNER_APPROVERS", "test-approver-a,test-approver-b,test-approver-c")
    monkeypatch.setenv("SBE_OWNER_AUTOMATION_REPO", "test-automation-override")
    owner = AppSettings.from_env().owner
    assert owner.idp_name.value == "test-idp-override"
    assert owner.team.value == "test-team-override"
    assert tuple(login.value for login in owner.github_logins) == ("test-login-a", "test-login-b")
    assert tuple((line.github_login.value, line.role.value) for line in owner.membership) == (
        ("test-login-a", "viewer"),
        ("test-login-b", "admin"),
    )
    assert tuple(approver.value for approver in owner.approvers) == (
        "test-approver-a",
        "test-approver-b",
        "test-approver-c",
    )
    assert owner.automation_repo.value == "test-automation-override"


def test_OWNER_2_overridden_values_have_the_owner_supplied_status(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_TEAM", "test-team-override")
    owner = AppSettings.from_env().owner
    assert owner.team.status == OWNER_SUPPLIED_STATUS
    assert owner.idp_name.status == PLACEHOLDER_STATUS


def test_OWNER_2_membership_login_must_be_a_listed_github_login(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_GITHUB_LOGINS", "test-login-a,test-login-b")
    # The default membership names placeholder logins, which are no longer listed: refused.
    with pytest.raises(ConfigError, match="SBE_OWNER_GITHUB_LOGINS"):
        AppSettings.from_env()


@pytest.mark.parametrize(
    "raw",
    [
        "test-login:not-a-role",
        "test-login",
        "test-login:viewer:extra",
    ],
)
def test_OWNER_2_malformed_membership_is_refused(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_GITHUB_LOGINS", "test-login")
    monkeypatch.setenv("SBE_OWNER_MEMBERSHIP", raw)
    with pytest.raises(ConfigError, match="SBE_OWNER_MEMBERSHIP"):
        AppSettings.from_env()


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("SBE_OWNER_IDP_NAME", "fake:role:test-role"),
        ("SBE_OWNER_TEAM", "9" * 12),
        ("SBE_OWNER_AUTOMATION_REPO", "org/repo"),
        ("SBE_OWNER_IDP_NAME", "x" * 64),
        ("SBE_OWNER_GITHUB_LOGINS", "bad login"),
    ],
)
def test_OWNER_2_arn_account_id_path_and_overlong_values_are_refused(
    monkeypatch: pytest.MonkeyPatch, name: str, raw: str
) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv(name, raw)
    with pytest.raises(ConfigError, match=name):
        AppSettings.from_env()


# ---------------------------------------------------------------------------------------------------------------------
# OWNER-3: placeholder status is present


def test_OWNER_3_every_default_value_carries_the_placeholder_status() -> None:
    owner = OwnerConfig.placeholders()
    assert owner.idp_name.status == PLACEHOLDER_STATUS == "PLACEHOLDER-OWNER-REVIEW"
    assert owner.team.status == PLACEHOLDER_STATUS
    assert owner.automation_repo.status == PLACEHOLDER_STATUS
    assert all(login.status == PLACEHOLDER_STATUS for login in owner.github_logins)
    assert all(approver.status == PLACEHOLDER_STATUS for approver in owner.approvers)
    for line in owner.membership:
        assert line.github_login.status == PLACEHOLDER_STATUS
        assert line.role.status == PLACEHOLDER_STATUS
    assert owner.uses_placeholders is True


def test_OWNER_3_public_view_shows_value_and_status_for_every_fact() -> None:
    public = OwnerConfig.placeholders().public()
    assert public["idp_name"] == {"value": "placeholder-idp", "status": "PLACEHOLDER-OWNER-REVIEW"}
    assert public["team"] == {"value": "placeholder-team", "status": "PLACEHOLDER-OWNER-REVIEW"}
    assert public["automation_repo"] == {
        "value": "placeholder-automation-repo",
        "status": "PLACEHOLDER-OWNER-REVIEW",
    }
    assert public["github_logins"] == [
        {"value": "github-user-placeholder-1", "status": "PLACEHOLDER-OWNER-REVIEW"},
        {"value": "github-user-placeholder-2", "status": "PLACEHOLDER-OWNER-REVIEW"},
    ]
    assert public["approvers"] == [
        {"value": "approver-placeholder-1", "status": "PLACEHOLDER-OWNER-REVIEW"},
        {"value": "approver-placeholder-2", "status": "PLACEHOLDER-OWNER-REVIEW"},
    ]
    assert public["membership"] == [
        {
            "github_login": {"value": "github-user-placeholder-1", "status": "PLACEHOLDER-OWNER-REVIEW"},
            "role": {"value": "requester", "status": "PLACEHOLDER-OWNER-REVIEW"},
        },
        {
            "github_login": {"value": "github-user-placeholder-2", "status": "PLACEHOLDER-OWNER-REVIEW"},
            "role": {"value": "approver", "status": "PLACEHOLDER-OWNER-REVIEW"},
        },
    ]


def test_OWNER_3_placeholder_status_is_detected_even_when_set_through_the_environment() -> None:
    owner = OwnerConfig.from_environ({"SBE_OWNER_TEAM": "placeholder-team"})
    assert owner.team == OwnerValue(value="placeholder-team", status=PLACEHOLDER_STATUS)


def test_OWNER_3_membership_roles_match_the_rbac_roles() -> None:
    from app.auth.rbac import PERMISSIONS

    known_roles = frozenset().union(*PERMISSIONS.values())
    assert frozenset(OWNER_ROLES) == known_roles


# ---------------------------------------------------------------------------------------------------------------------
# OWNER-4: approver minimum of two


def test_OWNER_4_a_single_approver_is_refused_by_the_environment_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_APPROVERS", "approver-placeholder-1")
    with pytest.raises(ConfigError, match="at least 2"):
        AppSettings.from_env()


def test_OWNER_4_a_single_approver_is_refused_by_the_validator_on_construction() -> None:
    with pytest.raises(ConfigError, match="at least 2"):
        OwnerConfig(
            idp_name=OwnerValue.of("placeholder-idp"),
            team=OwnerValue.of("placeholder-team"),
            github_logins=(OwnerValue.of("github-user-placeholder-1"),),
            membership=(),
            approvers=(OwnerValue.of("approver-placeholder-1"),),
            automation_repo=OwnerValue.of("placeholder-automation-repo"),
        )


def test_OWNER_4_separator_only_approver_list_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_APPROVERS", " , ")
    # A list with only separators is blank: the default two apply, so this must not be refused.
    assert AppSettings.from_env().owner.approvers == OwnerConfig.placeholders().approvers


def test_OWNER_4_two_entries_for_the_same_approver_do_not_count(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_APPROVERS", "test-approver-a,test-approver-a")
    with pytest.raises(ConfigError, match="twice"):
        AppSettings.from_env()


def test_OWNER_4_two_distinct_approvers_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("SBE_OWNER_APPROVERS", "test-approver-a,test-approver-b")
    owner = AppSettings.from_env().owner
    assert [approver.value for approver in owner.approvers] == ["test-approver-a", "test-approver-b"]


# ---------------------------------------------------------------------------------------------------------------------
# OWNER-5: fail closed outside APP_ENV=local


@pytest.mark.parametrize("app_env", ["production", "test", "staging", ""])
def test_OWNER_5_placeholders_are_refused_outside_local(monkeypatch: pytest.MonkeyPatch, app_env: str) -> None:
    _clear_owner_env(monkeypatch)
    _outside_local(monkeypatch, app_env)
    settings = AppSettings.from_env()
    with pytest.raises(ConfigError, match="refused outside APP_ENV=local") as excinfo:
        settings.require_owner_config()
    message = str(excinfo.value)
    assert "idp_name" in message
    assert "approvers[0]" in message
    assert "automation_repo" in message


def test_OWNER_5_placeholders_are_allowed_with_app_env_local(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    monkeypatch.setenv("APP_ENV", "local")
    settings = AppSettings.from_env()
    assert settings.require_owner_config().uses_placeholders is True


def test_OWNER_5_owner_supplied_values_pass_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    _outside_local(monkeypatch, "production")
    monkeypatch.setenv("SBE_OWNER_IDP_NAME", "test-idp-override")
    monkeypatch.setenv("SBE_OWNER_TEAM", "test-team-override")
    monkeypatch.setenv("SBE_OWNER_GITHUB_LOGINS", "test-login-a,test-login-b")
    monkeypatch.setenv("SBE_OWNER_MEMBERSHIP", "test-login-a:approver,test-login-b:requester")
    monkeypatch.setenv("SBE_OWNER_APPROVERS", "test-approver-a,test-approver-b")
    monkeypatch.setenv("SBE_OWNER_AUTOMATION_REPO", "test-automation-override")
    settings = AppSettings.from_env()
    owner = settings.require_owner_config()
    assert owner.uses_placeholders is False
    assert owner.placeholder_fields() == ()


def test_OWNER_5_only_the_remaining_placeholders_are_named_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_owner_env(monkeypatch)
    _outside_local(monkeypatch, "production")
    monkeypatch.setenv("SBE_OWNER_TEAM", "test-team-override")
    with pytest.raises(ConfigError) as excinfo:
        AppSettings.from_env().require_owner_config()
    message = str(excinfo.value)
    assert "(team" not in message and "team," not in message
    assert "idp_name" in message


def test_OWNER_5_the_owner_config_is_not_checked_at_settings_load(monkeypatch: pytest.MonkeyPatch) -> None:
    # Loading settings must not fail for placeholders: that would break every non-local test run and the
    # compose stack. The refusal happens when owner facts are used (require_owner_config).
    _clear_owner_env(monkeypatch)
    _outside_local(monkeypatch, "production")
    assert AppSettings.from_env().owner.uses_placeholders is True
