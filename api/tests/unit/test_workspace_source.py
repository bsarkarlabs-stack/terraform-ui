"""The clone source is a local absolute path only (D.1). A URL or SSH address is refused before any git call.

git is stubbed, so these tests never reach a remote. The refusal is checked before the request folder is made.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import workspace
from app.services.workspace import WorkspaceError, Workspaces


@pytest.fixture
def git_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run_git(args: list[str], cwd: Path | None = None) -> str:
        calls.append(args)
        if args[0] == "clone":
            Path(args[-1]).mkdir(parents=True)  # the stubbed clone still leaves its folder behind
        return ""

    monkeypatch.setattr(workspace, "_run_git", fake_run_git)
    return calls


@pytest.mark.parametrize(
    "source",
    [
        "https://github.com/acme/infra.git",
        "git@github.com:acme/infra.git",
        "ssh://git@example.com/acme/infra.git",
        "sbe-terraform-sample",
        "relative/path",
    ],
)
def test_a_url_or_relative_source_is_refused_before_any_git_call(
    tmp_path: Path, git_calls: list[list[str]], source: str
) -> None:
    root = tmp_path / "work"
    with pytest.raises(WorkspaceError, match="local absolute path"):
        Workspaces(root, source).create("req-0001")

    assert git_calls == []
    assert not root.exists()


def test_an_unset_source_is_refused_before_any_git_call(tmp_path: Path, git_calls: list[list[str]]) -> None:
    with pytest.raises(WorkspaceError, match="not configured"):
        Workspaces(tmp_path / "work", None).create("req-0001")

    assert git_calls == []


def test_a_local_absolute_path_is_accepted_and_cloned_from_that_path(
    tmp_path: Path, git_calls: list[list[str]]
) -> None:
    source = tmp_path / "source"
    source.mkdir()

    folder = Workspaces(tmp_path / "work", str(source)).create("req-0001")

    assert folder == "req-0001"
    assert [call[0] for call in git_calls] == ["clone", "rev-parse", "rev-parse"]  # one clone, then its base
    clone = git_calls[0]
    assert clone[-2] == str(source)
    assert not Path(clone[-1]).is_relative_to(tmp_path / "work")  # cloned where the agent cannot write
