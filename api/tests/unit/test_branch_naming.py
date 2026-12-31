import hashlib

import pytest

from app.domain import branch_naming
from app.domain.branch_naming import (
    BranchAction,
    BranchNamingError,
    ExistingBranch,
    content_fingerprint,
    decide_branch,
    normalize_diff,
    request_branch_name,
    verify_base,
)

# Placeholder 40-hex commit ids and 64-hex fingerprints. Test data only.
BASE_OLD = "1111111111111111111111111111111111111111"
BASE_NEW = "2222222222222222222222222222222222222222"
COMMIT_A = "3333333333333333333333333333333333333333"
DIFF_ONE = 'diff --git a/main.tf b/main.tf\n+resource "x" "y" {}\n'
DIFF_TWO = 'diff --git a/main.tf b/main.tf\n+resource "x" "z" {}\n'
CODE = "req-0a1b2c3d"


def test_branch_is_req_slash_code() -> None:
    assert request_branch_name(CODE) == "req/req-0a1b2c3d"


@pytest.mark.parametrize(
    "code",
    [
        "",
        "main",
        "req-0A1B2C3D",
        "req-0a1b2c3",
        "req-0a1b2c3d4",
        "req-0a1b2c3d\n",
        " req-0a1b2c3d",
        "req/req-0a1b2c3d",
        "req-../../etc",
        "refs/heads/main",
        "req-0a1b2c3d.lock",
        "req-0a1b2c3g",
        "..",
    ],
)
def test_invalid_request_codes_are_refused(code: str) -> None:
    with pytest.raises(BranchNamingError) as exc:
        request_branch_name(code)
    assert exc.value.reason == "invalid_request_code"


def test_refusal_never_echoes_the_rejected_input() -> None:
    with pytest.raises(BranchNamingError) as exc:
        request_branch_name("main")
    assert "main" not in str(exc.value)


def test_fingerprint_is_sha256_over_normalized_text() -> None:
    expected = hashlib.sha256(DIFF_ONE.encode("utf-8")).hexdigest()
    assert content_fingerprint(DIFF_ONE) == expected
    assert len(expected) == 64


def test_fingerprint_is_deterministic() -> None:
    assert content_fingerprint(DIFF_ONE) == content_fingerprint(DIFF_ONE)


def test_crlf_and_trailing_blank_lines_do_not_change_fingerprint() -> None:
    lf = content_fingerprint(DIFF_ONE)
    assert content_fingerprint(DIFF_ONE.replace("\n", "\r\n")) == lf
    assert content_fingerprint(DIFF_ONE.rstrip("\n") + "\n\n\n") == lf
    assert content_fingerprint(DIFF_ONE.rstrip("\n")) == lf


def test_different_content_gives_different_fingerprint() -> None:
    assert content_fingerprint(DIFF_ONE) != content_fingerprint(DIFF_TWO)


def test_normalize_keeps_one_final_newline() -> None:
    assert normalize_diff("a\r\nb\r\n\r\n") == "a\nb\n"


@pytest.mark.parametrize("text", ["", "\n", "   \r\n\t\n"])
def test_empty_diff_has_no_fingerprint(text: str) -> None:
    with pytest.raises(BranchNamingError) as exc:
        content_fingerprint(text)
    assert exc.value.reason == "empty_diff"


def test_missing_branch_means_create() -> None:
    decision = decide_branch(CODE, content_fingerprint(DIFF_ONE), None)
    assert decision.action is BranchAction.CREATE
    assert decision.branch_name == "req/req-0a1b2c3d"
    assert decision.commit_sha is None
    assert decision.reason is None


def test_same_branch_same_fingerprint_reuses_existing_commit() -> None:
    existing = ExistingBranch(commit_sha=COMMIT_A, content_fingerprint=content_fingerprint(DIFF_ONE))
    decision = decide_branch(CODE, content_fingerprint(DIFF_ONE), existing)
    assert decision.action is BranchAction.REUSE
    assert decision.commit_sha == COMMIT_A
    assert decision.branch_name == "req/req-0a1b2c3d"


def test_rerun_with_same_tree_produces_no_new_commit_decision() -> None:
    # T-F11-03: the rerun reuses the commit; the decision carries no new commit to create.
    fp = content_fingerprint(DIFF_ONE)
    first = decide_branch(CODE, fp, None)
    assert first.action is BranchAction.CREATE
    second = decide_branch(CODE, fp, ExistingBranch(commit_sha=COMMIT_A, content_fingerprint=fp))
    assert second.action is BranchAction.REUSE
    assert second.commit_sha == COMMIT_A


def test_same_branch_different_content_is_conflict_and_never_overwrites() -> None:
    # T-F11-04: different content on the existing branch is reported, not written.
    existing = ExistingBranch(commit_sha=COMMIT_A, content_fingerprint=content_fingerprint(DIFF_ONE))
    decision = decide_branch(CODE, content_fingerprint(DIFF_TWO), existing)
    assert decision.action is BranchAction.CONFLICT
    assert decision.reason == "content_differs"
    assert decision.commit_sha is None
    assert decision.branch_name == "req/req-0a1b2c3d"


def test_action_set_has_no_overwrite_or_force_outcome() -> None:
    assert {action.value for action in BranchAction} == {"create", "reuse", "conflict"}


def test_decide_refuses_invalid_code_before_any_decision() -> None:
    with pytest.raises(BranchNamingError) as exc:
        decide_branch("main", content_fingerprint(DIFF_ONE), None)
    assert exc.value.reason == "invalid_request_code"


@pytest.mark.parametrize("fingerprint", ["", "ABC", "g" * 64, "a" * 63])
def test_malformed_fingerprint_is_refused(fingerprint: str) -> None:
    with pytest.raises(BranchNamingError) as exc:
        decide_branch(CODE, fingerprint, None)
    assert exc.value.reason == "invalid_fingerprint"


def test_malformed_existing_record_is_refused() -> None:
    bad_sha = ExistingBranch(commit_sha="not-a-sha", content_fingerprint=content_fingerprint(DIFF_ONE))
    with pytest.raises(BranchNamingError) as exc:
        decide_branch(CODE, content_fingerprint(DIFF_ONE), bad_sha)
    assert exc.value.reason == "invalid_commit_sha"


def test_base_unchanged_is_accepted() -> None:
    # T-F11-01 (base check part): the base recorded at claim equals the current base.
    verify_base(BASE_OLD, BASE_OLD)


def test_base_moved_is_refused() -> None:
    # T-F11-02 (refusal part): the caller maps this to NeedsCorrection with reason base_moved.
    with pytest.raises(BranchNamingError) as exc:
        verify_base(BASE_OLD, BASE_NEW)
    assert exc.value.reason == "base_moved"


@pytest.mark.parametrize("value", ["", "short", "A" * 40, "a" * 39 + "A", BASE_OLD + "0", "g" * 40])
def test_base_values_must_be_full_lowercase_hex(value: str) -> None:
    with pytest.raises(BranchNamingError) as exc:
        verify_base(value, BASE_OLD)
    assert exc.value.reason == "invalid_commit_sha"
    with pytest.raises(BranchNamingError):
        verify_base(BASE_OLD, value)


def test_module_has_no_process_or_repository_access() -> None:
    # The module is pure: no subprocess, no os, no git import.
    names = set(vars(branch_naming))
    assert "subprocess" not in names
    assert "os" not in names
    assert "git" not in names


def test_feature_branch_name_has_date_request_and_task_slug() -> None:
    from datetime import date

    from app.domain.branch_naming import BRANCH_PATTERN, feature_branch_name, task_slug

    name = feature_branch_name(CODE, date(2027, 1, 1), "Add subnet (dev)!")
    assert name == f"feature/2027-01-01-{CODE}-add-subnet-dev"
    assert BRANCH_PATTERN.fullmatch(name) is not None
    assert task_slug("   ") == "change"
    assert len(task_slug("x" * 200)) <= 40
    assert task_slug("Add req-foo subnet") == "add-req-foo-subnet"


def test_feature_branch_must_belong_to_the_request() -> None:
    from datetime import date

    from app.domain.branch_naming import feature_branch_name, resolve_request_branch

    name = feature_branch_name(CODE, date(2027, 1, 1), "Add subnet")
    assert resolve_request_branch(CODE, name) == name
    assert resolve_request_branch(CODE, None) == f"req/{CODE}"
    with pytest.raises(BranchNamingError):
        resolve_request_branch("req-ffffffff", name)
    with pytest.raises(BranchNamingError):
        resolve_request_branch(CODE, "main")


def test_decide_branch_reuses_the_stored_feature_branch() -> None:
    from datetime import date

    from app.domain.branch_naming import feature_branch_name

    name = feature_branch_name(CODE, date(2027, 1, 1), "Add subnet")
    fp = content_fingerprint(DIFF_ONE)
    decision = decide_branch(CODE, fp, None, branch=name)
    assert decision.action is BranchAction.CREATE and decision.branch_name == name
