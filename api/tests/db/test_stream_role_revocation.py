"""Live stream role revocation on real PostgreSQL 16 (B.2, B.7).

The event stream used to keep the ProjectContext it was opened with. A member whose membership was removed, a project
admin demoted to member, or a project that was archived kept receiving events until the client disconnected.

Rules under test:
- Every poll reads the caller's current membership and the project's status in the same REPEATABLE READ snapshot as
  the events (fetch_events_snapshot).
- Target visibility on a poll is built from the fresh role, never from the role the stream was opened with.
- When the caller may no longer read the project, the stream sends nothing from that poll and ends. The browser's
  EventSource reconnect then gets the normal 404/403 from require_project.
- Allowed callers see the same frames as before: id order, the same replay, keep-alive comments on idle polls.

Changes happen between polls. A test hook runs right after the snapshot of a chosen poll, so the next poll is the first
one that sees the change. Admin-side changes (membership, project status) are made with the owner role, because the
runtime role has no DELETE on project_memberships. Identities are test-only users. No credentials, no real AWS.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from sqlalchemy import Engine, delete, insert, update

from app.auth import rbac
from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.db.schema import platform_events, project_memberships, projects
from app.routers import events_api
from app.routers.events_api import PollSnapshot, fetch_events_snapshot, stream_events
from tests.db.helpers import new_request
from tests.db.stage_b_support import make_project, make_target, make_user


def _ctx(project: dict[str, Any], user: dict[str, Any], role: str) -> ProjectContext:
    return ProjectContext(
        project_id=project["id"],
        slug=project["slug"],
        identity=Identity(user_id=user["id"], login=user["login"]),
        role=role,
    )


def _event(engine: Engine, project_id: Any, event_type: str, payload: dict[str, Any], request_id: Any = None) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type=event_type,
                    request_id=request_id,
                    actor_type="system",
                    actor_id="rev-test",
                    payload=payload,
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


def _event_ids(frames: list[str]) -> list[int]:
    return [int(frame.split("\n")[0][len("id: ") :]) for frame in frames if "\nevent: " in frame]


def _payloads(frames: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for frame in frames:
        for line in frame.split("\n"):
            if line.startswith("data: "):
                out.append(json.loads(line[len("data: ") :]))
    return out


class _Polls:
    """Stands in for fetch_events_snapshot. It runs the real read, records the snapshot, then runs the hook for that
    poll number, so a change made by the hook is seen first by the next poll."""

    def __init__(self, hooks: dict[int, Callable[[], None]] | None = None) -> None:
        self.real = fetch_events_snapshot
        self.hooks = hooks or {}
        self.snapshots: list[PollSnapshot] = []

    def __call__(self, engine: Engine, ctx: ProjectContext, after_id: int, limit: int = 100) -> PollSnapshot:
        snapshot = self.real(engine, ctx, after_id, limit)
        self.snapshots.append(snapshot)
        hook = self.hooks.get(len(self.snapshots))
        if hook is not None:
            hook()
        return snapshot


def _run(
    monkeypatch: pytest.MonkeyPatch,
    engine: Engine,
    ctx: ProjectContext,
    *,
    max_polls: int,
    hooks: dict[int, Callable[[], None]] | None = None,
    keepalive_seconds: float = 60,
    after_id: int = 0,
) -> tuple[list[str], _Polls]:
    polls = _Polls(hooks)
    monkeypatch.setattr(events_api, "fetch_events_snapshot", polls)

    async def collect() -> list[str]:
        stream: AsyncIterator[str] = stream_events(
            engine,
            ctx,
            after_id,
            poll_seconds=0.001,
            keepalive_seconds=keepalive_seconds,
            max_polls=max_polls,
        )
        return [frame async for frame in stream]

    return asyncio.run(collect()), polls


def _demote(owner: Engine, project: dict[str, Any], user: dict[str, Any], role: str) -> None:
    with owner.begin() as conn:
        conn.execute(
            update(project_memberships)
            .where(
                project_memberships.c.project_id == project["id"],
                project_memberships.c.user_id == user["id"],
            )
            .values(role=role)
        )


def _remove_membership(owner: Engine, project: dict[str, Any], user: dict[str, Any]) -> None:
    with owner.begin() as conn:
        conn.execute(
            delete(project_memberships).where(
                project_memberships.c.project_id == project["id"],
                project_memberships.c.user_id == user["id"],
            )
        )


def _archive(owner: Engine, project: dict[str, Any]) -> None:
    with owner.begin() as conn:
        conn.execute(update(projects).where(projects.c.id == project["id"]).values(status="archived"))


# --- the snapshot reads the fresh role, in the same read as the events -------------------------


def test_rev_01_snapshot_reads_the_current_role_not_the_role_the_context_holds(
    app_engine: Engine, owner_engine: Engine
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    restricted = make_target(
        app_engine, project, restricted_to=[(make_user(app_engine, project, "requester"), "requester")]
    )
    admin_ctx = _ctx(project, admin, "admin")

    before = fetch_events_snapshot(app_engine, admin_ctx, 0)
    assert before.allowed is True
    assert before.role == "admin"
    assert before.visible is None  # an admin sees every target

    _demote(owner_engine, project, admin, "viewer")
    after = fetch_events_snapshot(app_engine, admin_ctx, 0)  # the context still says admin
    assert after.allowed is True
    assert after.role == "viewer"
    assert after.visible is not None
    assert restricted["key"] not in after.visible


def test_rev_02_snapshot_denies_a_caller_with_no_membership_or_an_archived_project(
    app_engine: Engine, owner_engine: Engine
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    outsider = make_user(app_engine)
    member_ctx = _ctx(project, member, "viewer")

    assert fetch_events_snapshot(app_engine, _ctx(project, outsider, "viewer"), 0).allowed is False
    assert fetch_events_snapshot(app_engine, member_ctx, 0).allowed is True

    _archive(owner_engine, project)
    archived = fetch_events_snapshot(app_engine, member_ctx, 0)
    assert archived.allowed is False
    assert archived.events == []
    assert archived.visible is None


# --- (1) a member who loses the membership mid-stream -----------------------------------------


def test_rev_03_member_who_loses_membership_gets_nothing_after_the_revocation_poll(
    app_engine: Engine, owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    target = make_target(app_engine, project)
    ctx = _ctx(project, member, "viewer")
    before = _event(app_engine, project["id"], "inventory.updated", {"target": target["key"], "status": "ok"})

    def revoke_then_emit() -> None:
        _remove_membership(owner_engine, project, member)
        _event(app_engine, project["id"], "inventory.updated", {"target": target["key"], "status": "after"})

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=6, hooks={1: revoke_then_emit})

    assert _event_ids(frames) == [before]
    assert all(frame.startswith("id: ") for frame in frames)
    # The generator ended on the revocation poll: two snapshots, not the six allowed.
    assert len(polls.snapshots) == 2
    assert polls.snapshots[1].allowed is False
    assert all(payload.get("status") != "after" for payload in _payloads(frames))


# --- (2) an admin demoted to member mid-stream -------------------------------------------------


def test_rev_04_demoted_admin_loses_restricted_events_on_the_next_poll(
    app_engine: Engine, owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    grantee = make_user(app_engine, project, "requester")
    open_target = make_target(app_engine, project)
    restricted = make_target(app_engine, project, restricted_to=[(grantee, "requester")])
    ctx = _ctx(project, admin, "admin")

    with app_engine.begin() as conn:
        restricted_request = new_request(conn, project["id"], restricted["id"], user_id=admin["id"])
    # Before the demotion, as admin: a restricted event (by payload and by request), an open event, a project event.
    restricted_before = _event(
        app_engine, project["id"], "inventory.updated", {"target": restricted["key"], "status": "pre-restricted"}
    )
    request_before = _event(app_engine, project["id"], "request.created", {"state": "Pending"}, restricted_request)
    open_before = _event(
        app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "pre"}
    )
    project_wide = _event(app_engine, project["id"], "agent.connected", {"note": "rev-test"})
    last_before_demotion = project_wide

    def demote_then_emit() -> None:
        _demote(owner_engine, project, admin, "viewer")
        _event(
            app_engine, project["id"], "inventory.updated", {"target": restricted["key"], "status": "post-restricted"}
        )
        _event(app_engine, project["id"], "request.created", {"state": "Pending"}, restricted_request)
        open_after = _event(
            app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "post"}
        )
        hook_state["open_after"] = open_after

    hook_state: dict[str, int] = {}
    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=4, hooks={1: demote_then_emit})

    # The admin saw every event before the demotion (poll 1).
    before = [event_id for event_id in _event_ids(frames) if event_id <= last_before_demotion]
    assert before == [restricted_before, request_before, open_before, project_wide]
    assert polls.snapshots[0].role == "admin"

    # After the demotion the stream carries only the open event. Every id after the pre-demotion ones was inserted
    # after the demotion poll, so those frames are exactly the frames of the later polls.
    after_ids = [event_id for event_id in _event_ids(frames) if event_id > last_before_demotion]
    assert after_ids == [hook_state["open_after"]]
    later_frames = [frame for frame in frames if int(frame.split("\n")[0][len("id: ") :]) > last_before_demotion]
    assert all("post-restricted" not in frame for frame in later_frames)
    assert all(restricted["key"] not in frame for frame in later_frames)
    assert polls.snapshots[1].role == "viewer"
    assert polls.snapshots[1].visible is not None
    assert restricted["key"] not in polls.snapshots[1].visible
    assert open_target["key"] in polls.snapshots[1].visible


def test_rev_05_demoted_admin_sends_no_restricted_key_after_the_demotion(
    app_engine: Engine, owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    admin = make_user(app_engine, project, "admin")
    grantee = make_user(app_engine, project, "requester")
    restricted = make_target(app_engine, project, restricted_to=[(grantee, "requester")])
    ctx = _ctx(project, admin, "admin")
    _event(app_engine, project["id"], "agent.connected", {"note": "pre"})

    def demote_then_emit() -> None:
        _demote(owner_engine, project, admin, "requester")
        _event(app_engine, project["id"], "inventory.updated", {"target": restricted["key"], "status": "hidden"})

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=3, hooks={1: demote_then_emit})

    assert len(_event_ids(frames)) == 1  # only the pre-demotion event
    assert restricted["key"] not in "".join(frames)
    assert all(payload.get("status") != "hidden" for payload in _payloads(frames))
    assert polls.snapshots[1].role == "requester"


# --- (3) a project archived mid-stream ---------------------------------------------------------


def test_rev_06_archived_project_ends_the_stream_with_no_event_from_that_poll(
    app_engine: Engine, owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    ctx = _ctx(project, member, "viewer")
    first = _event(app_engine, project["id"], "agent.connected", {"note": "before-archive"})

    def archive_then_emit() -> None:
        _archive(owner_engine, project)
        _event(app_engine, project["id"], "agent.connected", {"note": "after-archive"})

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=5, hooks={1: archive_then_emit})

    assert _event_ids(frames) == [first]
    assert all(payload.get("note") != "after-archive" for payload in _payloads(frames))
    assert len(polls.snapshots) == 2
    assert polls.snapshots[1].allowed is False


def test_rev_07_a_role_without_read_ends_the_stream(app_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    ctx = _ctx(project, member, "viewer")
    _event(app_engine, project["id"], "agent.connected", {"note": "seen"})

    # The role still exists, but the read permission no longer includes it. The dict is restored by monkeypatch.
    monkeypatch.setitem(rbac.PERMISSIONS, "read", frozenset({"admin"}))
    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=4)

    assert frames == []
    assert len(polls.snapshots) == 1
    assert polls.snapshots[0].allowed is False


# --- allowed callers are unchanged ------------------------------------------------------------


def test_rev_08_still_allowed_member_keeps_receiving_allowed_events_in_id_order(
    app_engine: Engine, owner_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    open_target = make_target(app_engine, project)
    restricted = make_target(
        app_engine, project, restricted_to=[(make_user(app_engine, project, "requester"), "requester")]
    )
    ctx = _ctx(project, member, "viewer")
    first = _event(app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "a"})
    later: dict[str, int] = {}

    def emit_mixed() -> None:
        later["open"] = _event(
            app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "b"}
        )
        later["project"] = _event(app_engine, project["id"], "agent.connected", {"note": "c"})
        _event(app_engine, project["id"], "inventory.updated", {"target": restricted["key"], "status": "hidden"})
        later["open_last"] = _event(
            app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "d"}
        )

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=4, hooks={1: emit_mixed})

    assert _event_ids(frames) == [first, later["open"], later["project"], later["open_last"]]
    assert _event_ids(frames) == sorted(_event_ids(frames))
    # No early end: every poll ran, and every poll saw the member as allowed.
    assert len(polls.snapshots) == 4
    assert all(snapshot.allowed for snapshot in polls.snapshots)
    assert all(snapshot.role == "viewer" for snapshot in polls.snapshots)


def test_rev_09_a_poll_with_no_change_behaves_as_before(app_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    open_target = make_target(app_engine, project)
    ctx = _ctx(project, member, "viewer")
    only = _event(app_engine, project["id"], "inventory.updated", {"target": open_target["key"], "status": "x"})

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=3, keepalive_seconds=0.001)

    # One event frame, then keep-alive comments on the idle polls. The stream runs all three polls.
    assert frames[0].startswith(f"id: {only}\nevent: inventory.updated\n")
    assert frames[1:] == [": keep-alive\n\n", ": keep-alive\n\n"]
    assert len(polls.snapshots) == 3
    for snapshot in polls.snapshots:
        assert snapshot.allowed is True
        assert snapshot.role == "viewer"
        assert snapshot.visible == frozenset({open_target["key"]})


def test_rev_10_replay_after_a_cursor_is_unchanged_for_an_allowed_member(
    app_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, "viewer")
    ctx = _ctx(project, member, "viewer")
    first = _event(app_engine, project["id"], "agent.connected", {"note": "one"})
    second = _event(app_engine, project["id"], "agent.connected", {"note": "two"})

    frames, _polls = _run(monkeypatch, app_engine, ctx, max_polls=2, after_id=first)

    assert _event_ids(frames) == [second]


@pytest.mark.parametrize("role", ["viewer", "requester", "auditor"])
def test_rev_11_every_read_role_keeps_streaming(app_engine: Engine, monkeypatch: pytest.MonkeyPatch, role: str) -> None:
    project = make_project(app_engine)
    member = make_user(app_engine, project, role)
    ctx = _ctx(project, member, role)
    only = _event(app_engine, project["id"], "agent.connected", {"note": role})

    frames, polls = _run(monkeypatch, app_engine, ctx, max_polls=2)

    assert _event_ids(frames) == [only]
    assert len(polls.snapshots) == 2
    assert polls.snapshots[1].allowed is True
