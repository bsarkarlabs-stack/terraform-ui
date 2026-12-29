"""Stage F conflict check (phase 02f, F.4) and isolated validator (F.2 runner, F.13 isolation).

The domain parts that exist are tested here: the child environment allowlist (app/domain/validator_env.py) for
T-F2-04 and T-F13-02. The runner, the container, the workspace and the conflict check are not built yet, so those
tests are pending.
"""

from __future__ import annotations

import pytest

from app.domain.validator_env import (
    ALLOWED_NAMES,
    build_validator_env,
    dropped_env_names,
    is_credential_name,
)

WORKSPACE = "/work/validation/ws-0000stagef"
FAKE_CREDENTIALS = {
    "AWS_ACCESS_KEY_ID": "FAKE_ACCESS_KEY_VALUE_FOR_TEST",
    "AWS_SECRET_ACCESS_KEY": "FAKE_SECRET_VALUE_FOR_TEST",
    "AWS_SESSION_TOKEN": "FAKE_SESSION_VALUE_FOR_TEST",
    "TF_VAR_db_password": "FAKE_TF_VAR_VALUE_FOR_TEST",
}
HOST_ENV = {
    "PATH": "/usr/local/bin:/usr/bin",
    "HOME": "/home/host-user-placeholder",
    "LANG": "C.UTF-8",
    **FAKE_CREDENTIALS,
}

pending_F2 = pytest.mark.xfail(strict=True, reason="F.2 not implemented")
pending_F4 = pytest.mark.xfail(strict=True, reason="F.4 not implemented")
pending_F13 = pytest.mark.xfail(strict=True, reason="F.13 not implemented")


@pending_F2
def test_T_F2_01_stage_f_fmt_violation_becomes_needs_correction() -> None:
    """T-F2-01 (F.2): `terraform fmt -check` failing in the workspace moves the request to NeedsCorrection."""
    raise NotImplementedError("validation runner fmt step (F2-2) is not built yet")


@pending_F2
def test_T_F2_02_stage_f_validate_error_becomes_needs_correction() -> None:
    """T-F2-02 (F.2): `terraform validate` failing in the workspace moves the request to NeedsCorrection."""
    raise NotImplementedError("validation runner validate step (F2-2) is not built yet")


@pending_F2
def test_T_F2_03_stage_f_workspace_deleted_after_the_run() -> None:
    """T-F2-03 (F.2): the disposable workspace folder does not exist after the run, on success and on failure."""
    raise NotImplementedError("validation_workspace cleanup (F2-1) is not built yet")


def test_T_F2_04_stage_f_credential_variables_absent_from_child_environment() -> None:
    """T-F2-04 (F.2): credential variables are absent from the validator child environment."""
    child = build_validator_env(HOST_ENV, WORKSPACE)

    assert set(child) <= ALLOWED_NAMES
    assert not set(child) & set(FAKE_CREDENTIALS)
    assert all(value not in child.values() for value in FAKE_CREDENTIALS.values())
    assert set(FAKE_CREDENTIALS) <= set(dropped_env_names(HOST_ENV))


def test_T_F13_02_cloud_credential_variable_set_in_caller_is_absent_in_validator() -> None:
    child = build_validator_env(HOST_ENV, WORKSPACE)

    assert all(is_credential_name(name) for name in FAKE_CREDENTIALS)
    assert not any(is_credential_name(name) for name in child)
    assert child["HOME"] == WORKSPACE


@pending_F13
def test_T_F13_01_network_call_from_inside_validator_fails() -> None:
    """Expected: a network call from inside the validator container or subprocess fails."""
    raise NotImplementedError("validator container and network restriction (F13-1, F13-2) are not built yet")


@pending_F13
def test_T_F13_03_runaway_step_killed_at_time_limit() -> None:
    """Expected: a step that runs past the per-step limit (default 120 s) is killed and returns validation_timeout."""
    raise NotImplementedError("per-step time limit in the validator runner (F13-2) is not built yet")


@pending_F13
def test_T_F13_04_workspace_deleted_after_run_on_success_and_failure() -> None:
    """Expected: the workspace is removed after a successful run and after a failed run."""
    raise NotImplementedError("workspace removal after the run (F13-1) is not built yet")


@pending_F4
def test_T_F4_01_same_stack_blocked_with_the_other_request_code() -> None:
    """Expected: a second open request for the same stack is blocked and the report names the other request code."""
    raise NotImplementedError("local conflict check (F4-1) is not built yet")


@pending_F4
def test_T_F4_02_different_stack_allowed() -> None:
    """Expected: an open request on a different stack does not block a new request."""
    raise NotImplementedError("local conflict check (F4-1) is not built yet")
