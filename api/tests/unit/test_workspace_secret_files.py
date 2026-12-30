"""H4: secret-named files are never staged, and a change to one refuses the submission (names the path only).

Real local git repos with MOCK content. No network, no AWS. The values are placeholders, never secret-shaped.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import app.services.workspace as workspace_module
from app.services.workspace import WorkspaceError, Workspaces

REQUEST_ID = "req-0202"
MOCK_VALUE = "MOCK-PLACEHOLDER-DO-NOT-SHOW"
MOCK_SOURCE = {
    "main.tf": "# MOCK source\nterraform {}\n",
    ".env": f"MOCK_ENV={MOCK_VALUE}\n",
    "terraform.tfstate": f'{{"mock": "{MOCK_VALUE}"}}\n',
    "keys/server.pem": f"{MOCK_VALUE}\n",
}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607 - git from PATH
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def _source(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    for name, body in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(body, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


def _clone(tmp_path: Path, files: dict[str, str]) -> tuple[Workspaces, Path]:
    workspaces = Workspaces(tmp_path / "work", source_repo=str(_source(tmp_path, files)))
    workspaces.create(REQUEST_ID)
    return workspaces, workspaces.root / REQUEST_ID


@pytest.fixture
def staged(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What the platform-owned index holds after each `git add`. That index is temporary, so it is read in place."""
    seen: list[str] = []
    real = workspace_module._run_git

    def spy(args: list[str], cwd: Path | None = None) -> str:
        output = real(args, cwd)
        if args[0] == "add":
            seen.append(real(["diff", "--cached", "--name-only"], cwd))
        return output

    monkeypatch.setattr(workspace_module, "_run_git", spy)
    return seen


def _refusal_text(paths: list[str]) -> str:
    return (
        "Submission refused: a changed file has a secret-like name and cannot be submitted: "
        f"{', '.join(paths)}. Nothing was stored. Remove the change and submit again."
    )


def test_unchanged_secret_named_files_are_never_staged_or_stored(tmp_path: Path, staged: list[str]) -> None:
    workspaces, clone = _clone(tmp_path, MOCK_SOURCE)
    (clone / "main.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")

    files, patch = workspaces.collect_diff(REQUEST_ID)
    reference = workspaces.save_diff(REQUEST_ID, patch)

    assert files == ("main.tf",)
    assert staged == ["main.tf\n"]  # the index holds only the .tf change
    for secret_name in (".env", "terraform.tfstate", "keys/server.pem"):
        assert secret_name not in patch
    assert MOCK_VALUE not in patch
    assert 'resource "aws_subnet" "a" {}' in patch
    assert (workspaces.root / reference).read_bytes() == patch.encode("utf-8")  # the legitimate change, byte for byte


@pytest.mark.parametrize(
    "secret_name",
    [
        ".env",
        ".env.local",
        "terraform.tfstate",
        "terraform.tfstate.backup",
        "keys/app.pem",
        "UPPER.PEM",
        "api.key",
        "id_rsa",
        "id_rsa.pub",
        "prod.tfvars",
        "prod.tfvars.json",
        "plan.tfplan",
        "cert.p12",
        "creds/credentials.json",
        ".terraform/providers/x.bin",
    ],
)
def test_agent_created_secret_named_file_refuses_the_submission_and_names_only_the_path(
    tmp_path: Path, secret_name: str, staged: list[str]
) -> None:
    workspaces, clone = _clone(tmp_path, {"main.tf": "# MOCK\n"})
    (clone / "main.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")
    (clone / secret_name).parent.mkdir(parents=True, exist_ok=True)
    (clone / secret_name).write_text(f"{MOCK_VALUE}\n", encoding="utf-8")

    with pytest.raises(WorkspaceError) as refused:
        workspaces.collect_diff(REQUEST_ID)

    assert str(refused.value) == _refusal_text([secret_name])  # the path, and nothing else
    assert MOCK_VALUE not in str(refused.value)
    assert staged == []  # refused before anything is staged
    assert not (workspaces.root / "_diffs").exists()


def test_several_secret_named_changes_are_all_named_in_one_refusal(tmp_path: Path) -> None:
    workspaces, clone = _clone(tmp_path, {"main.tf": "# MOCK\n"})
    (clone / ".env").write_text(f"{MOCK_VALUE}\n", encoding="utf-8")
    (clone / "terraform.tfstate").write_text(f"{MOCK_VALUE}\n", encoding="utf-8")
    (clone / "keys").mkdir()
    (clone / "keys" / "server.pem").write_text(f"{MOCK_VALUE}\n", encoding="utf-8")

    with pytest.raises(WorkspaceError) as refused:
        workspaces.collect_diff(REQUEST_ID)

    assert str(refused.value) == _refusal_text([".env", "keys/server.pem", "terraform.tfstate"])


def test_changed_tracked_secret_file_refuses_the_submission(tmp_path: Path) -> None:
    workspaces, clone = _clone(tmp_path, MOCK_SOURCE)
    (clone / ".env").write_text(f"MOCK_ENV=changed-{MOCK_VALUE}\n", encoding="utf-8")

    with pytest.raises(WorkspaceError) as refused:
        workspaces.collect_diff(REQUEST_ID)

    assert str(refused.value) == _refusal_text([".env"])


def test_deleted_tracked_secret_file_refuses_the_submission(tmp_path: Path) -> None:
    workspaces, clone = _clone(tmp_path, MOCK_SOURCE)
    (clone / "terraform.tfstate").unlink()

    with pytest.raises(WorkspaceError) as refused:
        workspaces.collect_diff(REQUEST_ID)

    assert str(refused.value) == _refusal_text(["terraform.tfstate"])


@pytest.mark.parametrize("name", ["variables.tf", "terraform.tfvars.example", "keys.tf", "env.tf", "main.tf"])
def test_ordinary_terraform_names_are_not_treated_as_secrets(tmp_path: Path, name: str) -> None:
    workspaces, clone = _clone(tmp_path, {"main.tf": "# MOCK\n"})
    (clone / name).write_text('variable "x" {}\n', encoding="utf-8")

    files, patch = workspaces.collect_diff(REQUEST_ID)

    assert files == (name,)
    assert "variable" in patch


def test_git_exclusion_alone_keeps_a_secret_file_out_of_the_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, staged: list[str]
) -> None:
    """The second layer: with the pre-check bypassed, git's own pathspec exclusion still keeps the file out."""
    workspaces, clone = _clone(tmp_path, {"main.tf": "# MOCK\n"})
    (clone / "main.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")
    (clone / ".env").write_text(f"{MOCK_VALUE}\n", encoding="utf-8")
    (clone / "keys").mkdir()
    (clone / "keys" / "server.pem").write_text(f"{MOCK_VALUE}\n", encoding="utf-8")
    monkeypatch.setattr(workspace_module, "_secret_file_changes", lambda _path: ())

    files, patch = workspaces.collect_diff(REQUEST_ID)

    assert files == ("main.tf",)
    assert MOCK_VALUE not in patch
    assert staged == ["main.tf\n"]
