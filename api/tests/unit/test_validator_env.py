"""F2-1: the validator child environment is an allowlist; cloud credentials are dropped and never echoed.

All values below are placeholders. No real credential, account or ARN appears in this file.
"""

from __future__ import annotations

import pytest

from app.domain.validator_env import (
    ALLOWED_NAMES,
    TF_IN_AUTOMATION_VALUE,
    build_validator_env,
    dropped_env_names,
    is_credential_name,
)

WORKSPACE = "/work/validation/ws-0000test"

CREDENTIAL_HOST_ENV = {
    "AWS_ACCESS_KEY_ID": "FAKE_AWS_ACCESS_KEY_FOR_TEST",
    "AWS_SECRET_ACCESS_KEY": "FAKE_AWS_SECRET_FOR_TEST",
    "AWS_SESSION_TOKEN": "FAKE_AWS_SESSION_FOR_TEST",
    "AWS_PROFILE": "FAKE_PROFILE_FOR_TEST",
    "GOOGLE_APPLICATION_CREDENTIALS": "FAKE_GOOGLE_PATH_FOR_TEST",
    "AZURE_CLIENT_SECRET": "FAKE_AZURE_SECRET_FOR_TEST",
    "ARM_CLIENT_SECRET": "FAKE_ARM_SECRET_FOR_TEST",
    "TF_VAR_db_password": "FAKE_TF_VAR_FOR_TEST",
    "TF_TOKEN_app_terraform_io": "FAKE_TF_TOKEN_FOR_TEST",
    "GITHUB_TOKEN": "FAKE_GITHUB_TOKEN_FOR_TEST",
    "GH_TOKEN": "FAKE_GH_TOKEN_FOR_TEST",
    "CURSOR_API_KEY": "FAKE_CURSOR_KEY_FOR_TEST",
    "SBE_MCP_TOKEN": "FAKE_MCP_TOKEN_FOR_TEST",
    "MY_SERVICE_PASSWORD": "FAKE_PASSWORD_FOR_TEST",
    "SOME_PRIVATE_KEY": "FAKE_PRIVATE_KEY_FOR_TEST",
}
HOST_ENV = {
    "PATH": "/usr/local/bin:/usr/bin",
    "HOME": "/home/host-user-placeholder",
    "TF_IN_AUTOMATION": "0",
    "LANG": "C.UTF-8",
    **CREDENTIAL_HOST_ENV,
}


def test_T_F2_01_allowlist_keys_only_are_passed() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)

    assert set(env) == {"PATH", "HOME", "TF_IN_AUTOMATION"}
    assert set(env) <= ALLOWED_NAMES


def test_T_F2_02_home_is_the_workspace_not_the_host_home() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)

    assert env["HOME"] == WORKSPACE
    assert env["HOME"] != HOST_ENV["HOME"]


def test_T_F2_03_tf_in_automation_is_fixed_and_path_comes_from_host() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)

    assert env["TF_IN_AUTOMATION"] == TF_IN_AUTOMATION_VALUE == "1"
    assert env["PATH"] == HOST_ENV["PATH"]


def test_T_F2_04_every_credential_variable_is_dropped() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)

    for name in CREDENTIAL_HOST_ENV:
        assert name not in env


def test_T_F2_05_dropped_values_are_never_in_the_environment_or_the_audit() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)
    audit = dropped_env_names(HOST_ENV)

    for value in CREDENTIAL_HOST_ENV.values():
        assert value not in env.values()
        assert value not in repr(audit)
        assert value not in str(audit)


def test_T_F2_06_audit_lists_every_dropped_name_sorted_and_never_path() -> None:
    audit = dropped_env_names(HOST_ENV)

    assert audit == tuple(sorted(audit))
    assert "PATH" not in audit
    assert set(CREDENTIAL_HOST_ENV) <= set(audit)
    assert {"LANG", "HOME", "TF_IN_AUTOMATION"} <= set(audit)
    assert all(isinstance(name, str) for name in audit)


def test_T_F2_07_audit_and_environment_together_account_for_every_host_name() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)
    audit = set(dropped_env_names(HOST_ENV))

    assert audit | {"PATH"} == set(HOST_ENV)
    assert not audit & {"PATH"}
    assert set(env) == {"PATH", "HOME", "TF_IN_AUTOMATION"}


def test_T_F2_08_windows_style_path_name_is_used_once() -> None:
    env = build_validator_env({"Path": "C:\\Tools;C:\\Windows"}, WORKSPACE)

    assert env == {"TF_IN_AUTOMATION": "1", "HOME": WORKSPACE, "PATH": "C:\\Tools;C:\\Windows"}
    assert dropped_env_names({"Path": "C:\\Tools;C:\\Windows"}) == ()


def test_T_F2_09_missing_path_is_omitted_not_invented() -> None:
    env = build_validator_env({"HOME": "/host"}, WORKSPACE)

    assert "PATH" not in env
    assert env == {"TF_IN_AUTOMATION": "1", "HOME": WORKSPACE}


def test_T_F2_10_empty_host_environment_gives_only_the_fixed_values() -> None:
    env = build_validator_env({}, WORKSPACE)

    assert env == {"TF_IN_AUTOMATION": "1", "HOME": WORKSPACE}
    assert dropped_env_names({}) == ()


def test_T_F2_11_empty_workspace_is_refused_without_echoing_a_value() -> None:
    with pytest.raises(ValueError) as raised:
        build_validator_env(HOST_ENV, "   ")

    assert "FAKE_" not in str(raised.value)


def test_T_F2_12_inputs_are_not_mutated() -> None:
    host = dict(HOST_ENV)

    build_validator_env(host, WORKSPACE)
    dropped_env_names(host)

    assert host == HOST_ENV


def test_T_F2_13_output_values_are_all_strings() -> None:
    env = build_validator_env(HOST_ENV, WORKSPACE)

    assert all(isinstance(key, str) and isinstance(value, str) for key, value in env.items())


@pytest.mark.parametrize(
    "name",
    [
        "AWS_ACCESS_KEY_ID",
        "aws_profile",
        "GOOGLE_CLOUD_PROJECT",
        "AZURE_TENANT_ID",
        "ARM_SUBSCRIPTION_ID",
        "TF_VAR_region",
        "GITHUB_ACTOR",
        "MY_API_TOKEN",
        "DB_SECRET",
        "DB_PASSWORD",
        "SSH_KEY_FILE",
        "CREDENTIAL_PATH",
    ],
)
def test_T_F2_14_credential_shaped_names_are_recognised(name: str) -> None:
    assert is_credential_name(name) is True


@pytest.mark.parametrize("name", sorted(ALLOWED_NAMES))
def test_T_F2_15_allowlisted_names_are_not_credential_shaped(name: str) -> None:
    assert is_credential_name(name) is False
