"""T-F03 with the REAL offline validator: terraform, tflint and trivy in validator/worker.sh.

Needs a worker running on the folder named by SBE_REAL_VALIDATOR_WORK (only `_validation` under it is mounted at /jobs).
Without it the tests are skipped, and a skip is not a pass. Promotion of the validated revision is checked too.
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
