"""T-N04: both source adapters against disposable local bare repositories. No real remote and no network.

Content comes from the existing benign fixture tests/fixtures/stage_e/subnet-create. Nothing here writes HCL.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.domain.branch_naming import BranchNamingError
from app.integrations import source_hosts
from app.integrations.source_hosts import SourceHostConfig, SourceHostError, build_source_adapter

FIXTURE = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "stage_e" / "subnet-create"
CODE = "req-0123abcd"
BRANCH = f"req/{CODE}"
REPOSITORIES = {"github": "Example-Org/infra", "bitbucket": "example-workspace/infra"}
URLS = {
    "github": f"https://github.com/Example-Org/infra/compare/main...{BRANCH}?expand=1",
    "bitbucket": "https://bitbucket.org/example-workspace/infra/pull-requests/new?source=req%2Freq-0123abcd&dest=main",
}


def git(cwd: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@sbe.invalid", "-c", "core.autocrlf=false"]
    done = subprocess.run(["git", *identity, *args], cwd=cwd, capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8")


class Repos:
    def __init__(self, root: Path) -> None:
        self.bare = root / "remote.git"
        self.work = root / "work"
        git(root, "init", "--quiet", "--bare", "--initial-branch=main", str(self.bare))
        git(root, "clone", "--quiet", str(self.bare), str(self.work))
        git(self.work, "checkout", "--quiet", "-B", "main")
        (self.work / "main.tf").write_bytes((FIXTURE / "before" / "main.tf").read_bytes())
        git(self.work, "add", "-A")
        git(self.work, "commit", "--quiet", "-m", "base")
        git(self.work, "push", "--quiet", "origin", "main")
        self.base = git(self.work, "rev-parse", "HEAD").strip()

    def patch(self, name: str, content: bytes) -> str:
        target = self.work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        git(self.work, "add", "-A")
        patch = git(self.work, "diff", "--cached", "--no-color", "--binary")
        git(self.work, "reset", "--quiet", "--hard", self.base)
        return patch

    def fixture_patch(self) -> str:
        return self.patch("main.tf", (FIXTURE / "after" / "main.tf").read_bytes())

    def refs(self) -> dict[str, str]:
        lines = git(self.bare, "for-each-ref", "--format=%(refname) %(objectname)").splitlines()
        return dict(line.split(" ", 1) for line in lines)


@pytest.fixture
def repos(tmp_path: Path) -> Repos:
    return Repos(tmp_path)


def adapter(provider: str, repos: Repos) -> source_hosts.SourceAdapter:
    return build_source_adapter(SourceHostConfig(provider, REPOSITORIES[provider], str(repos.bare)))


@pytest.mark.parametrize("provider", sorted(REPOSITORIES))
def test_publish_is_idempotent_and_never_writes_the_base_branch(provider: str, repos: Repos) -> None:
    patch = repos.fixture_patch()
    first = adapter(provider, repos).publish_request_branch(CODE, patch, "main", repos.base)
    again = adapter(provider, repos).publish_request_branch(CODE, patch, "main", repos.base)

    assert (first.reused, again.reused) == (False, True)
    assert again.commit_sha == first.commit_sha
    assert again.content_fingerprint == first.content_fingerprint
    assert repos.refs() == {"refs/heads/main": repos.base, f"refs/heads/{BRANCH}": first.commit_sha}
    assert git(repos.bare, "rev-list", "--count", f"main..{BRANCH}").strip() == "1"
    assert git(repos.bare, "diff", "--name-only", "main", BRANCH).split() == ["main.tf"]
    published = git(repos.bare, "show", f"{BRANCH}:main.tf")
    assert published.encode("utf-8") == (FIXTURE / "after" / "main.tf").read_bytes()
    assert first.change_request_url == URLS[provider]


@pytest.mark.parametrize("provider", sorted(REPOSITORIES))
def test_different_content_is_a_conflict_and_the_branch_is_kept(provider: str, repos: Repos) -> None:
    subject = adapter(provider, repos)
    first = subject.publish_request_branch(CODE, repos.fixture_patch(), "main", repos.base)
    other = repos.patch("notes.txt", b"other\n")

    with pytest.raises(SourceHostError) as refused:
        subject.publish_request_branch(CODE, other, "main", repos.base)

    assert refused.value.reason == "content_differs"
    assert repos.refs()[f"refs/heads/{BRANCH}"] == first.commit_sha


def test_a_branch_created_during_the_run_is_not_overwritten(repos: Repos, monkeypatch: pytest.MonkeyPatch) -> None:
    subject = adapter("github", repos)
    first = subject.publish_request_branch(CODE, repos.fixture_patch(), "main", repos.base)
    real = source_hosts._existing_branch
    calls: list[str] = []

    def stale_once(clone: Path, branch: str, base_sha: str) -> object:
        calls.append(branch)
        return None if len(calls) == 1 else real(clone, branch, base_sha)

    monkeypatch.setattr(source_hosts, "_existing_branch", stale_once)
    with pytest.raises(SourceHostError) as refused:
        subject.publish_request_branch(CODE, repos.patch("notes.txt", b"other\n"), "main", repos.base)

    assert refused.value.reason == "content_differs"
    assert len(calls) == 2
    assert repos.refs()[f"refs/heads/{BRANCH}"] == first.commit_sha


@pytest.mark.parametrize("provider", sorted(REPOSITORIES))
def test_moved_base_is_refused(provider: str, repos: Repos) -> None:
    patch = repos.fixture_patch()
    (repos.work / "notes.txt").write_bytes(b"later\n")
    git(repos.work, "add", "-A")
    git(repos.work, "commit", "--quiet", "-m", "later")
    git(repos.work, "push", "--quiet", "origin", "main")

    with pytest.raises(BranchNamingError) as refused:
        adapter(provider, repos).publish_request_branch(CODE, patch, "main", repos.base)

    assert refused.value.reason == "base_moved"
    assert list(repos.refs()) == ["refs/heads/main"]


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        (".github/workflows/apply.yml", b"name: x\n", "pipeline_file_in_patch"),
        ("bitbucket-pipelines.yml", b"image: x\n", "pipeline_file_in_patch"),
        ("notes.txt", b"key = AKIA" + b"Q" * 16 + b"\n", "secret_in_patch"),
    ],
)
def test_workflow_and_secret_patches_are_refused(name: str, content: bytes, reason: str, repos: Repos) -> None:
    patch = repos.patch(name, content)

    with pytest.raises(SourceHostError) as refused:
        adapter("github", repos).publish_request_branch(CODE, patch, "main", repos.base)

    assert refused.value.reason == reason
    assert list(repos.refs()) == ["refs/heads/main"]


@pytest.mark.parametrize("provider", sorted(REPOSITORIES))
@pytest.mark.parametrize(
    "remote",
    ["https://github.com/example/infra.git", "git@bitbucket.org:example/infra.git", "ssh://example/infra"],
)
def test_network_remotes_are_refused(provider: str, remote: str) -> None:
    with pytest.raises(SourceHostError) as refused:
        build_source_adapter(SourceHostConfig(provider, REPOSITORIES[provider], remote))

    assert refused.value.reason == "remote_not_local"


def test_bad_configuration_is_refused(repos: Repos) -> None:
    cases = {
        "unknown_provider": SourceHostConfig("gitlab", "a/b", str(repos.bare)),
        "invalid_repository": SourceHostConfig("github", "../escape", str(repos.bare)),
        "remote_not_bare_repository": SourceHostConfig("github", "a/b", str(repos.work)),
    }
    for reason, config in cases.items():
        with pytest.raises(SourceHostError) as refused:
            build_source_adapter(config)
        assert refused.value.reason == reason
