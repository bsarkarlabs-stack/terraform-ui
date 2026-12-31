"""Child process for the two-process database tests (I02-B, T-SI-01 to T-SI-04).

Run by test_two_process_*.py as a real OS process:

    python -m tests.db.two_process_worker <scenario> <json-args>

It connects with TEST_APP_DATABASE_URL (the runtime role, never the owner) and prints one JSON line as its last output.
Each worker waits until the absolute `start` epoch, so the processes contend at the same moment.
Not collected by pytest.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine

from app.domain.leases import LeaseError
from app.services.inventory import start_scheduled_runs
from app.services.workspace import Workspaces
from app.store.postgres_requests import PostgresRequestStore
from tests.db.stage_b_support import Clock, queue_for

API_ROOT = Path(__file__).resolve().parents[2]


def spawn(scenario: str, args: dict[str, Any]) -> subprocess.Popen[str]:
    """Start one worker as a separate Python process rooted at the API folder."""
    env = {**os.environ, "PYTHONPATH": str(API_ROOT)}
    # Fixed interpreter and module name, arguments built by the tests: no user input reaches the command line.
    return subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "tests.db.two_process_worker", scenario, json.dumps(args)],
        cwd=API_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def collect(proc: subprocess.Popen[str]) -> dict[str, Any]:
    """Wait for one worker and return its JSON result. A worker that failed raises with its stderr tail."""
    out, err = proc.communicate(timeout=180)
    if proc.returncode != 0:
        raise AssertionError(f"worker exited {proc.returncode}: {err[-1500:]}")
    result: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
    return result


def seed_request(engine: Any, project: dict[str, Any], target: dict[str, Any]) -> str:
    """A new Pending request on the target, created the same way the dashboard creates one. Returns its code."""
    from app.auth.identity import Identity
    from app.services.requests_db import create_request, dashboard_actor
    from tests.db.stage_b_support import GOOD_CONFIG, make_user

    user = make_user(engine, project, "requester")
    identity = Identity(user_id=user["id"], login=user["login"])
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(identity),
            idempotency_key=f"two-process-{user['login']}",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="Two-process test",
            configuration=dict(GOOD_CONFIG),
        )
    return str(code)


def _wait_until(epoch: float) -> None:
    delay = epoch - time.time()
    if delay > 0:
        time.sleep(delay)


def _clock(now_iso: str) -> Clock:
    clock = Clock()
    clock.now = datetime.fromisoformat(now_iso)
    return clock


def _claim(args: dict[str, Any]) -> dict[str, Any]:
    engine = create_engine(os.environ["TEST_APP_DATABASE_URL"], pool_pre_ping=True)
    clock = _clock(args["now"])
    queue = queue_for(engine, Path(args["work"]), Path(args["source"]), frozenset({args["slug"]}), clock)
    _wait_until(args["start"])
    wins = refusals = 0
    other: list[str] = []
    for _ in range(args["attempts"]):
        try:
            queue.claim(args["code"], args["holder"])
            wins += 1
        except LeaseError:
            refusals += 1
        except Exception as exc:  # any other error is a defect: it is reported, never hidden
            other.append(type(exc).__name__)
    engine.dispose()
    return {"wins": wins, "refusals": refusals, "other_errors": other}


def _sweep(args: dict[str, Any]) -> dict[str, Any]:
    engine = create_engine(os.environ["TEST_APP_DATABASE_URL"], pool_pre_ping=True)
    clock = _clock(args["now"])
    queue = queue_for(engine, Path(args["work"]), Path(args["source"]), frozenset({args["slug"]}), clock)
    _wait_until(args["start"])
    result = queue.sweep_all()
    engine.dispose()
    return {"recovered": result["recovered"]}


def _guarded_remove(args: dict[str, Any]) -> dict[str, Any]:
    """Runs the ownership check on the clone, then removes it. `hold` keeps the row lock for that many seconds, so a
    claim in another process can be shown to wait for it."""
    engine = create_engine(os.environ["TEST_APP_DATABASE_URL"], pool_pre_ping=True)
    store = PostgresRequestStore(engine, clock=_clock(args["now"]))
    workspaces = Workspaces(Path(args["work"]), str(args["source"]))
    _wait_until(args["start"])
    timing: dict[str, float] = {}

    def remove() -> None:
        time.sleep(args.get("hold", 0))
        workspaces.remove(args["code"])
        timing["removed_at"] = time.time()

    removed = store.remove_clone_if_unclaimed(args["code"], remove)
    engine.dispose()
    return {"removed": removed, "removed_at": timing.get("removed_at")}


def _claim_timed(args: dict[str, Any]) -> dict[str, Any]:
    """One claim, timed, for the ordering check: it must finish after the holder's removal."""
    result = _claim({**args, "attempts": 1})
    result["finished_at"] = time.time()
    return result


def _schedule(args: dict[str, Any]) -> dict[str, Any]:
    engine = create_engine(os.environ["TEST_APP_DATABASE_URL"], pool_pre_ping=True)
    _wait_until(args["start"])
    runs = start_scheduled_runs(engine, datetime.fromisoformat(args["now"]), args["minutes"])
    engine.dispose()
    return {"runs": [str(run) for run in runs]}


SCENARIOS = {
    "claim": _claim,
    "claim_timed": _claim_timed,
    "sweep": _sweep,
    "guarded_remove": _guarded_remove,
    "schedule": _schedule,
}


def main(argv: list[str]) -> int:
    scenario, raw = argv[1], argv[2]
    result = SCENARIOS[scenario](json.loads(raw))
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
