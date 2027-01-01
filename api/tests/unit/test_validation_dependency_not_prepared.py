"""A validator run with a missing required dependency is infrastructure, not a customer error (F04, F02 interface).

Exit code 6 means "a required provider or module is not in the prepared offline set". The judge must return unavailable
with a dependency finding. It must never return failed, because a failed run is charged as a correction attempt.
"""

from __future__ import annotations

from pathlib import Path

from app.services.validation import DEPENDENCY_NOT_PREPARED_EXIT, FAILED, UNAVAILABLE, _judge


def _result(exit_code: int) -> dict[str, object]:
    return {"job_id": "job-1", "candidate": {"exit": exit_code}}


def test_dependency_not_prepared_exit_is_unavailable_not_failed(tmp_path: Path) -> None:
    status, findings = _judge("envs/dev", tmp_path, "job-1", _result(DEPENDENCY_NOT_PREPARED_EXIT), {})
    assert status == UNAVAILABLE
    assert status != FAILED
    assert [f["finding_code"] for f in findings] == ["provider_not_prepared"]


def test_the_exit_code_is_six_and_not_a_code_already_in_use() -> None:
    # 1 = findings, 3 and 4 = tool or source problems, 5 = source rejected, 124 and above = killed steps.
    assert DEPENDENCY_NOT_PREPARED_EXIT == 6
