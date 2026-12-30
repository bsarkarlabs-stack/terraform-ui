"""Stage F conflict check (phase 02f, F.4) and isolated validator (F.2 runner, F.13 isolation).

T-F2-04 and T-F13-02 test app/domain/validator_env.py. T-F2-01 to T-F2-03 judge fmt and validate
failures through ValidationService and assert the job folder is removed. T-F13-01 and T-F13-03
assert the current runner, worker and check scripts: `--network none` and CHECK_TIMEOUT. T-F13-04
asserts job cleanup after success, failure and an unavailable timeout. The F.4 conflict checks
are still pending.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.request_state import RequestState
from app.domain.validator_env import (
    ALLOWED_NAMES,
    build_validator_env,
    dropped_env_names,
    is_credential_name,
)
from app.services.validation import ValidationService
from tests.validation_support import PASS, MemoryStore, log, make_source, note, request_for, simulated_worker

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

REPO_ROOT = Path(__file__).resolve().parents[3]
VALIDATOR = REPO_ROOT / "validator"

pending_F4 = pytest.mark.xfail(strict=True, reason="F.4 not implemented")

FMT_FAIL = (1, log(fmt=1, tflint=0, trivy=0, init=0, validate=0), {})
VALIDATE_FAIL = (1, log(fmt=0, tflint=0, trivy=0, init=0, validate=1), {})
STEP_TIMEOUT = (1, log(fmt=0, tflint=124), {})


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(REPO_ROOT)}"
    return path.read_text(encoding="utf-8")


def _compose_service(compose: str, name: str) -> str:
    lines = compose.splitlines()
    start = next((i for i, line in enumerate(lines) if line == f"  {name}:"), None)
    assert start is not None, f"compose service {name} is missing"
    end = next(
        (i for i, line in enumerate(lines[start + 1 :], start + 1) if line and not line.startswith(" ")),
        len(lines),
    )
    for i in range(start + 1, end):
        if lines[i].startswith("  ") and not lines[i].startswith("    ") and lines[i].rstrip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


def _service(tmp_path: Path, store: MemoryStore) -> ValidationService:
    return ValidationService(tmp_path / "work", store, max_attempts=3, wait_seconds=20.0, poll_seconds=0.02)


def _job_leftovers(tmp_path: Path) -> list[Path]:
    jobs = tmp_path / "work" / "_validation"
    return list(jobs.iterdir()) if jobs.is_dir() else []


def test_T_F2_01_stage_f_fmt_violation_becomes_needs_correction(tmp_path: Path) -> None:
    """T-F2-01 (F.2): `terraform fmt -check` failing in the workspace moves the request to NeedsCorrection."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": FMT_FAIL}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.stage) == ("failed", "checks")
    assert outcome.next_state is RequestState.NEEDS_CORRECTION
    assert "terraform-fmt" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F2_02_stage_f_validate_error_becomes_needs_correction(tmp_path: Path) -> None:
    """T-F2-02 (F.2): `terraform validate` failing in the workspace moves the request to NeedsCorrection."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": VALIDATE_FAIL}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.stage) == ("failed", "checks")
    assert outcome.next_state is RequestState.NEEDS_CORRECTION
    assert "terraform-validate" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F2_03_stage_f_workspace_deleted_after_the_run(tmp_path: Path) -> None:
    """T-F2-03 (F.2): the disposable workspace folder does not exist after the run, on success and on failure."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        passed = _service(tmp_path, MemoryStore()).validate(request_for(source, note(), "req-0a1b2c3d"))
    after_pass = _job_leftovers(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": FMT_FAIL}):
        failed = _service(tmp_path, MemoryStore()).validate(request_for(source, note("fmt"), "req-0a1b2c3e"))

    assert passed.status == "passed"
    assert failed.status == "failed"
    assert after_pass == []
    assert _job_leftovers(tmp_path) == []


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


def test_T_F13_01_network_call_from_inside_validator_fails() -> None:
    """A network call from inside the validator fails: the runner disables the network and the check refuses a live interface."""
    run_sh = _read(VALIDATOR / "run.sh")
    check_sh = _read(VALIDATOR / "check.sh")
    validator = _compose_service(_read(REPO_ROOT / "docker-compose.yml"), "validator")

    assert "--network none" in run_sh
    assert "network_mode: none" in validator
    assert "network interface is up" in check_sh
    assert "network route present" in check_sh
    assert 'die 4 "network interface is up"' in check_sh
    assert 'die 4 "network route present"' in check_sh


def test_T_F13_03_runaway_step_killed_at_time_limit(tmp_path: Path) -> None:
    """A step that runs past the per-step limit (default 120 s) is killed and is never a pass."""
    check_sh = _read(VALIDATOR / "check.sh")
    worker_sh = _read(VALIDATOR / "worker.sh")
    run_sh = _read(VALIDATOR / "run.sh")

    assert "T=${CHECK_TIMEOUT:-120}" in check_sh
    assert "T=${CHECK_TIMEOUT:-120}" in worker_sh
    assert 'CHECK_TIMEOUT="${CHECK_TIMEOUT:-120}"' in run_sh
    assert 'timeout "$T" "$@"' in check_sh
    assert 'timeout "$T" tflint' in worker_sh
    assert 'timeout "$T" trivy' in worker_sh
    assert "WALL=${SBE_JOB_TIMEOUT:-600}" in worker_sh
    assert 'unavailable "$1" timeout' in worker_sh

    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": STEP_TIMEOUT}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state, outcome.terminal) == ("unavailable", None, False)
    assert outcome.status != "passed"
    assert "validator-unavailable" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F13_04_workspace_deleted_after_run_on_success_and_failure(tmp_path: Path) -> None:
    """The workspace is removed after a successful run, a failed run, and an unavailable timeout."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        passed = _service(tmp_path, MemoryStore()).validate(request_for(source, note(), "req-0a1b2c3d"))
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": VALIDATE_FAIL}):
        failed = _service(tmp_path, MemoryStore()).validate(request_for(source, note("validate"), "req-0a1b2c3e"))
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": STEP_TIMEOUT}):
        timed_out = _service(tmp_path, MemoryStore()).validate(request_for(source, note("timeout"), "req-0a1b2c3f"))

    assert (passed.status, failed.status, timed_out.status) == ("passed", "failed", "unavailable")
    assert _job_leftovers(tmp_path) == []


@pending_F4
def test_T_F4_01_same_stack_blocked_with_the_other_request_code() -> None:
    """Expected: a second open request for the same stack is blocked and the report names the other request code."""
    raise NotImplementedError("local conflict check (F4-1) is not built yet")


@pending_F4
def test_T_F4_02_different_stack_allowed() -> None:
    """Expected: an open request on a different stack does not block a new request."""
    raise NotImplementedError("local conflict check (F4-1) is not built yet")
