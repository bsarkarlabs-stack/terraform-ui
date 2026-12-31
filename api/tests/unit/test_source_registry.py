"""Named Source Registry (D6): names map to local Git repositories only; paths never reach a caller.

No network, no real repository content: a folder with a `.git` entry is enough to be a source for these rules.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.discovery.source_registry import REGISTRY_FILE_ENV, RegistryError, linked_path, load_registry, parse_registry


def _repo(root: Path, name: str) -> Path:
    folder = root / name
    (folder / ".git").mkdir(parents=True)
    return folder


def test_valid_names_to_local_repositories_are_kept(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "infra")
    sources = parse_registry({"sources": {"infra": {"path": str(repo)}}})
    assert sources == {"infra": repo}


@pytest.mark.parametrize(
    "bad_name",
    ["Infra", "-infra", "has space", "x" * 64, "../etc", ""],
)
def test_bad_names_are_left_out(tmp_path: Path, bad_name: str) -> None:
    repo = _repo(tmp_path, "infra")
    assert parse_registry({"sources": {bad_name: {"path": str(repo)}}}) == {}


def test_urls_relative_paths_missing_folders_and_non_repositories_are_left_out(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    entries = {
        "remote": {"path": "https://example.invalid/infra.git"},
        "ssh": {"path": "git@example.invalid:infra.git"},
        "relative": {"path": "infra"},
        "missing": {"path": str(tmp_path / "absent")},
        "plain": {"path": str(plain)},
        "not-a-dict": "not-an-object",
    }
    assert parse_registry({"sources": entries}) == {}


def test_wrong_shape_is_refused_without_echoing_content() -> None:
    with pytest.raises(RegistryError) as exc:
        parse_registry({"sources": ["secret-looking-value"]})
    assert "secret" not in str(exc.value)


def test_unset_registry_means_no_names(tmp_path: Path) -> None:
    assert load_registry({}) == {}
    assert load_registry({REGISTRY_FILE_ENV: "  "}) == {}


def test_registry_file_is_read_each_time_and_must_be_absolute(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "infra")
    file = tmp_path / "sources.json"
    file.write_text(json.dumps({"sources": {"infra": {"path": str(repo)}}}), encoding="utf-8")
    env = {REGISTRY_FILE_ENV: str(file)}
    assert linked_path("infra", env) == str(repo)
    file.write_text(json.dumps({"sources": {}}), encoding="utf-8")
    assert linked_path("infra", env) is None  # an edit applies at once
    with pytest.raises(RegistryError):
        load_registry({REGISTRY_FILE_ENV: "sources.json"})


def test_unlinked_or_unknown_name_resolves_to_nothing(tmp_path: Path) -> None:
    assert linked_path(None, {}) is None
    assert linked_path("nope", {REGISTRY_FILE_ENV: str(tmp_path / "missing.json")}) is None
