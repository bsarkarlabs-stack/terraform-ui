"""One short local PERF-01 proof. Read-only against 127.0.0.1. Not a release measurement."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from localhost import add_base_url, local_base_url

HERE = Path(__file__).resolve().parent


def _run(script: str, base_url: str) -> None:
    command = [sys.executable, str(HERE / script), "--base-url", base_url]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description="Short local performance proof")
    add_base_url(parser)
    args = parser.parse_args()
    base_url = local_base_url(args.base_url)
    _run("response_time.py", base_url)
    _run("concurrent_use.py", base_url)
    _run("resource_use.py", base_url)
    print("short_run=ok measurement=not_final")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
