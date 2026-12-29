"""Security regression tests: target-level authorization in the target list and in the live event stream (B.2, B.7).

Defects fixed (architect review, M1 and M2):
- GET /api/v1/projects/{slug}/targets listed restricted targets to any project member.
- The SSE stream sent events that name a restricted target (payload "target" key or a request on that target).

Rules under test:
- The list and the stream use the same rule as the other routes (visible_target_keys, built on visible_target_ids).
- A project member with no grant on a restricted target does not see it in the list, and the single-target route
  answers 404 for it, the same as the list omits it.
- The stream sends no event that names a restricted target, and the restricted target key is in no frame the member
  receives. Project-wide events are still sent.
- An admin, and a member with a grant on the restricted target, still see everything. Nothing allowed is removed.
- Identities are test-only users created in the test database. No credentials, no real AWS, no network.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.db.schema import platform_events
from app.routers.events_api import event_visible, fetch_events, stream_events
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_target_rbac import _client, _post


def _member_ctx(project: dict[str, Any], user: dict[str, Any], role: str) -> ProjectContext:
    """The context the route builds for this user (same fields as require_project returns)."""
    return ProjectContext(
        project_id=project["id"],
        slug=project["slug"],
        identity=Identity(user_id=user["id"], login=user["login"]),
        role=role,
    )


def _insert_event(engine: Engine, project_id: Any, event_type: str, payload: dict[str, Any]) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type=event_type,
                    actor_type="system",
                    actor_id="sec-test",
                    payload=payload,
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


def _scenario(engine: Engine, tmp_path: Path) -> dict[str, Any]:
    """A project with an admin, a requester with no target grant, a requester with a grant on the restricted target,
    one open target and one restricted target. Events are created for both targets."""
    project = make_project(engine)
    admin = make_user(engine, project, "admin")
    member = make_user(engine, project, "requester")
    grantee = make_user(engine, project, "requester")
    open_target = make_target(engine, project)
    restricted = make_target(engine, project, restricted_to=[(admin, "requester"), (grantee, "requester")])

    # Real request path on the restricted target: request.created and job.created name it through request_id.
    admin_client = _client(tmp_path, engine, admin["login"])
    restricted_post = _post(admin_client, project["slug"], restricted["key"], "sec-restricted-request")
    assert restricted_post.status_code == 201
    restricted_code = restricted_post.json()["code"]
    open_post = _post(admin_client, project["slug"], open_target["key"], "sec-open-request")
    assert open_post.status_code == 201
    open_code = open_post.json()["code"]

    # An inventory event that names the restricted target only through its payload "target" key.
    restricted_inventory = _insert_event(
        engine,
        project["id"],
        "inventory.updated",
        {
            "target": restricted["key"],
            "run_id": "00000000-0000-0000-0000-000000000001",
            "status": "succeeded",
            "item_count": 0,
        },
    )
    open_inventory = _insert_event(
        engine,
        project["id"],
        "inventory.updated",
        {
            "target": open_target["key"],
            "run_id": "00000000-0000-0000-0000-000000000002",
            "status": "succeeded",
            "item_count": 0,
        },
    )
    # A project-wide event: names no target and no request, so every project member may receive it.
    project_wide = _insert_event(engine, project["id"], "agent.connected", {"note": "sec-test"})

    events = fetch_events(engine, project["id"], 0, limit=500)
    restricted_ids = {
        event["id"]
        for event in events
        if event["request_id"] == restricted_code or event["payload"].get("target") == restricted["key"]
    }
    return {
        "project": project,
        "admin": admin,
        "member": member,
        "grantee": grantee,
        "open_target": open_target,
        "restricted": restricted,
        "restricted_code": restricted_code,
        "open_code": open_code,
        "restricted_inventory": restricted_inventory,
        "open_inventory": open_inventory,
        "project_wide": project_wide,
        "all_ids": [event["id"] for event in events],
        "restricted_ids": restricted_ids,
        "tmp_path": tmp_path,
    }


async def _frames(engine: Engine, ctx: ProjectContext) -> list[str]:
    return [
        frame async for frame in stream_events(engine, ctx, 0, poll_seconds=0.001, keepalive_seconds=60, max_polls=3)
    ]


def _event_frames(frames: list[str]) -> list[int]:
    return [int(frame.split("\n")[0][len("id: ") :]) for frame in frames if "\nevent: " in frame]


def _payloads(frames: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for frame in frames:
        for line in frame.split("\n"):
            if line.startswith("data: "):
                out.append(json.loads(line[len("data: ") :]))
    return out


# --- the shared rule, no database --------------------------------------------------------------


def test_sec_target_00_event_visibility_rule() -> None:
    # Admins (None) see every event. Otherwise every target the event names must be visible.
    assert event_visible(frozenset({"a", "b"}), None) is True
    assert event_visible(frozenset(), frozenset({"a"})) is True  # project-wide event
    assert event_visible(frozenset({"a"}), frozenset({"a", "b"})) is True
    assert event_visible(frozenset({"r"}), frozenset({"a"})) is False
    # An event that names one visible and one hidden target is hidden: nothing of the hidden target leaves.
    assert event_visible(frozenset({"a", "r"}), frozenset({"a"})) is False


# --- (a) the list and the single-target route agree --------------------------------------------


def test_sec_target_01_member_without_grant_does_not_list_restricted_target(app_engine: Engine, tmp_path: Path) -> None:
    s = _scenario(app_engine, tmp_path)
    slug = s["project"]["slug"]
    member = _client(tmp_path, app_engine, s["member"]["login"])

    listed = {item["key"] for item in member.get(f"/api/v1/projects/{slug}/targets").json()}
    assert s["open_target"]["key"] in listed
    assert s["restricted"]["key"] not in listed

    # The single-target route gives the same answer: 404 for the restricted target, 200 for the open one.
    for key, in_list in ((s["open_target"]["key"], True), (s["restricted"]["key"], False)):
        status = member.get(f"/api/v1/projects/{slug}/targets/{key}/vpcs").status_code
        assert (status != 404) is in_list, (key, status)
    assert member.get(f"/api/v1/projects/{slug}/targets/{s['restricted']['key']}/vpcs").status_code == 404


# --- (b) the stream does not carry restricted events, and no restricted key -------------------


def test_sec_target_02_stream_sends_no_restricted_event_and_no_restricted_key(
    app_engine: Engine, tmp_path: Path
) -> None:
    s = _scenario(app_engine, tmp_path)
    ctx = _member_ctx(s["project"], s["member"], "requester")
    frames = asyncio.run(_frames(app_engine, ctx))
    text = "".join(frames)

    sent = set(_event_frames(frames))
    assert sent.isdisjoint(s["restricted_ids"])
    assert s["restricted"]["key"] not in text
    assert s["restricted_code"] not in text

    # The member still receives the allowed events, including the project-wide one.
    assert s["open_inventory"] in sent
    assert s["project_wide"] in sent
    assert s["open_code"] in text

    # Every target key in every frame the member receives is one the member may read.
    for payload in _payloads(frames):
        assert payload.get("target") != s["restricted"]["key"]


def test_sec_target_03_allowed_events_keep_their_order_and_ids(app_engine: Engine, tmp_path: Path) -> None:
    s = _scenario(app_engine, tmp_path)
    ctx = _member_ctx(s["project"], s["member"], "requester")
    sent = _event_frames(asyncio.run(_frames(app_engine, ctx)))

    # The member's stream is exactly the allowed subsequence of the project's events, in id order.
    expected = [i for i in s["all_ids"] if i not in s["restricted_ids"]]
    assert sent == expected
    assert sent == sorted(sent)


# --- (c) admin and a permitted member still see everything ------------------------------------


def test_sec_target_04_admin_sees_every_event_and_key(app_engine: Engine, tmp_path: Path) -> None:
    s = _scenario(app_engine, tmp_path)
    ctx = _member_ctx(s["project"], s["admin"], "admin")
    frames = asyncio.run(_frames(app_engine, ctx))
    text = "".join(frames)

    assert _event_frames(frames) == s["all_ids"]
    assert s["restricted"]["key"] in text
    assert s["restricted_code"] in text


def test_sec_target_05_member_with_target_grant_sees_restricted_events(app_engine: Engine, tmp_path: Path) -> None:
    s = _scenario(app_engine, tmp_path)
    ctx = _member_ctx(s["project"], s["grantee"], "requester")
    frames = asyncio.run(_frames(app_engine, ctx))

    assert _event_frames(frames) == s["all_ids"]
    assert s["restricted"]["key"] in "".join(frames)


def test_sec_target_06_grantee_list_includes_restricted_target(app_engine: Engine, tmp_path: Path) -> None:
    s = _scenario(app_engine, tmp_path)
    slug = s["project"]["slug"]
    grantee = _client(tmp_path, app_engine, s["grantee"]["login"])
    listed = {item["key"] for item in grantee.get(f"/api/v1/projects/{slug}/targets").json()}
    assert {s["open_target"]["key"], s["restricted"]["key"]} <= listed

    admin = _client(tmp_path, app_engine, s["admin"]["login"])
    admin_listed = {item["key"] for item in admin.get(f"/api/v1/projects/{slug}/targets").json()}
    assert {s["open_target"]["key"], s["restricted"]["key"]} <= admin_listed


def test_sec_target_07_open_target_list_is_unchanged_for_plain_member(app_engine: Engine, tmp_path: Path) -> None:
    project = make_project(app_engine)
    make_user(app_engine, project, "admin")
    member = make_user(app_engine, project, "viewer")
    first = make_target(app_engine, project)
    second = make_target(app_engine, project)
    client = _client(tmp_path, app_engine, member["login"])
    listed = {item["key"] for item in client.get(f"/api/v1/projects/{project['slug']}/targets").json()}
    assert listed == {first["key"], second["key"]}
