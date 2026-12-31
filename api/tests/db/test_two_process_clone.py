"""I02-B / T-SI-02: a clone is never deleted by another process while a claim owns it.

Two checks on real PostgreSQL 16 and real processes:

1. Ownership. The parent claims a request (live lease, clone on disk). A second process runs the guarded
   removal for that request. The removal sees the open lease under the request row lock and refuses. The clone stays.
2. Ordering. A second process holds the request row lock for three seconds inside the guarded removal. A claim from a
   third process must wait for that lock, so it finishes only after the holder's removal has ended.
"""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import Engine

from tests.db.stage_b_support import Clock, make_project, make_source_repo, make_target, queue_for
from tests.db.two_process_worker import collect, seed_request, spawn


def test_clone_removal_in_another_process_never_removes_a_folder_claimed_by_another(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    queue_for(app_engine, work, source, frozenset({project["slug"]}), clock).claim(code, "agent-0")
    assert (work / code).is_dir()

    proc = spawn(
        "guarded_remove",
        {
            "code": code,
            "now": clock.now.isoformat(),
            "work": str(work),
            "source": str(source),
            "start": time.time() + 8,
        },
    )
    result = collect(proc)

    assert result["removed"] is False  # the live lease owns the clone: the other process refused
    assert (work / code).is_dir()  # the claimed folder is still there


def test_claim_in_another_process_waits_for_a_removal_that_holds_the_request_lock(
    app_engine: Engine, tmp_path: Path
) -> None:
    source = make_source_repo(tmp_path)
    work = tmp_path / "work"
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    code = seed_request(app_engine, project, target)
    clock = Clock()
    start = time.time() + 10

    holder = spawn(
        "guarded_remove",
        {
            "code": code,
            "now": clock.now.isoformat(),
            "work": str(work),
            "source": str(source),
            "start": start,
            "hold": 3,
        },
    )
    claimer = spawn(
        "claim_timed",
        {
            "code": code,
            "holder": "agent-1",
            "slug": project["slug"],
            "now": clock.now.isoformat(),
            "work": str(work),
            "source": str(source),
            "start": start + 1.5,  # starts while the holder still owns the row lock
        },
    )
    held = collect(holder)
    claimed = collect(claimer)

    assert held["removed"] is True  # no lease was open, so the holder removed the (absent) clone
    assert claimed["wins"] == 1
    assert claimed["finished_at"] >= held["removed_at"]  # the claim waited for the lock to be released
    assert (work / code).is_dir()  # the claim created its own clone after the removal
