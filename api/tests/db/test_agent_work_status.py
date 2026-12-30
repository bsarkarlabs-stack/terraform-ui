"""GET /agents work status on real PostgreSQL 16 (C0-2, GAP-19): busy, active_request_code and last_attempt_failed come
from the session's lease and latest job attempt, and so does the E.20 status_label. Rows are inserted directly, so no
MCP call is involved."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert, select, update

from app.auth.identity import Identity
from app.db.schema import agent_sessions, job_attempts, leases, requests
from app.domain.leases import digest
from app.domain.request_state import RequestState
from app.services.requests_db import create_request, dashboard_actor
from tests.db.helpers import new_agent, new_job, new_request, new_session, uid
from tests.db.stage_b_support import (
    GOOD_CONFIG,
    TTL,
    Clock,
    make_project,
    make_source_repo,
    make_target,
    make_user,
    queue_for,
)
from tests.db.test_requests_api import _client


def _session_with_attempt(
    engine: Engine,
    project_id: uuid.UUID,
    target_id: uuid.UUID,
    status: str,
    *,
    lease_for: timedelta | None,
) -> tuple[uuid.UUID, str]:
    """One agent session with one attempt, and a lease that ends lease_for from now when given."""
    with engine.begin() as conn:
        agent_id = new_agent(conn, project_id)
        session_id = new_session(conn, project_id, agent_id)
        request_id = new_request(conn, project_id, target_id, origin="cursor", agent_id=agent_id)
        job_id = new_job(conn, project_id, request_id, status="running")
        ended = None if status in ("claimed", "running") else datetime.now(UTC)
        attempt_id = conn.execute(
            insert(job_attempts)
            .values(
                project_id=project_id,
                job_id=job_id,
                request_id=request_id,
                attempt_no=1,
                agent_session_id=session_id,
                lease_epoch=1,
                status=status,
                ended_at=ended,
            )
            .returning(job_attempts.c.id)
        ).scalar_one()
        if lease_for is not None:
            conn.execute(
                insert(leases).values(
                    project_id=project_id,
                    job_attempt_id=attempt_id,
                    request_id=request_id,
                    agent_session_id=session_id,
                    fencing_epoch=1,
                    token_digest=digest(uid()),
                    expires_at=datetime.now(UTC) + lease_for,
                )
            )
        code = conn.execute(select(requests.c.code).where(requests.c.id == request_id)).scalar_one()
    return session_id, code


def test_busy_code_and_last_failure_come_from_the_lease_and_attempt(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    owner = make_user(app_engine, project, role="requester")
    open_target = make_target(app_engine, project)
    closed_target = make_target(app_engine, project, restricted_to=[(owner, "requester")])
    live = timedelta(minutes=5)
    busy, code = _session_with_attempt(app_engine, project["id"], open_target["id"], "running", lease_for=live)
    hidden, hidden_code = _session_with_attempt(
        app_engine, project["id"], closed_target["id"], "running", lease_for=live
    )
    expired, _ = _session_with_attempt(
        app_engine, project["id"], open_target["id"], "running", lease_for=-timedelta(minutes=1)
    )
    failed, _ = _session_with_attempt(app_engine, project["id"], open_target["id"], "failed", lease_for=None)
    reader = make_user(app_engine, project, role="requester")

    with _client(tmp_path, app_engine, reader["login"]) as api:
        response = api.get(f"/api/v1/projects/{project['slug']}/agents")

    assert response.status_code == 200, response.text
    work = {
        row["session_id"]: (row["busy"], row["active_request_code"], row["last_attempt_failed"])
        for row in response.json()
    }
    assert work == {
        str(busy): (True, code, False),
        str(hidden): (True, None, False),
        str(expired): (False, None, False),
        str(failed): (False, None, True),
    }
    assert hidden_code not in response.text


def _agent_rows(tmp_path: Path, engine: Engine, project: dict[str, Any], login: str, path: str) -> dict[str, Any]:
    with _client(tmp_path, engine, login) as api:
        response = api.get(f"/api/v1/projects/{project['slug']}/{path}")
    assert response.status_code == 200, response.text
    return {row["session_id"]: row for row in response.json()}


def _change_session(engine: Engine, session_id: uuid.UUID, **values: Any) -> None:
    with engine.begin() as conn:
        conn.execute(update(agent_sessions).where(agent_sessions.c.id == session_id).values(**values))


def test_e20_status_label_on_the_live_list(app_engine: Engine, tmp_path: Path) -> None:
    """E.20-1 through the real GET /agents: connected, busy, lease expired, last attempt failed, background."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    reader = make_user(app_engine, project, role="requester")
    live = timedelta(minutes=5)
    with app_engine.begin() as conn:
        idle = new_session(conn, project["id"], new_agent(conn, project["id"]))
    busy, code = _session_with_attempt(app_engine, project["id"], target["id"], "running", lease_for=live)
    expired, _ = _session_with_attempt(
        app_engine, project["id"], target["id"], "running", lease_for=-timedelta(minutes=1)
    )
    background, _ = _session_with_attempt(app_engine, project["id"], target["id"], "running", lease_for=live)
    _change_session(app_engine, background, execution_mode="background_agent")
    failed_code = _new_request(app_engine, project, target, reader, 5)
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), Clock())
    _, token = queue.claim(failed_code, "agent-fail")
    queue.update_status(failed_code, token, RequestState.FAILED)
    failed = _session_of(app_engine, failed_code)

    rows = _agent_rows(tmp_path, app_engine, project, reader["login"], "agents")

    assert {key: (row["status_label"], row["last_attempt_failed"]) for key, row in rows.items()} == {
        str(idle): ("connected", False),
        str(busy): ("busy", False),
        str(expired): ("connected", False),
        failed: ("connected", True),
        str(background): ("background_not_configured", False),
    }
    assert rows[str(busy)]["active_request_code"] == code
    assert rows[str(busy)]["session_status"] == "active"  # the stored status is unchanged


def test_e20_busy_turns_connected_when_the_lease_is_released(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    reader = make_user(app_engine, project, role="requester")
    session, _ = _session_with_attempt(
        app_engine, project["id"], target["id"], "running", lease_for=timedelta(minutes=5)
    )
    before = _agent_rows(tmp_path, app_engine, project, reader["login"], "agents")[str(session)]
    assert (before["status_label"], before["busy"]) == ("busy", True)

    with app_engine.begin() as conn:
        conn.execute(
            update(leases)
            .where(leases.c.agent_session_id == session)
            .values(released_at=datetime.now(UTC), release_reason="submitted")
        )

    after = _agent_rows(tmp_path, app_engine, project, reader["login"], "agents")[str(session)]
    assert (after["status_label"], after["busy"], after["active_request_code"]) == ("connected", False, None)


def test_e20_an_unexpired_lease_does_not_make_a_silent_or_ended_session_busy(
    app_engine: Engine, tmp_path: Path
) -> None:
    """The heartbeat wins over the lease: the session leaves the live list and is disconnected on the history."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    reader = make_user(app_engine, project, role="requester")
    now = datetime.now(UTC)
    changes: dict[str, dict[str, Any]] = {
        "stale": {"last_heartbeat_at": now - timedelta(hours=1)},
        "lost": {"status": "lost"},
        "closed": {"status": "closed", "ended_at": now},
    }
    sessions: dict[str, str] = {}
    for name, values in changes.items():
        session, _ = _session_with_attempt(
            app_engine, project["id"], target["id"], "running", lease_for=timedelta(minutes=5)
        )
        _change_session(app_engine, session, **values)
        sessions[name] = str(session)

    assert _agent_rows(tmp_path, app_engine, project, reader["login"], "agents") == {}
    rows = _agent_rows(tmp_path, app_engine, project, reader["login"], "agents/history")
    assert {name: rows[session]["status_label"] for name, session in sessions.items()} == {
        "stale": "disconnected",
        "lost": "disconnected",
        "closed": "ended",
    }


# --- BUG-E20-F: last_attempt_failed after a claim ends through the real queue path -------------------------------


def _new_request(engine: Engine, project: dict[str, Any], target: dict[str, Any], user: dict[str, Any], n: int) -> str:
    with engine.begin() as conn:
        _, code, _ = create_request(
            conn,
            project_id=project["id"],
            actor=dashboard_actor(Identity(user_id=user["id"], login=user["login"])),
            idempotency_key=f"e20f-{uid()}-key",
            target_key=target["key"],
            operation="create",
            resource_type="aws_subnet",
            summary="E20-F test",
            configuration={**GOOD_CONFIG, "cidr_block": f"10.10.{20 + n}.0/24"},
        )
    return str(code)


def _session_of(engine: Engine, code: str, attempt_no: int = 1) -> str:
    """The session that made this attempt of the request. A claim opens a new session each time."""
    with engine.connect() as conn:
        session = conn.execute(
            select(job_attempts.c.agent_session_id)
            .join(requests, requests.c.id == job_attempts.c.request_id)
            .where(requests.c.code == code, job_attempts.c.attempt_no == attempt_no)
        ).scalar_one()
    return str(session)


def test_bug_e20_f_a_failed_claim_shows_last_attempt_failed_on_get_agents(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, role="requester")
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    code = _new_request(app_engine, project, target, user, 0)
    _, token = queue.claim(code, "agent-fail")
    queue.update_status(code, token, RequestState.FAILED)

    row = _agent_rows(tmp_path, app_engine, project, user["login"], "agents")[_session_of(app_engine, code)]
    assert (row["status_label"], row["busy"], row["last_attempt_failed"]) == ("connected", False, True)


def test_bug_e20_f_a_release_or_an_expiry_is_not_a_failed_attempt(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, role="requester")
    clock = Clock()
    queue = queue_for(app_engine, tmp_path / "work", make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    released = _new_request(app_engine, project, target, user, 1)
    _, token = queue.claim(released, "agent-release")
    queue.update_status(released, token, RequestState.PENDING)
    expired = _new_request(app_engine, project, target, user, 2)
    queue.claim(expired, "agent-expire")
    # The queue clock moves past the lease. The session heartbeat is the database time, so it stays fresh and both
    # sessions stay on the live list.
    clock.advance(TTL + timedelta(minutes=1))
    queue.sweep_all()

    rows = _agent_rows(tmp_path, app_engine, project, user["login"], "agents")
    for code in (released, expired):
        row = rows[_session_of(app_engine, code)]
        assert (row["status_label"], row["busy"], row["last_attempt_failed"]) == ("connected", False, False)


def test_bug_e20_f_a_later_successful_attempt_clears_the_flag(app_engine: Engine, tmp_path: Path) -> None:
    """Each claim opens its own session, so the later attempt is on a new session of the same agent.

    The session of the failed attempt keeps its own flag: its latest attempt is still the failed one."""
    project = make_project(app_engine)
    target = make_target(app_engine, project)
    user = make_user(app_engine, project, role="requester")
    work = tmp_path / "work"
    clock = Clock()
    queue = queue_for(app_engine, work, make_source_repo(tmp_path), frozenset({project["slug"]}), clock)
    failed = _new_request(app_engine, project, target, user, 3)
    _, token = queue.claim(failed, "agent-again")
    queue.update_status(failed, token, RequestState.FAILED)
    later = _new_request(app_engine, project, target, user, 4)
    _, token = queue.claim(later, "agent-again")
    (work / later / "subnet.tf").write_text('resource "aws_subnet" "new" {}\n', encoding="utf-8")
    assert queue.submit_code_diff(later, token).state == RequestState.CODE_READY

    rows = _agent_rows(tmp_path, app_engine, project, user["login"], "agents")
    assert rows[_session_of(app_engine, failed)]["last_attempt_failed"] is True
    later_row = rows[_session_of(app_engine, later)]
    assert (later_row["status_label"], later_row["last_attempt_failed"]) == ("connected", False)
