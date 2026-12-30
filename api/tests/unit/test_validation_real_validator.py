"""T-F03 with the REAL offline validator: terraform, tflint and trivy in validator/worker.sh.

Needs a worker running on the folder named by SBE_REAL_VALIDATOR_WORK (only `_validation` under it is mounted at /jobs).
Without it the tests are skipped, and a skip is not a pass. Promotion of the validated revision is checked too.

T-F13-03 also needs a second worker started with --slow on the folder named by SBE_REAL_VALIDATOR_SLOW_WORK. Opted in
without it, the test fails. validator/tests/sandbox.py starts both workers with the compose flags. The network, init and
process-level proofs of T-F13-01, T-F7-04 and T-F13-03 are in validator/tests/test_sandbox_real.py (they need Docker).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.integrations.source_hosts import SourceHostConfig
from app.services.local_promotion import LocalPromoter, ensure_fixture_repo
from app.services.validation import ValidationService
from tests.validation_support import MemoryStore, make_source, note, request_for

WORK = os.environ.get("SBE_REAL_VALIDATOR_WORK")
pytestmark = pytest.mark.skipif(not WORK, reason="no real validator worker (SBE_REAL_VALIDATOR_WORK)")


def test_real_validator_passes_the_benign_fixture_and_one_commit_follows(tmp_path: Path) -> None:
    source = make_source(tmp_path)
    request = request_for(source, note())
    store = MemoryStore()
    outcome = ValidationService(Path(WORK or ""), store, max_attempts=3, wait_seconds=600).validate(request)

    assert (outcome.status, outcome.stage, outcome.mode) == ("passed", "checks", "real"), outcome.errors()
    repo = ensure_fixture_repo(source, tmp_path / "promotion.git", "main")
    tool = LocalPromoter(SourceHostConfig("github", "example/infra", str(repo)), store)
    result = tool.promote(request.request_id, request.patch, "main", request.base_sha, outcome)
    assert result.reused is False


def test_real_validator_refuses_the_known_bad_fixture(tmp_path: Path) -> None:
    request = request_for(make_source(tmp_path, "bad-subnet"), note())
    outcome = ValidationService(Path(WORK or ""), MemoryStore(), max_attempts=3, wait_seconds=600).validate(request)

    assert (outcome.status, outcome.stage) == ("failed", "checks"), outcome.errors()
    assert {"terraform-fmt", "terraform-validate"} <= {f.rule_id for f in outcome.feedback.findings}


@pytest.mark.parametrize("step", ["tflint", "validate", "init"])
def test_T_F13_03_real_runaway_step_is_unavailable_and_never_a_pass(step: str, tmp_path: Path) -> None:
    """A real process overruns CHECK_TIMEOUT in the real worker. The request is neither passed nor blamed on the user.

    The comment in request.tf selects the step that the --slow worker delays past its limit, on the candidate side only.
    """
    slow = os.environ.get("SBE_REAL_VALIDATOR_SLOW_WORK")
    assert slow, "start the second worker: validator/tests/sandbox.py worker NAME WORK_DIR --slow"
    request = request_for(make_source(tmp_path), note(f"runaway-{step}"))
    outcome = ValidationService(Path(slow), MemoryStore(), max_attempts=3, wait_seconds=400).validate(request)

    assert (outcome.status, outcome.next_state, outcome.mode) == ("unavailable", None, "real"), outcome.errors()
    assert {f.rule_id for f in outcome.feedback.findings} == {"validator-unavailable"}
