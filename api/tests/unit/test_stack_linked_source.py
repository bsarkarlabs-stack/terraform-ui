"""Stack validation for a repository with a linked local source (D6): the folder must be a root stack of that linked
source, not of the configured verified source. Host tests; the database lookup is replaced by a stub."""

from __future__ import annotations

import pytest

from app.discovery.config import ConnectionDetailError
from app.services import stack_admin


def _stack(root, folder: str) -> None:
    path = root / folder
    path.mkdir(parents=True)
    (path / "main.tf").write_text('provider "aws" {\n  region = "us-east-1"\n}\n', encoding="utf-8")


def test_linked_repository_uses_its_linked_source_for_stack_folders(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stack(tmp_path, "envs/dev")
    monkeypatch.setattr(stack_admin, "linked_source_name", lambda conn, project_id, label: "dummy-tf")
    monkeypatch.setattr(stack_admin, "linked_path", lambda name, environ: str(tmp_path) if name == "dummy-tf" else None)
    got = stack_admin.stack_dirs_in_source(
        lambda: None, conn=object(), project_id="p", repository_label="primary", environ={}
    )
    assert "envs/dev" in got


def test_unlinked_repository_falls_back_to_the_configured_source(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stack(tmp_path, "envs/prod")
    monkeypatch.setattr(stack_admin, "linked_source_name", lambda conn, project_id, label: None)
    got = stack_admin.stack_dirs_in_source(
        lambda: tmp_path, conn=object(), project_id="p", repository_label="primary", environ={}
    )
    assert "envs/prod" in got


def test_linked_name_missing_from_registry_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stack_admin, "linked_source_name", lambda conn, project_id, label: "gone-away")
    monkeypatch.setattr(stack_admin, "linked_path", lambda name, environ: None)
    with pytest.raises(ConnectionDetailError) as refused:
        stack_admin.stack_dirs_in_source(
            lambda: None, conn=object(), project_id="p", repository_label="primary", environ={}
        )
    assert refused.value.field == "repository_label"
