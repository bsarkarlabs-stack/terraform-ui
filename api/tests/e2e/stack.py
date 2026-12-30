"""Driver for the acceptance stack (Stage C.10). TEST-ONLY. Never used by the normal stack.

Every command uses the Compose project `sbe-e2e` and the override docker-compose.e2e.yml, so the laptop stack
(project sbe-platform, ports 3000 and 8000) is never touched. Only 127.0.0.1:13000 (web) and 127.0.0.1:18000 (API)
are published by this project.

    python -m tests.e2e.stack up --identity admin     # build and start; seed the test identities
    python -m tests.e2e.stack identity auditor        # recreate only the API as another test identity
    python -m tests.e2e.stack stop-api                # T-C7: stop the API container
    python -m tests.e2e.stack start-api               # T-C7: start it again and wait for /health
    python -m tests.e2e.stack outage-events <tag> <n> # T-C7: write n request.created events while the API is down
    python -m tests.e2e.stack down                    # stop the project; keeps its volumes (no -v)

Run from the `api/` folder with the venv: `.venv/Scripts/python -m tests.e2e.stack ...`.

The database and MCP values are fake local values for this stack only. They are set in the environment of the
Compose child process when they are not already set. Nothing is written to a file.
"""

from __future__ import annotations

import argparse
import json
import ntpath
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT = "sbe-e2e"
REPO_ROOT = Path(__file__).resolve().parents[3]
# Container paths of the two host folders the API mounts (docker-compose.yml). The check below compares them.
API_WORK_DEST = "/var/lib/sbe/work"
API_SOURCE_DEST = "/srv/source"
COMPOSE_FILES = ["-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"]
# Acceptance ports, the same values the override sets. Also passed in the environment (senior-01 side), so the
# acceptance driver never uses the laptop ports 3000 and 8000.
E2E_PORTS = {"API_HOST_PORT": "18000", "WEB_HOST_PORT": "13000"}
API_HEALTH_URL = os.environ.get("E2E_API_URL", "http://127.0.0.1:18000").rstrip("/") + "/health"
SEED_SQL = Path(__file__).with_name("seed_e2e_identities.sql")
OUTAGE_SQL = Path(__file__).with_name("outage_events.sql")
INVENTORY_SQL = Path(__file__).with_name("inventory_fixture.sql")
DISCOVERY_RESET_SQL = Path(__file__).with_name("discovery_reset.sql")
IDENTITIES = {"requester": "e2e-requester", "auditor": "e2e-auditor", "admin": "e2e-admin"}

# Fake values for the local acceptance stack only (never a real credential).
LOCAL_DEFAULTS = {
    "POSTGRES_USER": "sbe",
    "POSTGRES_PASSWORD": "e2e-local-only-pw",
    "POSTGRES_DB": "sbe_platform",
    "APP_DB_PASSWORD": "e2e-local-only-app-pw",
    "SBE_MCP_TOKEN": "e2e-mcp-token-FAKE-local-0123456789",
}


def compose_env(identity: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    # Always use the fake local values. Never inherit host secrets such as a real
    # SBE_MCP_TOKEN from the Windows user environment or .env (that broke the MCP calls).
    for key, value in LOCAL_DEFAULTS.items():
        env[key] = value
    env.update(E2E_PORTS)
    if identity is not None:
        env["E2E_DEV_USER"] = IDENTITIES[identity]
    return env


def compose(
    args: list[str], *, identity: str | None = None, stdin: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["docker", "compose", "-p", PROJECT, *COMPOSE_FILES, *args]
    return subprocess.run(  # noqa: S603 - fixed argument list, no shell
        cmd,
        cwd=REPO_ROOT,
        env=compose_env(identity),
        input=stdin,
        capture_output=True,
        check=False,
        timeout=900,
    )


def run_or_fail(args: list[str], *, identity: str | None = None, stdin: bytes | None = None) -> bytes:
    done = compose(args, identity=identity, stdin=stdin)
    if done.returncode != 0:
        sys.stderr.write(done.stderr.decode("utf-8", errors="replace")[-2000:])
        raise SystemExit(f"docker compose {' '.join(args[:2])} failed with exit code {done.returncode}")
    return done.stdout


# One pass of the health wait: at most the 3 s urlopen timeout plus the 1 s sleep. A pass longer than the threshold
# means the host was suspended (Modern Standby); time.monotonic() keeps counting during that time on Windows.
HEALTH_PASS_SECONDS = 4
SUSPENDED_PASS_SECONDS = 15


def wait_api_health(timeout_seconds: int = 180) -> None:
    """Wait for /health. The budget counts awake time only: a detected host suspension extends the deadline."""
    now = time.monotonic()
    deadline = now + timeout_seconds
    suspended = 0.0
    last = "no response"
    while now < deadline:
        try:
            with urllib.request.urlopen(API_HEALTH_URL, timeout=3) as response:  # noqa: S310 - local URL
                if response.status == 200:
                    return
                last = f"status {response.status}"
        except OSError as exc:
            last = type(exc).__name__
        time.sleep(1)
        started, now = now, time.monotonic()
        if now - started > SUSPENDED_PASS_SECONDS:
            excess = now - started - HEALTH_PASS_SECONDS
            suspended += excess
            deadline += excess
            sys.stderr.write(f"API health wait: host suspended for about {excess:.0f} s, deadline extended\n")
    note = f"; host suspended for about {suspended:.0f} s, not counted" if suspended else ""
    raise SystemExit(f"API did not become healthy within {timeout_seconds} s ({last}{note})")


def psql(sql: bytes, extra: list[str] | None = None) -> bytes:
    """Run SQL as the owner role (POSTGRES_USER) in the e2e database. Used only by this driver."""
    user = compose_env()["POSTGRES_USER"]
    db = compose_env()["POSTGRES_DB"]
    args = ["exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1", "-q", "-U", user, "-d", db, *(extra or [])]
    return run_or_fail(args, stdin=sql)


def cmd_up(identity: str) -> None:
    run_or_fail(["up", "-d", "--build", "--wait"], identity=identity)
    psql(SEED_SQL.read_bytes())
    wait_api_health()
    print(f"sbe-e2e up: web http://127.0.0.1:13000, API http://127.0.0.1:18000, identity {IDENTITIES[identity]}")


def cmd_identity(identity: str) -> None:
    run_or_fail(["up", "-d", "--no-deps", "--force-recreate", "--wait", "api"], identity=identity)
    wait_api_health()
    print(f"API now runs as {IDENTITIES[identity]}")


def cmd_stop_api() -> None:
    run_or_fail(["stop", "api"])
    print("API stopped")


def cmd_start_api() -> None:
    run_or_fail(["start", "api"])
    wait_api_health()
    print("API started and healthy")


def cmd_outage_events(tag: str, count: int) -> None:
    if not re.fullmatch(r"[a-z0-9-]{1,12}", tag) or not 1 <= count <= 20:
        raise SystemExit("tag: lower-case letters, digits, dashes (max 12); count: 1 to 20")
    codes: list[str] = []
    script = bytearray()
    for index in range(1, count + 1):
        code = f"req-out-{tag}-{index}"
        summary = f"Outage event {tag} {index} (written while the API was stopped)"
        codes.append(code)
        script += f"\\set code '{code}'\n\\set summary '{summary}'\n".encode() + OUTAGE_SQL.read_bytes()
    psql(bytes(script))
    print("outage codes: " + ",".join(codes))


def cmd_seed_inventory() -> None:
    _load_e2e_sql("seed-inventory", INVENTORY_SQL)


def cmd_reset_discovery() -> None:
    _load_e2e_sql("reset-discovery", DISCOVERY_RESET_SQL)


def _load_e2e_sql(command: str, sql_path: Path) -> None:
    """Run one test-only SQL file in the stack named by E2E_COMPOSE_PROJECT. No default: a missing value fails.

    Only the database container of that Compose project is used, so a run in another worktree never touches the
    sbe-e2e stack. The owner role runs the file. No AWS call is made.
    """
    project = os.environ.get("E2E_COMPOSE_PROJECT", "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", project):
        raise SystemExit(f"{command}: set E2E_COMPOSE_PROJECT to the Compose project of the stack to use")
    env = compose_env()
    cmd = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        "docker-compose.yml",
        "exec",
        "-T",
        "db",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-q",
        "-U",
        env["POSTGRES_USER"],
        "-d",
        env["POSTGRES_DB"],
    ]
    done = subprocess.run(  # noqa: S603 - fixed argument list, no shell
        cmd,
        cwd=REPO_ROOT,
        env=env,
        input=sql_path.read_bytes(),
        capture_output=True,
        check=False,
        timeout=300,
    )
    if done.returncode != 0:
        sys.stderr.write(done.stderr.decode("utf-8", errors="replace"))
        raise SystemExit(f"{command} failed in project {project} with exit code {done.returncode}")
    print(f"{command}: applied to compose project {project}")


def expected_api_mounts(work: Path | None = None) -> dict[str, Path]:
    """The host folders this worktree expects the API container to mount (work-e2e/ and .mock-source/)."""
    return {API_WORK_DEST: work or REPO_ROOT / "work-e2e", API_SOURCE_DEST: REPO_ROOT / ".mock-source"}


# Docker Desktop on Windows may report the bind source D:\x as /run/desktop/mnt/host/d/x. Only this form is translated.
DOCKER_DESKTOP_SOURCE = re.compile(r"/run/desktop/mnt/host/([A-Za-z])/(.+)")


def _same_host_path(actual: str, expected: Path) -> bool:
    """The whole path must be equal, drive letter included. A translated source is compared by Windows path rules."""
    translated = DOCKER_DESKTOP_SOURCE.fullmatch(actual)
    if translated:
        actual = f"{translated[1]}:\\{translated[2]}"
    rules = ntpath if translated else os.path
    return rules.normcase(rules.normpath(actual)) == rules.normcase(rules.normpath(str(expected)))


def mount_mismatches(mounts: list[dict[str, str]], expected: dict[str, Path]) -> list[str]:
    """Pure check: one problem line for each expected container path that is missing or mounted from elsewhere."""
    found = {str(mount.get("Destination", "")): str(mount.get("Source", "")) for mount in mounts}
    problems: list[str] = []
    for destination, path in expected.items():
        if destination not in found:
            problems.append(f"{destination} is not mounted (expected {path})")
        elif not _same_host_path(found[destination], path):
            problems.append(f"{destination} is mounted from {found[destination]}, this worktree expects {path}")
    return problems


def api_container_mounts() -> list[dict[str, str]]:
    """The mounts of the running sbe-e2e API container, read with docker inspect (no change to the stack)."""
    ids = compose(["ps", "-q", "api"]).stdout.decode("utf-8", errors="replace").split()
    if not ids:
        raise SystemExit("the sbe-e2e API container is not running: start the stack with stack.py up")
    done = subprocess.run(  # noqa: S603 - fixed argument list, no shell
        ["docker", "inspect", ids[0]],  # noqa: S607 - docker from PATH, as in compose()
        capture_output=True,
        check=False,
        timeout=60,
    )
    if done.returncode != 0:
        raise SystemExit(f"docker inspect failed with exit code {done.returncode}")
    return list(json.loads(done.stdout)[0].get("Mounts", []))


def check_api_mounts(work: Path | None = None) -> None:
    """Refuse when the running API mounts work-e2e/ or .mock-source from another worktree (not this stack)."""
    problems = mount_mismatches(api_container_mounts(), expected_api_mounts(work))
    if problems:
        detail = "; ".join(problems)
        raise SystemExit(
            f"sbe-e2e API mounts do not match this worktree: {detail}. "
            "Run `python -m tests.e2e.stack identity <name>` (or up) from this worktree before the acceptance run."
        )


def cmd_check_mounts() -> None:
    check_api_mounts()
    print("sbe-e2e API mounts match this worktree")


def cmd_down() -> None:
    run_or_fail(["down"])
    print("sbe-e2e stopped (volumes kept)")


def cmd_status() -> None:
    sys.stdout.write(compose(["ps"]).stdout.decode("utf-8", errors="replace"))


def random_tag() -> str:
    return secrets.token_hex(4)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Acceptance stack driver (sbe-e2e project, test only).")
    sub = parser.add_subparsers(dest="command", required=True)
    up = sub.add_parser("up")
    up.add_argument("--identity", choices=sorted(IDENTITIES), default="admin")
    identity = sub.add_parser("identity")
    identity.add_argument("name", choices=sorted(IDENTITIES))
    sub.add_parser("stop-api")
    sub.add_parser("start-api")
    outage = sub.add_parser("outage-events")
    outage.add_argument("tag", nargs="?", default=random_tag())
    outage.add_argument("count", nargs="?", type=int, default=2)
    sub.add_parser("down")
    sub.add_parser("status")
    sub.add_parser("seed-inventory")
    sub.add_parser("reset-discovery")
    sub.add_parser("check-mounts")
    args = parser.parse_args(argv)

    if args.command == "up":
        cmd_up(args.identity)
    elif args.command == "identity":
        cmd_identity(args.name)
    elif args.command == "stop-api":
        cmd_stop_api()
    elif args.command == "start-api":
        cmd_start_api()
    elif args.command == "outage-events":
        cmd_outage_events(args.tag, args.count)
    elif args.command == "down":
        cmd_down()
    elif args.command == "status":
        cmd_status()
    elif args.command == "seed-inventory":
        cmd_seed_inventory()
    elif args.command == "reset-discovery":
        cmd_reset_discovery()
    elif args.command == "check-mounts":
        cmd_check_mounts()


if __name__ == "__main__":
    main()
