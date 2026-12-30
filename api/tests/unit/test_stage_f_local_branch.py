"""Stage F local request branch and base verification (phase 02f, F.3 and F.11).

T-F3-01 to T-F3-03 and T-F11-01 to T-F11-05.

Domain parts are tested against app/domain/branch_naming.py; the commit, the base check, re-apply on a moved base
and the remote guard against disposable local repositories.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.domain.branch_naming import (
    REASON_BASE_MOVED,
    REASON_CONTENT_DIFFERS,
    REASON_INVALID_CODE,
    BranchAction,
    BranchNamingError,
    ExistingBranch,
    content_fingerprint,
    decide_branch,
    request_branch_name,
    verify_base,
)
from app.domain.validation_feedback import ValidationFeedback
from app.integrations.source_hosts import SourceHostConfig, SourceHostError, build_source_adapter
from app.services.local_promotion import LocalPromoter, PromotionError, ensure_fixture_repo
from app.services.validation import ValidationInput, ValidationOutcome, ValidationService, git
from tests.validation_support import STACK, MemoryStore, commit, head, make_source, note, request_for, write

REQUEST_CODE = "req-0a1b2c3d"
BASE_RECORDED = "1111111111111111111111111111111111111111"
BASE_MOVED = "2222222222222222222222222222222222222222"
COMMIT_EXISTING = "0123456789abcdef0123456789abcdef01234567"
DIFF = 'diff --git a/stacks/uat/network/main.tf b/stacks/uat/network/main.tf\n+ cidr_block = "10.0.2.0/24"\n'
OTHER_DIFF = DIFF.replace("10.0.2.0/24", "10.0.3.0/24")

def _passed(request: ValidationInput) -> ValidationOutcome:
    empty = ValidationFeedback(findings=[], dropped_count=0)
    return ValidationOutcome("passed", "checks", empty, 1, False, request.base_sha, request.diff_sha256)


def _promote(repo: Path, store: MemoryStore, request: ValidationInput, outcome: ValidationOutcome | None = None):
    tool = LocalPromoter(SourceHostConfig("github", "local/fixture", str(repo)), store)
    return tool.promote(request.request_id, request.patch, "main", request.base_sha, outcome or _passed(request))


def _publish(tmp_path: Path) -> tuple[ValidationInput, Path, str, str]:
    """(request, fixture repository, main before, commit) after one publish to the local bare repository."""
    source = make_source(tmp_path)
    request = request_for(source, note(), REQUEST_CODE)
    repo = ensure_fixture_repo(source, tmp_path / "fixture.git", "main")
    before = _refs(repo)["refs/heads/main"]
    adapter = build_source_adapter(SourceHostConfig("github", "local/fixture", str(repo)))
    result = adapter.publish_request_branch(REQUEST_CODE, request.patch, "main", request.base_sha)
    return request, repo, before, result.commit_sha


def _refs(repo: Path) -> dict[str, str]:
    lines = git(["for-each-ref", "--format=%(refname) %(objectname)"], cwd=repo).decode().splitlines()
    return dict(line.split(" ", 1) for line in lines)


def test_T_F3_01_commit_lands_only_on_req_branch(tmp_path: Path) -> None:
    _, repo, before, commit_sha = _publish(tmp_path)

    assert _refs(repo) == {"refs/heads/main": before, f"refs/heads/req/{REQUEST_CODE}": commit_sha}


def test_T_F3_02_main_is_untouched_by_the_commit(tmp_path: Path) -> None:
    request, repo, before, commit_sha = _publish(tmp_path)

    assert _refs(repo)["refs/heads/main"] == before == request.base_sha
    assert commit_sha != before


def test_T_F3_03_branch_name_guard_refuses_anything_but_a_request_code() -> None:
    assert request_branch_name(REQUEST_CODE) == "req/req-0a1b2c3d"
    for bad in ("main", "req-0A1B2C3D", "req-0a1b2c3", "req-0a1b2c3d/../main", "refs/heads/main", ""):
        with pytest.raises(BranchNamingError) as refused:
            request_branch_name(bad)
        assert refused.value.reason == REASON_INVALID_CODE


def test_T_F11_01_base_moved_without_overlap_reapplies_patch_and_makes_new_commit(tmp_path: Path) -> None:
    """The patch is re-applied on the new base and a new commit is created on the request branch only."""
    source = make_source(tmp_path)
    request = request_for(source, note(), REQUEST_CODE)
    repo = ensure_fixture_repo(source, tmp_path / "fixture.git", "main")
    moved = commit(source, "unrelated later change")
    ensure_fixture_repo(source, repo, "main")
    store = MemoryStore()

    result = _promote(repo, store, request)

    parent = git(["rev-parse", f"{result.commit_sha}^"], cwd=repo).decode().strip()
    names = git(["ls-tree", "-r", "--name-only", result.commit_sha], cwd=repo).decode()
    assert result.reused is False
    assert parent == moved == head(source)
    assert f"{STACK}/request.tf" in names.splitlines()
    assert _refs(repo) == {"refs/heads/main": moved, f"refs/heads/req/{REQUEST_CODE}": result.commit_sha}
    assert git(["remote"], cwd=repo) == b""
    assert store.commits == {(REQUEST_CODE, request.diff_sha256): result.commit_sha}


def test_T_F11_01_overlap_on_moved_base_is_refused_and_makes_no_branch(tmp_path: Path) -> None:
    source = make_source(tmp_path)
    request = request_for(source, note(), REQUEST_CODE)
    repo = ensure_fixture_repo(source, tmp_path / "fixture.git", "main")
    write(f"{STACK}/request.tf", b"# someone else\n")(source)
    moved = commit(source, "overlapping change")
    ensure_fixture_repo(source, repo, "main")

    with pytest.raises(PromotionError) as refused:
        _promote(repo, MemoryStore(), request)

    assert refused.value.reason == "patch_does_not_apply"
    assert _refs(repo) == {"refs/heads/main": moved}


def test_T_F11_01_stale_result_is_refused_even_when_base_moved_without_overlap(tmp_path: Path) -> None:
    source = make_source(tmp_path)
    request = request_for(source, note(), REQUEST_CODE)
    repo = ensure_fixture_repo(source, tmp_path / "fixture.git", "main")
    moved = commit(source, "unrelated later change")
    ensure_fixture_repo(source, repo, "main")

    class Stale(MemoryStore):
        def may_commit(self, *args: str) -> bool:
            return False

    with pytest.raises(PromotionError, match="not_validated"):
        _promote(repo, Stale(), request)
    assert _refs(repo) == {"refs/heads/main": moved}


def test_T_F11_01_base_moved_is_detected_and_equal_base_passes() -> None:
    verify_base(BASE_RECORDED, BASE_RECORDED)
    with pytest.raises(BranchNamingError) as moved:
        verify_base(BASE_RECORDED, BASE_MOVED)

    assert moved.value.reason == REASON_BASE_MOVED


def test_T_F11_02_moved_base_needs_correction_and_makes_no_branch(tmp_path: Path) -> None:
    source = make_source(tmp_path)
    request = request_for(source, note(), REQUEST_CODE)
    moved = commit(source, "another change")
    service = ValidationService(tmp_path / "work", MemoryStore(), max_attempts=3, wait_seconds=1)

    outcome = service.validate(request)

    assert outcome.next_state is not None and outcome.next_state.value == "NeedsCorrection"
    assert [item.rule_id for item in outcome.feedback.findings] == ["base-moved"]
    assert _refs(source) == {"refs/heads/main": moved}


def test_T_F11_02_refusal_reason_is_base_moved_for_the_caller() -> None:
    with pytest.raises(BranchNamingError) as moved:
        verify_base(BASE_RECORDED, BASE_MOVED)

    assert moved.value.reason == "base_moved"


def test_T_F11_03_rerun_with_same_tree_reuses_existing_commit() -> None:
    fingerprint = content_fingerprint(DIFF)
    existing = ExistingBranch(commit_sha=COMMIT_EXISTING, content_fingerprint=fingerprint)

    decision = decide_branch(REQUEST_CODE, content_fingerprint(DIFF + "\n\n"), existing)

    assert decision.action is BranchAction.REUSE
    assert decision.commit_sha == COMMIT_EXISTING
    assert decision.branch_name == "req/req-0a1b2c3d"


def test_T_F11_04_different_content_on_existing_branch_is_a_conflict() -> None:
    existing = ExistingBranch(commit_sha=COMMIT_EXISTING, content_fingerprint=content_fingerprint(DIFF))

    decision = decide_branch(REQUEST_CODE, content_fingerprint(OTHER_DIFF), existing)

    assert decision.action is BranchAction.CONFLICT
    assert decision.reason == REASON_CONTENT_DIFFERS
    assert decision.commit_sha is None


@pytest.mark.parametrize("remote", ["https://github.com/example/infra.git", "git@github.com:example/infra.git"])
def test_T_F11_05_a_network_remote_is_refused_before_any_git_call(remote: str) -> None:
    """There is no GitHub push in this stage: the adapter accepts a local bare repository only."""
    with pytest.raises(SourceHostError) as refused:
        build_source_adapter(SourceHostConfig("github", "example/infra", remote))

    assert refused.value.reason == "remote_not_local"
