"""T-F01 and the orchestration of T-F03: pre-init refusals start no validator; results are judged strictly.

The validator here is a SIMULATED worker thread that writes result files. The real one is covered by
test_validation_real_validator.py.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from app.domain.request_state import RequestState
from app.services.validation import ValidationService
from tests.validation_support import (
    PASS,
    STACK,
    MemoryStore,
    commit,
    log,
    make_source,
    note,
    request_for,
    simulated_worker,
    symlink,
    write,
)

MAIN_WITH_PROVIDER = f"{STACK}/main.tf"


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return make_source(tmp_path)


def service(tmp_path: Path, store: MemoryStore, max_attempts: int = 3, wait: float = 20.0) -> ValidationService:
    return ValidationService(tmp_path / "work", store, max_attempts=max_attempts, wait_seconds=wait, poll_seconds=0.02)


def executable(clone: Path) -> None:
    write(f"{STACK}/request.tf", b"# x\n")(clone)
    (clone / STACK / "request.tf").chmod(0o755)


NEGATIVE: list[tuple[str, Callable[[Path], None]]] = [
    ("path-outside-stack", write("other/request.tf", b"# x\n")),
    ("path-outside-stack", write(f"{STACK}/modules/request.tf", b"# x\n")),
    ("path-outside-stack", write(".github/workflows/deploy.yml", b"on: push\n")),
    ("file-type", write(f"{STACK}/deploy.sh", b"echo hi\n")),
    ("file-type", write(f"{STACK}/.terraform.lock.hcl", b"# x\n")),
    ("lock-file", write(f"{STACK}/.terraform.lock.hcl", b"# x\n")),
    ("symlink", symlink(f"{STACK}/link.tf")),
    ("file-mode", executable),
    ("binary-content", write(f"{STACK}/blob.tf", b"# x\0\x01\x02\n")),
    ("diff-too-large", write(f"{STACK}/big.tf", b"# padding padding\n" * 13_000)),
    ("aws-account-id", write(f"{STACK}/request.tf", b"# account 123456789012\n")),
    ("hcl-syntax", write(f"{STACK}/request.tf", b"{{{\n")),
    ("provider-block", write(MAIN_WITH_PROVIDER, b'provider "aws" {}\n')),
    ("no-stack", write(MAIN_WITH_PROVIDER, b"# emptied\n")),
]


@pytest.mark.parametrize(("rule", "change"), NEGATIVE, ids=[f"{i}-{rule}" for i, (rule, _) in enumerate(NEGATIVE)])
def test_rejected_input_never_reaches_the_validator(
    tmp_path: Path, source: Path, rule: str, change: Callable[[Path], None]
) -> None:
    store = MemoryStore()
    outcome = service(tmp_path, store).validate(request_for(source, change))

    assert (outcome.status, outcome.stage) == ("failed", "pre_init")
    assert rule in {finding.rule_id for finding in outcome.feedback.findings}
    assert outcome.next_state is RequestState.NEEDS_CORRECTION
    assert not (tmp_path / "work" / "_validation").exists()  # zero validator invocations
    assert store.runs == [outcome]


def test_oversized_file_is_refused_even_when_the_change_is_small(tmp_path: Path) -> None:
    big = b"# padding padding\n" * 12_000
    source = make_source(tmp_path, extra={f"{STACK}/big.tf": big})
    outcome = service(tmp_path, MemoryStore()).validate(request_for(source, write(f"{STACK}/big.tf", big + b"# x\n")))

    assert [f.rule_id for f in outcome.feedback.findings] == ["file-size"]
    assert not (tmp_path / "work" / "_validation").exists()


def test_wrong_digest_and_moved_base_are_refused_before_any_job(tmp_path: Path, source: Path) -> None:
    good = request_for(source, note())
    checker = service(tmp_path, MemoryStore())
    wrong = checker.validate(replace(good, diff_sha256="0" * 64))
    commit(source, "someone else")
    moved = checker.validate(good)

    assert [f.rule_id for f in wrong.feedback.findings] == ["diff-digest-mismatch"]
    assert [f.rule_id for f in moved.feedback.findings] == ["base-moved"]
    assert not (tmp_path / "work" / "_validation").exists()


def test_clean_candidate_passes_and_the_job_folder_is_removed(tmp_path: Path, source: Path) -> None:
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}) as seen:
        outcome = service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state, outcome.mode) == ("passed", RequestState.VALIDATED, "simulated")
    assert len(seen) == 1 and list((tmp_path / "work" / "_validation").iterdir()) == []


@pytest.mark.parametrize(
    "candidate",
    [
        (3, "RESULT: FAIL(3) missing tool: trivy\n", {}),
        (137, "", {}),
        (1, log(fmt=0, tflint=124), {}),
        (1, log(fmt=0, tflint=1), {"tflint": {"issues": [], "errors": [{"message": "boom"}]}, "trivy": {}}),
        (1, "no phase lines", {}),
    ],
    ids=["missing-tool", "killed", "timeout", "tool-error", "unexplained"],
)
def test_tool_problem_is_unavailable_never_a_pass(
    tmp_path: Path, source: Path, candidate: tuple[int, str, dict[str, object]]
) -> None:
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": candidate}):
        outcome = service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state, outcome.terminal) == ("unavailable", None, False)


@pytest.mark.parametrize(
    "candidate_log",
    ["", "RESULT: PASS\n", log(fmt=0), log(fmt=0, tflint=0, trivy=0, init=0)],
    ids=["missing-log", "no-phase-lines", "truncated", "missing-validate"],
)
def test_exit_zero_without_five_phases_is_not_a_pass(
    tmp_path: Path, source: Path, candidate_log: str
) -> None:
    candidate = (0, candidate_log, {})
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": candidate}):
        outcome = service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state, outcome.terminal) == ("unavailable", None, False)
    assert outcome.status != "passed"


def test_base_exit_zero_without_five_phases_is_not_a_pass(tmp_path: Path, source: Path) -> None:
    base = (0, log(fmt=0, tflint=0), {})
    with simulated_worker(tmp_path / "work", {"base": base, "candidate": PASS}):
        outcome = service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state) == ("unavailable", None)


def test_changed_bytes_and_a_silent_worker_are_unavailable(tmp_path: Path, source: Path) -> None:
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}, tamper=True):
        tampered = service(tmp_path, MemoryStore()).validate(request_for(source, note()))
    silent = service(tmp_path, MemoryStore(), wait=0.1).validate(request_for(source, note()))

    assert (tampered.status, silent.status) == ("unavailable", "unavailable")


def test_only_findings_new_against_the_base_block(tmp_path: Path, source: Path) -> None:
    def trivy(*ids: str) -> dict[str, object]:
        items = [
            {"ID": i, "Status": "FAIL", "CauseMetadata": {"Resource": "aws_subnet.this", "StartLine": 40}} for i in ids
        ]
        return {"Results": [{"Target": "main.tf", "Misconfigurations": items}]}

    clean = {"issues": [], "errors": []}
    failing = log(fmt=0, tflint=0, trivy=1, init=0, validate=0)
    base = (1, failing, {"tflint": clean, "trivy": trivy("AWS-0001")})
    same = {"base": base, "candidate": base}
    worse = {"base": base, "candidate": (1, failing, {"tflint": clean, "trivy": trivy("AWS-0001", "AWS-0002")})}

    with simulated_worker(tmp_path / "work", same):
        kept = service(tmp_path, MemoryStore()).validate(request_for(source, note()))
    with simulated_worker(tmp_path / "work", worse):
        new = service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert kept.status == "passed"
    assert [(f.rule_id, f.path, f.line) for f in new.feedback.findings] == [("AWS-0002", f"{STACK}/main.tf", 40)]


def test_retry_limit_is_terminal_and_stops_invocations(tmp_path: Path, source: Path) -> None:
    store = MemoryStore()
    checker = service(tmp_path, store, max_attempts=2)
    bad = request_for(source, write("other/request.tf", b"# x\n"))
    first, second = checker.validate(bad), checker.validate(bad)
    third = checker.validate(request_for(source, note()))

    assert (first.terminal, first.feedback.findings[0].retryable) == (False, True)
    assert (second.terminal, second.feedback.findings[0].retryable) == (True, False)
    assert (third.stage, third.terminal) == ("retry_limit", True)
    assert not (tmp_path / "work" / "_validation").exists() and len(store.runs) == 2
    assert len(json.dumps(second.errors())) < 8192
