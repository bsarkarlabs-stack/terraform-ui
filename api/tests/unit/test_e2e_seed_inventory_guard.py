"""Guard tests for the acceptance driver's seed-inventory command (TEST-ONLY). No Docker, no stack.

The command must never fall back to the sbe-e2e project: without E2E_COMPOSE_PROJECT it exits before any subprocess.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.e2e import stack


def test_seed_inventory_without_project_refuses_and_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("E2E_COMPOSE_PROJECT", raising=False)
    calls: list[object] = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append((a, k)))

    with pytest.raises(SystemExit, match="E2E_COMPOSE_PROJECT"):
        stack.main(["seed-inventory"])
    assert calls == []


@pytest.mark.parametrize("value", ["sbe-e2e; rm", "UPPER", "", "x" * 64])
def test_seed_inventory_rejects_malformed_project_names(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("E2E_COMPOSE_PROJECT", value)
    calls: list[object] = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append((a, k)))

    with pytest.raises(SystemExit):
        stack.main(["seed-inventory"])
    assert calls == []


def test_seed_inventory_targets_only_the_named_project(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("E2E_COMPOSE_PROJECT", "sbe-senior05-d10")
    seen: list[list[str]] = []

    class Done:
        returncode = 0
        stderr = b""

    def fake_run(cmd: list[str], **kwargs: object) -> Done:
        seen.append(cmd)
        return Done()

    monkeypatch.setattr(subprocess, "run", fake_run)
    stack.main(["seed-inventory"])

    assert len(seen) == 1
    cmd = seen[0]
    assert cmd[cmd.index("-p") + 1] == "sbe-senior05-d10"
    assert "sbe-e2e" not in cmd
    assert cmd[-1] == "sbe_platform"  # the database name from the driver's fake local values
