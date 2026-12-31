"""Stage K, K-2 (stack creation under concurrency): two real OS processes on PostgreSQL 16.

Defect found in static review of f98cb74: add_stack read the dependency edges without the project lock. Two concurrent
POST /stacks requests could both pass the cycle check and together form a loop. Here two child processes, started at
the same moment, create A depends on B and B depends on A. With the project lock exactly one stack is created and the
other gets 400 on depends_on. Without the lock both can commit and the project holds a loop.

Runs only with TEST_OWNER_DATABASE_URL (the `tests` Compose service). Without it the module is skipped with a reason:
a skip is never reported as a pass.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select

from app.db.extensions import stack_dependencies
from app.db.schema import stacks
from tests.db.stage_b_support import make_project, make_user
from tests.db.test_stage_c_api import _client
from tests.db.test_target_stack_admin import _account, _source

API_ROOT = Path(__file__).resolve().parents[2]

# The child runs as its own interpreter: it builds the app on the runtime role (TEST_APP_DATABASE_URL), waits for the
# shared start epoch, posts one stack and prints one JSON line. Fixed code; the parent passes only JSON arguments.
CHILD = r"""
import json, os, sys, time
from pathlib import Path
from sqlalchemy import create_engine
from tests.db.test_stage_c_api import _client

args = json.loads(sys.argv[1])
engine = create_engine(os.environ["TEST_APP_DATABASE_URL"], pool_pre_ping=True)
client = _client(Path(args["work_dir"]), engine, args["login"])
time.sleep(max(0.0, args["start"] - time.time()))
response = client.post(
    f"/api/v1/projects/{args['slug']}/stacks",
    json={"target_key": args["target_key"], "source_dir": args["source_dir"], "depends_on": args["depends_on"]},
)
print(json.dumps({"status": response.status_code, "body": response.json()}))
engine.dispose()
"""


def _spawn(args: dict[str, Any]) -> subprocess.Popen[str]:
    env = {**os.environ, "PYTHONPATH": str(API_ROOT)}
    return subprocess.Popen(  # noqa: S603 - fixed interpreter and code, JSON arguments built by this test
        [sys.executable, "-c", CHILD, json.dumps(args)],
        cwd=API_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _collect(proc: subprocess.Popen[str]) -> dict[str, Any]:
    out, err = proc.communicate(timeout=180)
    if proc.returncode != 0:
        raise AssertionError(f"child exited {proc.returncode}: {err[-1500:]}")
    result: dict[str, Any] = json.loads(out.strip().splitlines()[-1])
    return result


def _count(engine: Engine, table: Any, project_id: Any) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(select(func.count()).select_from(table).where(table.c.project_id == project_id)).scalar_one()
        )


@pytest.mark.skipif(
    not os.environ.get("TEST_OWNER_DATABASE_URL"),
    reason="TEST_OWNER_DATABASE_URL not set: run the `tests` Compose service for the two-process stack test",
)
def test_stage_k02_two_processes_cannot_create_a_dependency_loop(
    owner_engine: Engine,
    app_engine: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SBE_SOURCE_REPO", str(_source(tmp_path)))
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    _account(app_engine, project["id"])
    admin_client = _client(tmp_path, app_engine, admin["login"])
    target = admin_client.post(
        f"/api/v1/projects/{project['slug']}/targets",
        json={
            "key": "uat-east",
            "label": "UAT East",
            "aws_account_label": "uat-acct",
            "environment": "uat",
            "region_label": "us-east-1",
        },
    )
    assert target.status_code == 201, target.text

    base = {"slug": project["slug"], "login": admin["login"], "target_key": "uat-east", "work_dir": str(tmp_path)}
    start = time.time() + 20  # both children wait for this epoch, so their transactions overlap
    procs = [
        _spawn({**base, "source_dir": "stacks/app", "depends_on": "uat-east:stacks/network", "start": start}),
        _spawn({**base, "source_dir": "stacks/network", "depends_on": "uat-east:stacks/app", "start": start}),
    ]
    results = [_collect(proc) for proc in procs]

    assert sorted(result["status"] for result in results) == [201, 400], results
    refused = next(result for result in results if result["status"] == 400)
    assert refused["body"]["detail"]["field"] == "depends_on"
    assert _count(app_engine, stacks, project["id"]) == 1
    assert _count(app_engine, stack_dependencies, project["id"]) == 1
