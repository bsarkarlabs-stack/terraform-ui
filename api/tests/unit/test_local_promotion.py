"""T-F05: one req/<code> commit per accepted revision in an isolated bare fixture; race and interruption."""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from app.domain.validation_feedback import ValidationFeedback
from app.integrations.source_hosts import SourceHostConfig, git_env
from app.services.local_promotion import LocalPromoter, PromotionError, ensure_fixture_repo
from app.services.validation import ValidationInput, ValidationOutcome, git
from tests.validation_support import STACK, MemoryStore, commit, head, make_source, note, request_for, write

CODE = "req-0a1b2c3d"


def passed(request: ValidationInput) -> ValidationOutcome:
    empty = ValidationFeedback(findings=[], dropped_count=0)
    return ValidationOutcome("passed", "checks", empty, 1, False, request.base_sha, request.diff_sha256)


def promoter(repo: Path, store: MemoryStore) -> LocalPromoter:
    return LocalPromoter(SourceHostConfig("github", "example/infra", str(repo)), store)


def promote(tool: LocalPromoter, request: ValidationInput, outcome: ValidationOutcome | None = None):
    return tool.promote(request.request_id, request.patch, "main", request.base_sha, outcome or passed(request))


def refs(repo: Path) -> dict[str, str]:
    out = git(["for-each-ref", "--format=%(refname) %(objectname)"], cwd=repo).decode()
    return dict(line.split(" ") for line in out.splitlines())


def commits(repo: Path) -> int:
    return int(git(["rev-list", "--all", "--count"], cwd=repo))


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path, ValidationInput]:
    source = make_source(tmp_path)
    repo = ensure_fixture_repo(source, tmp_path / "promotion.git", "main")
    return source, repo, request_for(source, note())


def test_race_makes_exactly_one_commit_and_no_remote(setup: tuple[Path, Path, ValidationInput]) -> None:
    source, repo, request = setup
    store = MemoryStore()
    tool = promoter(repo, store)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: promote(tool, request), range(8)))

    assert len({r.commit_sha for r in results}) == 1 and sum(not r.reused for r in results) == 1
    assert refs(repo) == {"refs/heads/main": request.base_sha, f"refs/heads/req/{CODE}": results[0].commit_sha}
    assert commits(repo) == 2
    assert git(["remote"], cwd=repo) == b"" and refs(source) == {"refs/heads/main": request.base_sha}
    assert store.commits == {(CODE, request.diff_sha256): results[0].commit_sha}


def test_interruption_after_commit_is_reconciled_even_when_base_moved(
    setup: tuple[Path, Path, ValidationInput],
) -> None:
    source, repo, request = setup

    class Dies(MemoryStore):
        def record_commit(self, *args: str) -> None:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        promote(promoter(repo, Dies()), request)
    (repo / "refs" / "heads" / "req" / f"{CODE}.lock").write_text("")  # left by a killed writer
    commit(source, "later change")
    ensure_fixture_repo(source, repo, "main")
    store = MemoryStore()
    result = promote(promoter(repo, store), request)

    assert result.reused and list(store.commits.values()) == [result.commit_sha]
    assert commits(repo) == 3  # base, the later source commit, one request commit


def test_non_overlapping_moved_base_reapplies_patch_and_makes_one_commit(
    setup: tuple[Path, Path, ValidationInput],
) -> None:
    source, repo, request = setup
    moved = commit(source, "moved")  # empty commit: the recorded patch still applies
    ensure_fixture_repo(source, repo, "main")
    store = MemoryStore()

    result = promote(promoter(repo, store), request)

    parent = git(["rev-parse", f"{result.commit_sha}^"], cwd=repo).decode().strip()
    names = git(["ls-tree", "-r", "--name-only", result.commit_sha], cwd=repo).decode()
    assert result.reused is False
    assert parent == moved == head(source)
    assert f"{STACK}/request.tf" in names.splitlines()
    assert refs(repo) == {"refs/heads/main": moved, f"refs/heads/req/{CODE}": result.commit_sha}
    assert commits(repo) == 3 and git(["remote"], cwd=repo) == b""
    assert store.commits == {(CODE, request.diff_sha256): result.commit_sha}


def test_overlapping_moved_base_is_refused_and_makes_no_branch(
    setup: tuple[Path, Path, ValidationInput],
) -> None:
    source, repo, request = setup
    write(f"{STACK}/request.tf", b"# someone else\n")(source)
    moved = commit(source, "overlapping")
    ensure_fixture_repo(source, repo, "main")

    with pytest.raises(PromotionError, match="patch_does_not_apply"):
        promote(promoter(repo, MemoryStore()), request)
    assert refs(repo) == {"refs/heads/main": moved}


def test_unvalidated_changed_or_conflicting_revisions_are_refused(
    setup: tuple[Path, Path, ValidationInput],
) -> None:
    source, repo, request = setup
    tool = promoter(repo, MemoryStore())
    other = request_for(source, note("different content"))

    with pytest.raises(PromotionError, match="not_validated"):
        promote(tool, request, replace(passed(request), status="unavailable"))
    with pytest.raises(PromotionError, match="diff_digest_mismatch"):
        promote(tool, other, passed(request))
    first = promote(tool, request)
    with pytest.raises(PromotionError, match="content_differs"):
        promote(tool, other)
    assert refs(repo)[f"refs/heads/req/{CODE}"] == first.commit_sha


def test_platform_and_non_bare_repositories_are_refused(tmp_path: Path) -> None:
    source = make_source(tmp_path, extra={"OWNER_AUTHORITY.md": b"marker\n"})
    bare = ensure_fixture_repo(source, tmp_path / "platform.git", "main")
    request = request_for(source, note())

    with pytest.raises(PromotionError, match="platform_repository"):
        promote(promoter(bare, MemoryStore()), request)
    with pytest.raises(PromotionError, match="not_isolated_repository"):
        promote(promoter(source / ".git", MemoryStore()), request)
    assert list(refs(bare)) == ["refs/heads/main"]


def test_a_store_that_no_longer_allows_the_revision_leaves_no_branch(
    setup: tuple[Path, Path, ValidationInput],
) -> None:
    _, repo, request = setup

    class Stale(MemoryStore):
        def may_commit(self, *args: str) -> bool:
            return False

    with pytest.raises(PromotionError, match="not_validated"):
        promote(promoter(repo, Stale()), request)
    assert list(refs(repo)) == ["refs/heads/main"]


def test_git_runs_no_repository_program_and_sees_no_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "not-for-git")
    source = make_source(tmp_path)
    fired = tmp_path / "fired"
    hook = source / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\ntouch {fired}\n")
    hook.chmod(0o755)
    git(["config", "core.fsmonitor", str(hook)], cwd=source)
    git(["update-ref", "refs/heads/probe", head(source)], cwd=source)
    git(["read-tree", "HEAD"], cwd=source, index=tmp_path / "index")

    assert not fired.exists()
    assert "DATABASE_URL" not in git_env()


def test_git_keeps_system_config_so_safe_directory_still_applies(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}
    real = subprocess.run

    def capture(*args: object, **kwargs: object) -> object:
        env = kwargs.get("env") or {}
        assert isinstance(env, dict)
        seen["nosystem"] = str(env.get("GIT_CONFIG_NOSYSTEM", ""))
        seen["global"] = str(env.get("GIT_CONFIG_GLOBAL", ""))
        return real(*args, **kwargs)

    monkeypatch.setattr("app.services.validation.subprocess.run", capture)
    git(["--version"], cwd=Path("."))

    assert seen["nosystem"] == ""
    assert seen["global"]
