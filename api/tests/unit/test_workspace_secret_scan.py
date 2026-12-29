"""H4: the patch is scanned for secrets before it is stored or returned (B.8).

Real local git repos with MOCK content. No network, no AWS. Every secret-shaped value is test-only and built at
runtime from parts, so no secret-shaped literal sits in the source.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.domain.secret_check import contains_secret, secret_rules_in
from app.services.workspace import WorkspaceError, Workspaces

FAKE_AWS_KEY = "AKIA" + "0" * 16  # test-only, matches the AKIA rule shape
FAKE_GITHUB_TOKEN = "ghp_" + "0" * 36  # test-only, matches the ghp_ rule shape
FAKE_KEY_HEADER = "-----BEGIN " + "RSA " + "PRIVATE KEY-----"  # header line only, no key body
REQUEST_ID = "req-0101"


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
        (repo / name).write_text(body, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "mock source")
    return repo


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Workspaces, Path]:
    """A clone of a clean MOCK source. Returns the workspaces object and the clone folder."""
    source = _source(tmp_path, {"main.tf": "# MOCK source, no real values\nterraform {}\n"})
    root = tmp_path / "work"
    workspaces = Workspaces(root, source_repo=str(source))
    workspaces.create(REQUEST_ID)
    return workspaces, root / REQUEST_ID


def test_secret_in_an_added_line_is_refused_and_nothing_is_stored(workspace: tuple[Workspaces, Path]) -> None:
    workspaces, clone = workspace
    (clone / "subnet.tf").write_text(f'# MOCK\nlocal_key = "{FAKE_AWS_KEY}"\n', encoding="utf-8")

    with pytest.raises(WorkspaceError) as refused:
        workspaces.collect_diff(REQUEST_ID)

    message = str(refused.value)
    assert "aws-access-key-id" in message  # the rule name is shown
    assert FAKE_AWS_KEY not in message  # the value is never shown
    assert "Nothing was stored" in message
    assert not (workspaces.root / "_diffs").exists()  # no diff folder, no patch file


def test_secret_in_a_removed_line_is_refused(tmp_path: Path) -> None:
    # The secret is in the committed source, so removing it produces a "-" line in the patch.
    source = _source(tmp_path, {"old.tf": f'token_value = "{FAKE_GITHUB_TOKEN}"\n'})
    workspaces = Workspaces(tmp_path / "work", source_repo=str(source))
    workspaces.create(REQUEST_ID)
    (workspaces.root / REQUEST_ID / "old.tf").unlink()

    with pytest.raises(WorkspaceError, match="github-token"):
        workspaces.collect_diff(REQUEST_ID)
    assert not (workspaces.root / "_diffs").exists()


def test_private_key_header_is_refused(workspace: tuple[Workspaces, Path]) -> None:
    workspaces, clone = workspace
    (clone / "keys.tf").write_text(f"{FAKE_KEY_HEADER}\n", encoding="utf-8")

    with pytest.raises(WorkspaceError, match="private-key-block"):
        workspaces.collect_diff(REQUEST_ID)


def test_save_diff_refuses_a_secret_patch_and_writes_nothing(tmp_path: Path) -> None:
    workspaces = Workspaces(tmp_path / "work", source_repo=None)
    patch = f"diff --git a/x.tf b/x.tf\n+key = {FAKE_AWS_KEY}\n"

    with pytest.raises(WorkspaceError, match="aws-access-key-id"):
        workspaces.save_diff(REQUEST_ID, patch)

    assert not (tmp_path / "work" / "_diffs").exists()


def test_clean_patch_is_returned_and_stored_exactly_as_scanned(workspace: tuple[Workspaces, Path]) -> None:
    workspaces, clone = workspace
    (clone / "subnet.tf").write_text('resource "aws_subnet" "a" {}\n', encoding="utf-8")

    files, patch = workspaces.collect_diff(REQUEST_ID)
    reference = workspaces.save_diff(REQUEST_ID, patch)

    assert files == ("subnet.tf",)
    assert "aws_subnet" in patch
    assert reference == "_diffs/req-0101.patch"
    stored = (workspaces.root / reference).read_bytes().decode("utf-8")
    assert stored == patch  # the scanned text is the stored text, byte for byte
    assert _git(clone, "rev-list", "--count", "HEAD").strip() == "1"  # nothing committed


def test_secret_rule_names_are_returned_and_the_value_is_not_part_of_them() -> None:
    assert secret_rules_in(f"x = {FAKE_AWS_KEY}") == ("aws-access-key-id",)
    assert secret_rules_in(f"{FAKE_GITHUB_TOKEN} and {FAKE_KEY_HEADER}") == ("github-token", "private-key-block")
    assert secret_rules_in("plain text, no secret shape") == ()


def test_contains_secret_behaviour_is_unchanged_for_value_rules() -> None:
    assert contains_secret(FAKE_AWS_KEY)
    assert contains_secret({"note": FAKE_GITHUB_TOKEN})
    assert not contains_secret("subnet_id = 42")
