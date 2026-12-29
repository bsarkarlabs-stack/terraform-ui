"""Stage B (phase 02b-stage-b-backend) tests: T-B2-01 to T-B8-03, no PostgreSQL needed.

Covered with the real code: auth and project rules (through the real dependency and a scripted fake connection), the
idempotent create and its replay, the in-memory request queue (claims, leases, recovery, retry limit), event
visibility, and the audit helper. Stage B ids that need the PostgreSQL store itself are not here; see the report.

Fakes come from test_stage_ab_a_portal.py.
"""

from __future__ import annotations

import asyncio
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth.rbac import PERMISSIONS, ProjectContext, require_project, target_allowed
from app.config import ConfigError
from app.domain.leases import LeaseError
from app.domain.request_state import RequestState
from app.mcp_server import build_mcp
from app.routers.events_api import _named_target_keys, event_visible, parse_last_event_id
from app.services import audit
from app.services.activity import ActivityLog
from app.services.request_queue import NOT_IN_SCOPE, RequestQueue, ScopeError
from app.services.requests_db import create_request, cursor_actor, dashboard_actor
from app.store.requests import InMemoryRequestStore, demo_records
from tests.unit.test_stage_ab_a_portal import (
    BASE,
    CONFIG,
    IDENTITY,
    PROJECT_ID,
    TARGET_UUID,
    FakeConn,
    FakeEngine,
    as_identity,
    make_app,
    settings,
    target_row,
)

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
PROJECT_SLUG = "demo"


def _ctx(role: str) -> ProjectContext:
    return ProjectContext(project_id=PROJECT_ID, slug=PROJECT_SLUG, identity=IDENTITY, role=role)


def _request_for(conn: FakeConn) -> SimpleNamespace:
    """The minimal request object the require_project dependency reads (request.app.state.engine)."""
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=FakeEngine(conn))))


# --- T-B2-01: fail closed -------------------------------------------------------------------------------------


def test_b2_01_no_identity_is_401_even_with_identity_headers() -> None:
    app = make_app(app_settings=settings(auth_mode="none"))
    response = TestClient(app).get(
        f"{BASE}/targets/unified-uat/vpcs",
        headers={"X-Dev-User": "local-owner", "X-User-Login": "local-owner"},
    )
    assert response.status_code == 401


def test_b2_01_oidc_mode_answers_503_until_built() -> None:
    app = make_app(app_settings=settings(auth_mode="oidc"))
    assert TestClient(app).get(f"{BASE}/targets/unified-uat/vpcs").status_code == 503


def test_b2_01_local_test_identity_is_refused_outside_local() -> None:
    with pytest.raises(ConfigError, match="only when APP_ENV=local"):
        settings(auth_mode="local_test", app_env="test").validate()


def test_b2_01_local_test_identity_is_allowed_only_in_local() -> None:
    settings(auth_mode="local_test", app_env="local").validate()  # does not raise


# --- T-B2-02: another project is a 404, the same as an unknown project ----------------------------------------


def test_b2_02_other_project_and_unknown_project_give_the_same_404() -> None:
    other_project = uuid.UUID(int=99)
    other_conn = FakeConn(script=[other_project, None])  # project exists, caller is not a member
    unknown_conn = FakeConn(script=[None])  # project does not exist

    other_app = make_app(other_conn)
    as_identity(other_app)
    unknown_app = make_app(unknown_conn)
    as_identity(unknown_app)

    other = TestClient(other_app).get(f"{BASE}/targets/unified-uat/vpcs")
    unknown = TestClient(unknown_app).get(f"{BASE}/targets/unified-uat/vpcs")
    assert other.status_code == 404
    assert unknown.status_code == 404
    assert other.json() == unknown.json()
    assert other_conn.rows("audit_events")  # the denial is audited for both
    assert unknown_conn.rows("audit_events")


# --- T-B2-03: target grants -----------------------------------------------------------------------------------


def test_b2_03_restricted_target_denies_a_viewer_grant_and_audits_it() -> None:
    conn = FakeConn(script=[SimpleNamespace(id=1), "viewer"])  # target has members; caller's target role is viewer
    allowed = target_allowed(conn, _ctx("requester"), TARGET_UUID, "create_request", "unified-uat")  # type: ignore[arg-type]
    assert allowed is False
    (row,) = conn.rows("audit_events")
    assert row["action"] == "access.denied"
    assert row["detail"]["role"] == "viewer"


def test_b2_03_restricted_target_allows_a_requester_grant() -> None:
    conn = FakeConn(script=[SimpleNamespace(id=1), "requester"])
    assert target_allowed(conn, _ctx("requester"), TARGET_UUID, "create_request", "unified-uat") is True  # type: ignore[arg-type]
    assert conn.inserts == []


def test_b2_03_unrestricted_target_uses_the_project_role() -> None:
    conn = FakeConn(script=[None])  # no target memberships: every project member keeps the project role
    assert target_allowed(conn, _ctx("requester"), TARGET_UUID, "create_request", "unified-uat") is True  # type: ignore[arg-type]


def test_b2_03_project_admin_keeps_every_target_without_a_query() -> None:
    conn = FakeConn()  # an empty script: any query would fail the test
    assert target_allowed(conn, _ctx("admin"), TARGET_UUID, "create_request", "unified-uat") is True  # type: ignore[arg-type]


# --- T-B2-04: audit read is limited to admin and auditor ------------------------------------------------------


def test_b2_04_only_auditor_and_admin_may_read_audit() -> None:
    assert PERMISSIONS["read_audit"] == frozenset({"auditor", "admin"})


@pytest.mark.parametrize("role", ["viewer", "requester", "approver"])
def test_b2_04_other_roles_are_refused_audit_read(role: str) -> None:
    conn = FakeConn(script=[PROJECT_ID, role])
    dependency = require_project("read_audit")
    with pytest.raises(HTTPException) as refused:
        dependency(slug=PROJECT_SLUG, request=_request_for(conn), identity=IDENTITY)  # type: ignore[arg-type]
    assert refused.value.status_code == 403


@pytest.mark.parametrize("role", ["auditor", "admin"])
def test_b2_04_auditor_and_admin_may_read_audit(role: str) -> None:
    conn = FakeConn(script=[PROJECT_ID, role])
    dependency = require_project("read_audit")
    ctx = dependency(slug=PROJECT_SLUG, request=_request_for(conn), identity=IDENTITY)  # type: ignore[arg-type]
    assert ctx.role == role


# --- T-B3-01 and T-B3-02: idempotent create --------------------------------------------------------------------


def _create(conn: FakeConn, key: str, summary: str = "Private subnet in the mock VPC") -> tuple[uuid.UUID, str, bool]:
    return create_request(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT_ID,
        actor=dashboard_actor(IDENTITY),
        idempotency_key=key,
        target_key="unified-uat",
        operation="create",
        resource_type="aws_subnet",
        summary=summary,
        configuration=CONFIG,
    )


def test_b3_01_same_key_and_input_replays_the_request_without_a_new_row() -> None:
    conn = FakeConn(script=[target_row(), None])
    request_id, code, created = _create(conn, "key-b3-01")
    assert created is True
    digest = conn.rows("requests")[0]["input_hash"]

    # Second call with the same key: the stored record matches the input hash, so the first request is returned.
    conn.script = [target_row(), SimpleNamespace(request_hash=digest, result_request_id=request_id), code]
    replay_id, replay_code, replay_created = _create(conn, "key-b3-01")
    assert (replay_id, replay_code, replay_created) == (request_id, code, False)
    assert len(conn.rows("requests")) == 1  # nothing new was written


def test_b3_02_same_key_with_different_input_is_409() -> None:
    conn = FakeConn(script=[target_row(), None])
    request_id, _, _ = _create(conn, "key-b3-02")
    stored_hash = conn.rows("requests")[0]["input_hash"]
    assert stored_hash

    conn.script = [target_row(), SimpleNamespace(request_hash="a-different-hash", result_request_id=request_id)]
    with pytest.raises(HTTPException) as conflict:
        _create(conn, "key-b3-02", summary="Changed summary for the same key")
    assert conflict.value.status_code == 409


# --- T-B4-01, T-B4-02, T-B4-03: MCP queue, scope and origin ----------------------------------------------------


@dataclass
class FakeWorkspaces:
    created: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    def create(self, request_id: str) -> str:
        self.created.append(request_id)
        return request_id

    def remove(self, request_id: str) -> None:
        self.removed.append(request_id)

    def collect_diff(self, request_id: str) -> tuple[tuple[str, ...], str]:
        return ("subnet.tf",), "diff --git a/subnet.tf b/subnet.tf\n"

    def save_diff(self, request_id: str, patch: str) -> str:
        return f"_diffs/{request_id}.patch"


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _queue(store: InMemoryRequestStore | None = None, clock: FakeClock | None = None) -> tuple[RequestQueue, FakeClock]:
    clock = clock or FakeClock()
    queue = RequestQueue(
        store=store or InMemoryRequestStore(demo_records()),
        workspaces=FakeWorkspaces(),  # type: ignore[arg-type]
        allowed_projects=frozenset({"proj-demo"}),
        lease_ttl=TTL,
        clock=clock,
    )
    return queue, clock


def test_b4_01_concurrent_claims_have_exactly_one_winner() -> None:
    queue, _ = _queue()
    racers = 8
    barrier = threading.Barrier(racers)
    winners: list[str] = []
    refused: list[BaseException] = []
    guard = threading.Lock()

    def claim(index: int) -> None:
        barrier.wait()
        try:
            queue.claim("req-0101", f"agent-{index}")
        except BaseException as exc:  # collected and checked below
            with guard:
                refused.append(exc)
        else:
            with guard:
                winners.append(f"agent-{index}")

    threads = [threading.Thread(target=claim, args=(i,)) for i in range(racers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(winners) == 1
    assert len(refused) == racers - 1
    assert all(isinstance(exc, LeaseError) for exc in refused)


def test_b4_02_request_outside_the_agent_project_is_refused_like_an_unknown_id() -> None:
    queue, _ = _queue()
    with pytest.raises(ScopeError) as other_project:
        queue.ensure_in_scope("req-0202")  # belongs to proj-other
    with pytest.raises(ScopeError) as unknown:
        queue.ensure_in_scope("req-9999")
    assert str(other_project.value) == str(unknown.value) == NOT_IN_SCOPE
    with pytest.raises(ScopeError):
        queue.claim("req-0202", "agent-a")


def test_b4_03_request_created_from_cursor_has_cursor_origin() -> None:
    conn = FakeConn(script=[uuid.UUID(int=7), target_row(), None])  # agent id, target lookup, no idempotency record
    actor = cursor_actor(conn, PROJECT_ID, "cursor-agent")  # type: ignore[arg-type]
    create_request(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT_ID,
        actor=actor,
        idempotency_key="key-b4-03",
        target_key="unified-uat",
        operation="create",
        resource_type="aws_subnet",
        summary="Subnet requested from Cursor",
        configuration=CONFIG,
    )
    (request_row,) = conn.rows("requests")
    assert request_row["origin"] == "cursor"
    assert request_row["created_by_agent_id"] == uuid.UUID(int=7)


@pytest.mark.xfail(
    strict=True,
    reason="B.4 names the new MCP tool create_request; the code registers it as create_request_from_cursor.",
)
def test_b4_03_mcp_tool_is_named_create_request(tmp_path: Path) -> None:
    queue, _ = _queue()
    mcp = build_mcp(queue, ActivityLog(tmp_path))
    names = {tool.name for tool in asyncio.run(mcp.list_tools())}
    assert "create_request" in names


# --- T-B5-01 and T-B5-02: both origins, manual mode recorded --------------------------------------------------


def test_b5_01_dashboard_and_cursor_requests_reach_the_same_first_state() -> None:
    agent_id = uuid.UUID(int=7)
    conn = FakeConn(script=[target_row(), None, agent_id, target_row(), None])
    _create(conn, "key-b5-dashboard")
    create_request(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT_ID,
        actor=cursor_actor(conn, PROJECT_ID, "cursor-agent"),  # type: ignore[arg-type]
        idempotency_key="key-b5-cursor",
        target_key="unified-uat",
        operation="create",
        resource_type="aws_subnet",
        summary="Subnet requested from Cursor",
        configuration=CONFIG,
    )
    rows = conn.rows("requests")
    assert [row["origin"] for row in rows] == ["dashboard", "cursor"]
    assert {row["state"] for row in rows} == {"Pending"}
    events = conn.rows("platform_events")
    assert [event["event_type"] for event in events if event["event_type"] == "request.created"] == [
        "request.created",
        "request.created",
    ]


def test_b5_02_manual_mode_is_recorded_on_request_and_job() -> None:
    conn = FakeConn(script=[target_row(), None])
    _create(conn, "key-b5-02")
    (request_row,) = conn.rows("requests")
    (job_row,) = conn.rows("jobs")
    assert request_row["execution_mode"] == "manual_ide"
    assert job_row["execution_mode"] == "manual_ide"
    assert job_row["status"] == "queued"


# --- T-B6-01, T-B6-02, T-B6-03: reliability of leases ---------------------------------------------------------


def test_b6_01_expired_lease_returns_the_request_to_pending() -> None:
    queue, clock = _queue()
    queue.claim("req-0101", "agent-a")
    clock.now = T0 + TTL + timedelta(seconds=1)
    (record,) = [r for r in queue.list_pending() if r.id == "req-0101"]
    assert record.state == RequestState.PENDING
    assert record.lease is None


def test_b6_02_state_survives_a_new_app_instance() -> None:
    store = InMemoryRequestStore(demo_records())
    first, clock = _queue(store=store)
    first.claim("req-0101", "agent-a")

    restarted, _ = _queue(store=store, clock=clock)  # a new process over the same stored state
    with pytest.raises(LeaseError):
        restarted.claim("req-0101", "agent-b")  # the claim is still held

    clock.now = T0 + TTL + timedelta(seconds=1)
    (record,) = [r for r in restarted.list_pending() if r.id == "req-0101"]
    assert record.state == RequestState.PENDING


def test_b6_03_retries_never_hold_two_leases_and_stop_at_the_limit() -> None:
    store = InMemoryRequestStore(demo_records())
    queue, clock = _queue(store=store)
    for attempt in range(3):  # max_attempts is 3 by default
        queue.claim("req-0101", f"agent-{attempt}")
        with pytest.raises(LeaseError):
            queue.claim("req-0101", "someone-else")  # one active lease at a time
        clock.now += TTL + timedelta(seconds=1)
        queue.list_pending()  # the sweep returns it to Pending once
        queue.list_pending()  # a second sweep does not create a second job

    with pytest.raises(LeaseError, match="Retry limit"):
        queue.claim("req-0101", "agent-x")
    assert store.get("req-0101").attempts == 3  # type: ignore[union-attr]


# --- T-B7-01, T-B7-02, T-B7-03: live events -------------------------------------------------------------------

LIFECYCLE_EVENTS = [
    "request.created",
    "agent.connected",
    "agent.lost",
    "request.claimed",
    "request.progress",
    "request.diff_submitted",
    "request.completed",
    "request.failed",
    "request.retry_queued",
    "lease.expired",
]


@pytest.mark.parametrize(
    "event_name",
    [
        pytest.param(
            name,
            marks=pytest.mark.xfail(strict=True, reason="No code emits request.completed; the cycle has no completion.")
            if name == "request.completed"
            else (),
        )
        for name in LIFECYCLE_EVENTS
    ],
)
def test_b7_01_every_lifecycle_event_has_an_emitter(event_name: str) -> None:
    # Vocabulary check: the platform emits each named event somewhere. The full cycle itself is replayed on PostgreSQL.
    app_dir = Path(__file__).resolve().parents[2] / "app"
    sources = "\n".join(path.read_text(encoding="utf-8") for path in app_dir.rglob("*.py"))
    assert f'"{event_name}"' in sources


def test_b7_02_last_event_id_is_a_non_negative_integer() -> None:
    assert parse_last_event_id(None) == 0
    assert parse_last_event_id("") == 0
    assert parse_last_event_id("42") == 42


@pytest.mark.parametrize("bad", ["-1", "abc", "1" * 19, "4.2"])
def test_b7_02_bad_last_event_id_is_refused(bad: str) -> None:
    with pytest.raises(HTTPException) as refused:
        parse_last_event_id(bad)
    assert refused.value.status_code == 400


def test_b7_03_event_naming_a_hidden_target_is_not_sent() -> None:
    visible = frozenset({"unified-uat"})
    assert event_visible(_named_target_keys("client-staging", {}), visible) is False
    assert event_visible(_named_target_keys("unified-uat", {"target": "client-staging"}), visible) is False


def test_b7_03_project_wide_and_visible_target_events_are_sent() -> None:
    visible = frozenset({"unified-uat"})
    assert event_visible(_named_target_keys(None, {}), visible) is True  # names no target: project-wide
    assert event_visible(_named_target_keys("unified-uat", {"target": "unified-uat"}), visible) is True
    assert event_visible(_named_target_keys("client-staging", {}), None) is True  # admin sees everything


# --- T-B8-01, T-B8-02, T-B8-03: audit ------------------------------------------------------------------------


def test_b8_01_each_change_writes_one_audit_row_in_the_same_transaction() -> None:
    conn = FakeConn(script=[target_row(), None])
    request_id, code, _ = _create(conn, "key-b8-01")
    audit_rows = conn.rows("audit_events")
    assert len(audit_rows) == 1
    assert audit_rows[0]["action"] == "request.create"
    assert audit_rows[0]["request_id"] == request_id
    assert audit_rows[0]["target_id"] == code
    assert len(conn.rows("requests")) == 1  # the change and its audit row share one connection


def test_b8_02_audit_keeps_only_allowlisted_short_values() -> None:
    cleaned = audit.clean_detail(
        {
            "permission": "read",
            "role": "viewer",
            "token": "sbe-secret-token-value",
            "lease_token": "lease-value",
            "patch": "diff --git a/x b/x",
            "plan": "terraform plan text",
            "count": 2,
            "reason": "x" * 300,
        }
    )
    assert set(cleaned) == {"permission", "role", "count", "reason"}
    assert len(cleaned["reason"]) == audit.MAX_TEXT
    assert "sbe-secret-token-value" not in str(cleaned)


def test_b8_02_secret_detail_never_reaches_the_audit_insert() -> None:
    conn = FakeConn()
    audit.record(
        conn,  # type: ignore[arg-type]
        project_id=PROJECT_ID,
        actor_type="user",
        actor_id="tester",
        action="request.create",
        outcome="allowed",
        detail={"origin": "dashboard", "token": "sbe-secret-token-value"},
    )
    (row,) = conn.rows("audit_events")
    assert row["detail"] == {"origin": "dashboard"}


def test_b8_03_denied_project_access_is_audited_with_the_requested_slug() -> None:
    conn = FakeConn(script=[PROJECT_ID, "viewer"])
    dependency = require_project("create_request")
    with pytest.raises(HTTPException) as refused:
        dependency(slug=PROJECT_SLUG, request=_request_for(conn), identity=IDENTITY)  # type: ignore[arg-type]
    assert refused.value.status_code == 403
    (row,) = conn.rows("audit_events")
    assert row["action"] == "access.denied"
    assert row["outcome"] == "denied"
    assert row["target_id"] == PROJECT_SLUG


def test_b8_03_denial_for_an_unknown_project_is_audited_too() -> None:
    conn = FakeConn(script=[None])
    dependency = require_project("read")
    with pytest.raises(HTTPException) as refused:
        dependency(slug="no-such-project", request=_request_for(conn), identity=IDENTITY)  # type: ignore[arg-type]
    assert refused.value.status_code == 404
    (row,) = conn.rows("audit_events")
    assert row["outcome"] == "denied"
    assert row["target_id"] == "no-such-project"
