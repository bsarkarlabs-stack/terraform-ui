"""Detected stacks for the mapping screen: root and named-folder layouts are listed, and an empty or unreadable
source returns guidance instead of an error. Runs on temporary folders; the database read is stubbed, so no
container is needed.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.routers import source_stacks_api as api

STACK_TF = 'terraform {\n  required_providers {\n    aws = { source = "hashicorp/aws" }\n  }\n}\n'


class _Rows:
    def all(self) -> list:
        return []


class _Conn:
    def __enter__(self) -> _Conn:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, _stmt: object) -> _Rows:
        return _Rows()


class _Engine:
    def connect(self) -> _Conn:
        return _Conn()


@pytest.fixture(autouse=True)
def _stub_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "runtime_engine", lambda _request: _Engine())


def _call(monkeypatch: pytest.MonkeyPatch, source) -> api.SourceStacksOut:
    monkeypatch.setattr(api, "project_source_root", lambda _engine, _project_id: source)
    ctx = SimpleNamespace(project_id="00000000-0000-0000-0000-000000000001")
    return api.source_stacks(request=SimpleNamespace(), ctx=ctx)  # type: ignore[arg-type]


def test_repository_root_stack_is_listed_with_its_label(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    (tmp_path / "main.tf").write_text(STACK_TF, encoding="utf-8")

    out = _call(monkeypatch, tmp_path)

    assert out.configured is True
    assert out.guidance is None
    assert [(s.source_dir, s.label, s.mapped_to) for s in out.stacks] == [(".", "Repository root", [])]


def test_named_folder_stacks_are_listed_in_order(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    for name in ("network", "app"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "main.tf").write_text(STACK_TF, encoding="utf-8")

    out = _call(monkeypatch, tmp_path)

    assert [s.source_dir for s in out.stacks] == ["app", "network"]
    assert out.guidance is None


def test_source_without_stacks_gives_guidance_not_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    (tmp_path / "notes.txt").write_text("no terraform here", encoding="utf-8")

    out = _call(monkeypatch, tmp_path)

    assert out.configured is True
    assert out.stacks == []
    assert out.guidance is not None
    assert "No Terraform stack was found" in out.guidance.reason
    assert len(out.guidance.layouts) == 2
    assert any("main.tf" in step for step in out.guidance.steps)


def test_no_configured_source_gives_guidance_and_no_path(monkeypatch: pytest.MonkeyPatch) -> None:
    out = _call(monkeypatch, None)

    assert out.configured is False
    assert out.stacks == []
    assert out.guidance is not None
    assert out.guidance.steps[0].startswith("The linked source must be a local folder")
    body = out.model_dump_json()
    assert "/srv" not in body and "C:" not in body and "SBE_SOURCE_REPO" not in body
