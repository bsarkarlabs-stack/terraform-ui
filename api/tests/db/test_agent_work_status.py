"""GET /agents work status on real PostgreSQL 16 (C0-2, GAP-19): busy, active_request_code and last_attempt_failed come
from the session's lease and latest job attempt. Rows are inserted directly, so no MCP call is involved."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, insert, select

from app.db.schema import job_attempts, leases, requests
from app.domain.leases import digest
from tests.db.helpers import new_agent, new_job, new_request, new_session, uid
from tests.db.stage_b_support import make_project, make_target, make_user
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
