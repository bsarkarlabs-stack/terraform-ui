"""Stage F local request branch and base verification (phase 02f, F.3 and F.11).

T-F3-01 to T-F3-03 and T-F11-01 to T-F11-05.

Domain parts are tested against app/domain/branch_naming.py. The commit itself, the local bare repository, the base
re-apply and the GitHubPusher are not built yet, so those parts are pending.
"""

from __future__ import annotations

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

REQUEST_CODE = "req-0a1b2c3d"
BASE_RECORDED = "1111111111111111111111111111111111111111"
BASE_MOVED = "2222222222222222222222222222222222222222"
COMMIT_EXISTING = "0123456789abcdef0123456789abcdef01234567"
DIFF = "diff --git a/stacks/uat/network/main.tf b/stacks/uat/network/main.tf\n+ cidr_block = \"10.0.2.0/24\"\n"
OTHER_DIFF = DIFF.replace("10.0.2.0/24", "10.0.3.0/24")

pending_F3 = pytest.mark.xfail(strict=True, reason="F.3 not implemented")
pending_F11 = pytest.mark.xfail(strict=True, reason="F.11 not implemented")


@pending_F3
def test_T_F3_01_commit_lands_only_on_req_branch() -> None:
    """Expected: LocalBareRepoPusher commits to req/<code> in the local bare repository and to no other ref."""
    raise NotImplementedError("LocalBareRepoPusher and the local bare repository (F3-1, F3-2) are not built yet")


@pending_F3
def test_T_F3_02_main_is_untouched_by_the_commit() -> None:
    """Expected: the tip of main in the local bare repository is the same before and after a commit."""
    raise NotImplementedError("LocalBareRepoPusher (F3-2) is not built yet")


def test_T_F3_03_branch_name_guard_refuses_anything_but_a_request_code() -> None:
    assert request_branch_name(REQUEST_CODE) == "req/req-0a1b2c3d"
    for bad in ("main", "req-0A1B2C3D", "req-0a1b2c3", "req-0a1b2c3d/../main", "refs/heads/main", ""):
        with pytest.raises(BranchNamingError) as refused:
            request_branch_name(bad)
        assert refused.value.reason == REASON_INVALID_CODE


@pending_F11
def test_T_F11_01_base_moved_without_overlap_reapplies_patch_and_makes_new_commit() -> None:
    """Expected: the patch is re-applied on the new base in the workspace and a new commit is created."""
    raise NotImplementedError("re-apply on a moved base in the workspace (F11-1) is not built yet")


def test_T_F11_01_base_moved_is_detected_and_equal_base_passes() -> None:
    verify_base(BASE_RECORDED, BASE_RECORDED)
    with pytest.raises(BranchNamingError) as moved:
        verify_base(BASE_RECORDED, BASE_MOVED)

    assert moved.value.reason == REASON_BASE_MOVED


@pending_F11
def test_T_F11_02_base_moved_with_overlap_needs_correction_and_branch_untouched() -> None:
    """Expected: overlap with changed files moves the request to NeedsCorrection (base_moved).

    The branch is untouched.
    """
    raise NotImplementedError("overlap check and NeedsCorrection transition (F11-1) are not built yet")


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


@pending_F11
def test_T_F11_05_github_pusher_returns_not_configured_without_network() -> None:
    """Expected: GitHubPusher returns NotConfigured and makes no network call until owner approval exists."""
    raise NotImplementedError("GitHubPusher (F11-4) is not built yet")
