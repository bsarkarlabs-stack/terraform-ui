"""Runs the existing validator image with the flags of the compose service `validator`. Test helper only.

The flags are read from docker-compose.yml, so a weakened service definition weakens the tested container too.
Nothing is built or pulled. Every container started here is named sbe-aarav-omkar-f02-*.

Worker for api/tests/unit/test_validation_real_validator.py and api/tests/db/test_validation_app_real.py:
    python validator/tests/sandbox.py worker NAME WORK_DIR [--slow]     (stop it with: docker rm -f NAME)
--slow puts the shims below in front of the real tools and sets CHECK_TIMEOUT to SLOW_LIMIT.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("SBE_IMAGE", "sbe-aarav-validator:local")
SLOW_LIMIT = 30

# A step named in request.tf ("runaway-<step>") overruns the limit; every other call is the untouched real tool.
# tflint becomes a process that never ends. init and validate are the REAL terraform, started 2 s before the limit.
SHIM = """#!/bin/sh
tool=${0##*/}
runaway() { grep -qs "runaway-$1" request.tf; }
if [ "$tool" = tflint ] && [ "$1" != --version ] && runaway tflint; then
  echo started >> /tmp/runaway.log
  exec sleep 4321
fi
if [ "$tool" = terraform ]; then
  case "$1" in init|validate) if runaway "$1"; then echo started >> /tmp/runaway.log; sleep $((CHECK_TIMEOUT - 2)); fi ;; esac
fi
exec "/usr/local/bin/$tool" "$@"
"""


def compose_flags() -> list[str]:
    """docker run flags equal to the compose service. A missing key raises KeyError: the sandbox was weakened."""
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    service = yaml.safe_load(text)["services"]["validator"]
    flags = ["--network", service["network_mode"], "--user", service["user"]]
    flags += ["--read-only"] if service["read_only"] else []
    flags += [part for cap in service["cap_drop"] for part in ("--cap-drop", cap)]
    flags += [part for option in service["security_opt"] for part in ("--security-opt", option)]
    flags += ["--cpus", str(service["cpus"]), "--pids-limit", str(service["pids_limit"])]
    flags += ["--memory", service["mem_limit"], "--memory-swap", service["memswap_limit"]]
    return flags + [part for mount in service["tmpfs"] for part in ("--tmpfs", mount)]


def docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - list arguments, no shell
        ["docker", *args],  # noqa: S607 - docker is found on PATH by design
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def run(*command: str, options: tuple[str, ...] = (), flags: list[str] | None = None, timeout: float = 300) -> tuple[int, str]:
    """One container in the foreground. Returns (exit code, output). It is always removed, also on a hang."""
    name = f"sbe-aarav-omkar-f02-{uuid.uuid4().hex[:8]}"
    try:
        done = docker(
            "run", "--name", name, "--rm", "--init", "--pull", "never",
            *(compose_flags() if flags is None else flags), *options, IMAGE, *command,
            timeout=timeout,
        )  # fmt: skip
        return done.returncode, done.stdout
    finally:
        docker("rm", "-f", name)


def shim_options(folder: Path, limit: int) -> tuple[str, ...]:
    folder.mkdir(parents=True, exist_ok=True)
    for tool in ("terraform", "tflint"):
        (folder / tool).write_bytes(SHIM.encode())
        (folder / tool).chmod(0o755)
    path = "PATH=/shims:/usr/local/bin:/usr/bin:/bin"
    return ("-v", f"{folder}:/shims:ro", "-e", path, "-e", f"CHECK_TIMEOUT={limit}")


def start_worker(name: str, work: Path, *, slow: bool) -> int:
    jobs = work.resolve() / "_validation"
    jobs.mkdir(parents=True, exist_ok=True)
    options = shim_options(work.resolve() / "shims", SLOW_LIMIT) if slow else ()
    done = docker(
        "run", "-d", "--name", name, "--init", "--pull", "never", *compose_flags(), *options,
        "-v", f"{jobs}:/jobs", "--entrypoint", "/usr/local/bin/sbe-worker", IMAGE,
    )  # fmt: skip
    print(done.stdout.strip())
    return done.returncode


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[1] != "worker" or sys.argv[4:] not in ([], ["--slow"]):
        sys.exit(__doc__)
    sys.exit(start_worker(sys.argv[2], Path(sys.argv[3]), slow=len(sys.argv) == 5))
