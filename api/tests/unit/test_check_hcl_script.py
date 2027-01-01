"""scripts/check-hcl.sh (GAP-22): the script never runs `terraform init`, validate runs only against a baked-in
provider directory, and any SKIPPED check exits 2 (INCOMPLETE), never 0.

A fake terraform, tflint and trivy record their calls, so the tests need no Terraform and no network. They need a
bash that can run a script with a shebang. The test is skipped when none is found."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "check-hcl.sh"
FAKE_TOOL = "#!/usr/bin/env bash\n"


def _bash() -> str | None:
    candidates = [os.environ.get("SBE_BASH"), r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            probe = subprocess.run([candidate, "-c", "echo ok"], capture_output=True, text=True, check=False)  # noqa: S603
            if probe.returncode == 0 and probe.stdout.strip() == "ok":
                return candidate
    return None


BASH = _bash()
needs_bash = pytest.mark.skipif(BASH is None, reason="no bash that can run the script on this host")


@pytest.fixture
def tools(tmp_path: Path) -> Iterator[dict[str, Path]]:
    """Fake terraform (logs every call; `validate` exit code from FAKE_VALIDATE_EXIT), tflint and trivy (pass)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    terraform = bin_dir / "terraform"
    terraform.write_text(
        FAKE_TOOL
        + 'echo "$*" >> "$CALL_LOG"\n'
        + 'if [ "$1" = "validate" ]; then\n'
        + '  if [ -d .terraform ]; then echo "baked-dir-present" >> "$CALL_LOG"; fi\n'
        + '  exit "${FAKE_VALIDATE_EXIT:-0}"\n'
        + "fi\n"
        + "exit 0\n",
        encoding="utf-8",
    )
    for name in ("tflint", "trivy"):
        (bin_dir / name).write_text(FAKE_TOOL + "exit 0\n", encoding="utf-8")
    for path in bin_dir.iterdir():
        os.chmod(path, 0o755)  # noqa: S103 - fake test tool must be executable
    yield {"bin": bin_dir, "log": log, "terraform": terraform}


def _run(tools: dict[str, Path], extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PATH"] = f"{tools['bin']}{os.pathsep}{env.get('PATH', '')}"
    env["TERRAFORM"] = str(tools["terraform"])
    env["CALL_LOG"] = str(tools["log"])
    env.pop("SBE_TF_BAKED_WORKDIR", None)
    env.update(extra_env or {})
    return subprocess.run([BASH, str(SCRIPT)], capture_output=True, text=True, env=env, cwd=str(REPO), check=False)  # noqa: S603


def _calls(tools: dict[str, Path]) -> list[str]:
    return tools["log"].read_text(encoding="utf-8").splitlines() if tools["log"].exists() else []


def test_the_script_never_runs_terraform_init() -> None:
    executable_lines = [
        line
        for line in SCRIPT.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    # Lines that run terraform. echo lines only describe the rule, so they are skipped.
    runs_init = [
        line for line in executable_lines if "echo" not in line and re.search(r'("\$TF"|\bterraform)\s+init\b', line)
    ]
    assert not runs_init


@needs_bash
def test_validate_is_skipped_without_a_baked_directory_and_the_run_is_incomplete(tools: dict[str, Path]) -> None:
    result = _run(tools)
    assert result.returncode == 2, result.stdout + result.stderr
    assert "validate: SKIPPED" in result.stdout
    assert "check-hcl: INCOMPLETE" in result.stdout
    assert "Not a pass" in result.stdout
    calls = _calls(tools)
    assert calls and calls[0].startswith("fmt -check")
    assert not [call for call in calls if call.startswith(("validate", "init"))]


@needs_bash
def test_validate_runs_against_a_baked_directory_and_never_inits(tools: dict[str, Path], tmp_path: Path) -> None:
    baked = tmp_path / "baked"
    (baked / ".terraform").mkdir(parents=True)
    result = _run(tools, {"SBE_TF_BAKED_WORKDIR": str(baked)})
    assert result.returncode == 0, result.stdout + result.stderr
    assert "validate: OK" in result.stdout
    calls = _calls(tools)
    assert "validate -no-color" in calls
    assert "baked-dir-present" in calls  # the prepared directory was in place when validate ran
    assert not [call for call in calls if call.startswith("init")]


@needs_bash
def test_a_baked_directory_that_fails_validate_exits_1(tools: dict[str, Path], tmp_path: Path) -> None:
    baked = tmp_path / "baked"
    (baked / ".terraform").mkdir(parents=True)
    result = _run(tools, {"SBE_TF_BAKED_WORKDIR": str(baked), "FAKE_VALIDATE_EXIT": "1"})
    assert result.returncode == 1, result.stdout + result.stderr
    assert "validate: FAILED" in result.stdout
    assert "check-hcl: FAILED" in result.stdout


@needs_bash
def test_a_baked_path_without_a_terraform_directory_is_a_skip_not_a_pass(
    tools: dict[str, Path], tmp_path: Path
) -> None:
    result = _run(tools, {"SBE_TF_BAKED_WORKDIR": str(tmp_path / "missing")})
    assert result.returncode == 2
    assert "validate: SKIPPED" in result.stdout
