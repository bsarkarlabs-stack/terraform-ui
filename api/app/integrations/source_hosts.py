"""GitHub and Bitbucket source adapters behind one interface (N04, D-014).

This stage has local Git only. The remote is a local bare repository; URLs and SSH addresses are refused and git is
limited to the file protocol, so nothing here can reach a network. No credential is read.

The only ref ever written is `req/<request_code>`, with a plain (non-forced) push. The base branch is never written.
`change_request_url` builds the provider's web address as text. Nothing opens it, and it is not verified against a
real host.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import ClassVar, Protocol
from urllib.parse import quote, urlencode

from app.discovery.config import ConnectionDetailError, local_source_path
from app.domain.branch_naming import (
    BranchAction,
    BranchNamingError,
    ExistingBranch,
    content_fingerprint,
    decide_branch,
    resolve_request_branch,
    verify_base,
)
from app.domain.secret_check import secret_rules_in
from app.integrations.git_trust import current_config

_GIT_TIMEOUT_SECONDS = 120
_BASE_BRANCH_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,100}")
# Workflow definitions never travel in an ordinary request patch (master section 7.2).
_PIPELINE_PREFIXES = (".github/", ".bitbucket/")
_PIPELINE_FILES = ("bitbucket-pipelines.yml",)
# The only platform variables git receives: no database URL, token or credential reaches git or a program it starts.
_PASSED_ENV = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
# Nothing configured in, or committed to, a repository may make git run a program.
NO_EXEC_OPTIONS = (
    "-c",
    f"core.hooksPath={os.devnull}",
    "-c",
    "core.fsmonitor=false",
    "-c",
    f"core.attributesFile={os.devnull}",
    "-c",
    "core.autocrlf=false",
)


class SourceProvider(StrEnum):
    GITHUB = "github"
    BITBUCKET = "bitbucket"


class SourceHostError(RuntimeError):
    """A refusal. `reason` is a short code; it never contains a path, the patch or git output."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SourceHostConfig:
    provider: str
    repository: str  # GitHub "owner/name", Bitbucket "workspace/repo_slug"
    remote_path: str  # absolute path of a local bare repository


@dataclass(frozen=True)
class PublishResult:
    provider: SourceProvider
    branch: str
    commit_sha: str
    base_sha: str
    content_fingerprint: str
    reused: bool
    change_request_url: str


class SourceAdapter(Protocol):
    provider: ClassVar[SourceProvider]

    def publish_request_branch(
        self, request_code: str, patch: str, base_branch: str, base_sha: str, branch: str | None = None
    ) -> PublishResult: ...

    def change_request_url(self, base_branch: str, branch: str) -> str: ...


class _LocalGitAdapter:
    provider: ClassVar[SourceProvider]
    _repository_pattern: ClassVar[re.Pattern[str]]

    def __init__(self, repository: str, remote_path: str) -> None:
        if self._repository_pattern.fullmatch(repository) is None or ".." in repository:
            raise SourceHostError("invalid_repository")
        try:
            remote = local_source_path(remote_path)
        except ConnectionDetailError as exc:
            raise SourceHostError("remote_not_local") from exc
        if remote is None or not (remote / "HEAD").is_file():
            raise SourceHostError("remote_not_bare_repository")
        self.repository = repository
        self._remote = remote

    def change_request_url(self, base_branch: str, branch: str) -> str:
        raise NotImplementedError

    def publish_request_branch(
        self, request_code: str, patch: str, base_branch: str, base_sha: str, branch: str | None = None
    ) -> PublishResult:
        """Commit `patch` on `base_sha` as the request branch (`branch`, else the legacy `req/<code>`).
        A rerun with the same content returns the same commit.

        Raises SourceHostError or BranchNamingError (base_moved, empty_diff, invalid codes).
        """
        branch = resolve_request_branch(request_code, branch)
        if _BASE_BRANCH_PATTERN.fullmatch(base_branch) is None or ".." in base_branch:
            raise SourceHostError("invalid_base_branch")
        if secret_rules_in(patch):
            raise SourceHostError("secret_in_patch")
        if not patch.strip():
            raise BranchNamingError("empty_diff")

        with tempfile.TemporaryDirectory(prefix="sbe-publish-") as folder:
            clone = Path(folder) / "clone"
            _git(["clone", "--quiet", "--no-local", "--", str(self._remote), str(clone)])
            current = _git(["rev-parse", "--verify", f"refs/remotes/origin/{base_branch}^{{commit}}"], clone).strip()
            verify_base(base_sha, current)
            _git(["checkout", "--quiet", "--detach", base_sha], clone)
            patch_file = Path(folder) / "request.patch"
            patch_file.write_bytes(patch.encode("utf-8"))
            _git(["apply", "--index", "--binary", str(patch_file)], clone, reason="patch_does_not_apply")
            _refuse_pipeline_changes(clone)
            fingerprint = content_fingerprint(
                _git(["diff", "--cached", "--no-ext-diff", "--no-textconv", "--no-color", "--binary", base_sha], clone)
            )

            existing = _existing_branch(clone, branch, base_sha)
            if existing is None:
                _git(["commit", "--quiet", "--no-verify", "-m", f"{request_code}: requested change"], clone)
                commit = _git(["rev-parse", "HEAD"], clone).strip()
                try:
                    _git(["push", "--quiet", "origin", f"{commit}:refs/heads/{branch}"], clone, reason="push_refused")
                    return self._result(branch, commit, base_branch, base_sha, fingerprint, reused=False)
                except SourceHostError:
                    # Another run may have created the branch first. Read it and decide again; never force.
                    _git(["fetch", "--quiet", "origin"], clone)
                    existing = _existing_branch(clone, branch, base_sha)
                    if existing is None:
                        raise

            decision = decide_branch(request_code, fingerprint, existing, branch=branch)
            if decision.action is not BranchAction.REUSE:
                raise SourceHostError(decision.reason or "content_differs")
            return self._result(branch, existing.commit_sha, base_branch, base_sha, fingerprint, reused=True)

    def _result(
        self, branch: str, commit: str, base_branch: str, base_sha: str, fingerprint: str, *, reused: bool
    ) -> PublishResult:
        url = self.change_request_url(base_branch, branch)
        return PublishResult(self.provider, branch, commit, base_sha, fingerprint, reused, url)


class GitHubAdapter(_LocalGitAdapter):
    provider = SourceProvider.GITHUB
    _repository_pattern = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")

    def change_request_url(self, base_branch: str, branch: str) -> str:
        return f"https://github.com/{self.repository}/compare/{quote(base_branch)}...{quote(branch)}?expand=1"


class BitbucketAdapter(_LocalGitAdapter):
    provider = SourceProvider.BITBUCKET
    _repository_pattern = re.compile(r"[a-z0-9][a-z0-9_-]{0,61}/[a-z0-9][a-z0-9._-]{0,61}")

    def change_request_url(self, base_branch: str, branch: str) -> str:
        query = urlencode({"source": branch, "dest": base_branch})
        return f"https://bitbucket.org/{self.repository}/pull-requests/new?{query}"


_ADAPTERS: dict[SourceProvider, type[_LocalGitAdapter]] = {
    SourceProvider.GITHUB: GitHubAdapter,
    SourceProvider.BITBUCKET: BitbucketAdapter,
}


def build_source_adapter(config: SourceHostConfig) -> SourceAdapter:
    try:
        provider = SourceProvider(config.provider)
    except ValueError as exc:
        raise SourceHostError("unknown_provider") from exc
    return _ADAPTERS[provider](config.repository, config.remote_path)


def _existing_branch(clone: Path, branch: str, base_sha: str) -> ExistingBranch | None:
    listed = _git(["for-each-ref", "--format=%(objectname)", f"refs/remotes/origin/{branch}"], clone).strip()
    if not listed:
        return None
    diff = _git(["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--binary", base_sha, listed], clone)
    if not diff.strip():
        raise SourceHostError("content_differs")
    return ExistingBranch(commit_sha=listed, content_fingerprint=content_fingerprint(diff))


def _refuse_pipeline_changes(clone: Path) -> None:
    names = _git(["diff", "--cached", "--no-renames", "--name-only", "-z"], clone).split("\0")
    for name in (item.lower() for item in names if item):
        if name.startswith(_PIPELINE_PREFIXES) or name in _PIPELINE_FILES:
            raise SourceHostError("pipeline_file_in_patch")


def git_env() -> dict[str, str]:
    """A secret-free environment: the file protocol only, no prompt and no user configuration."""
    return {
        **{name: os.environ[name] for name in _PASSED_ENV if name in os.environ},
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        # The temporary trust file of the operation in progress, if any; otherwise no user or system config.
        "GIT_CONFIG_GLOBAL": current_config() or os.devnull,
    }


def _git(args: list[str], cwd: Path | None = None, *, reason: str = "git_failed") -> str:
    env = {
        **git_env(),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "SBE platform",
        "GIT_AUTHOR_EMAIL": "platform@sbe.invalid",
        "GIT_COMMITTER_NAME": "SBE platform",
        "GIT_COMMITTER_EMAIL": "platform@sbe.invalid",
    }
    options = [*NO_EXEC_OPTIONS, "-c", "commit.gpgsign=false"]
    try:
        completed = subprocess.run(  # noqa: S603 - list arguments, no shell
            ["git", *options, *args],  # noqa: S607 - git is found on PATH by design
            cwd=cwd,
            env=env,
            capture_output=True,
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SourceHostError(reason) from exc
    if completed.returncode != 0:
        raise SourceHostError(reason)
    return completed.stdout.decode("utf-8", errors="replace")
