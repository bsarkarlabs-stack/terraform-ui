"""The clone never takes git's local shortcut (phase C, the intermittent claim failure). No git is run here.

A local clone copies or links the source's object files one by one. Under the acceptance stack's bind mount the copy
could miss the HEAD commit, and the claim failed with "nonexistent object". The clone uses the transport instead,
so the objects come from git's own pack transfer.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services import workspace
from app.services.workspace import Workspaces


def test_clone_uses_the_transport_not_the_local_shortcut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def record(args: list[str], cwd: Path | None = None) -> str:
        calls.append(args)
        return ""

    monkeypatch.setattr(workspace, "_run_git", record)
    Workspaces(tmp_path / "work", source_repo="/srv/source").create("req-0101")
    assert len(calls) == 1
    clone = calls[0]
    assert clone[0] == "clone"
    assert "--no-local" in clone
    assert clone.index("--no-local") < clone.index("--")
    assert clone[-2] == "/srv/source"
