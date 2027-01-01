"""GAP-20: tenant and project isolation as the restricted runtime role, on real PostgreSQL 16.

Owner of the gap: D2 (B02, B06, C03). Release-blocking if any foreign content leaks.

Model used here. The schema has no tenant table, so a tenant is the set of projects one organisation administers:
- Tenant X: two projects PX1 and PX2. AX administers both ("two projects in one tenant"). MX1 is a requester on PX1
  only, M0 is a requester on PX1 with no grant on its restricted target, MX2 is a requester on PX2 only.
- Tenant Y: one project PY. AY administers it and MY is a requester on it.

Each project has one open target and one restricted target. Every test checks the response body as well as the status,
and uses a positive control so an empty result cannot pass by accident.

The runtime role is the one TEST_APP_DATABASE_URL names (sbe_app in the Compose test run). The test asserts that it is
neither a superuser, nor a role with RLS bypass, nor the owner of the tables.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, insert, select, text
from sqlalchemy.exc import IntegrityError

from app.auth.identity import Identity
from app.auth.rbac import ProjectContext
from app.db.schema import platform_events, project_memberships
from app.routers.events_api import fetch_events, stream_events
from tests.db.helpers import uid
from tests.db.stage_b_support import make_project, make_target, make_user
from tests.db.test_target_rbac import _client, _post


# --- helpers --------------------------------------------------------------------------------------------------


def _ctx(project: dict[str, Any], user: dict[str, Any], role: str = "requester") -> ProjectContext:
    return ProjectContext(
        project_id=project["id"],
        slug=project["slug"],
        identity=Identity(user_id=user["id"], login=user["login"]),
        role=role,
    )


def _add_membership(engine: Engine, project: dict[str, Any], user: dict[str, Any], role: str) -> None:
    with engine.begin() as conn:
        conn.execute(insert(project_memberships).values(project_id=project["id"], user_id=user["id"], role=role))


def _insert_event(engine: Engine, project_id: uuid.UUID, event_type: str, payload: dict[str, Any]) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(platform_events)
                .values(
                    project_id=project_id,
                    event_type=event_type,
                    actor_type="system",
                    actor_id="gap20-test",
                    payload=payload,
                )
                .returning(platform_events.c.id)
            ).scalar_one()
        )


def _event_ids(frames: list[str]) -> list[int]:
    return [int(frame.split("\n")[0][len("id: ") :]) for frame in frames if "\nevent: " in frame]


def _text(frames: list[str]) -> str:
    return "".join(frames)


async def _collect(engine: Engine, ctx: ProjectContext, after_id: int = 0, max_polls: int = 3) -> list[str]:
    return [
        frame
        async for frame in stream_events(
            engine, ctx, after_id, poll_seconds=0.001, keepalive_seconds=60, max_polls=max_polls
        )
    ]


def _body_text(response: Any) -> str:
    return response.text


def _assert_denied(response: Any, *, forbidden: list[str]) -> None:
    """A foreign resource is refused (404, or 403 for a route that reports the missing permission) and the body names
    none of the forbidden values: no slug, name, code, key or count of the other project."""
    assert response.status_code in (403, 404), response.status_code
    body = _body_text(response)
    for value in forbidden:
        assert value not in body, f"foreign value leaked in a {response.status_code} body"


@pytest.fixture()
def world(app_engine: Engine, tmp_path: Path) -> dict[str, Any]:
    """Two tenants, three projects. Requests and events exist on the open and the restricted target of each project."""
    px1 = make_project(app_engine)
    px2 = make_project(app_engine)
    py = make_project(app_engine)

    ax = make_user(app_engine, px1, "admin")
    _add_membership(app_engine, px2, ax, "admin")  # one administrator of two projects in tenant X
    mx1 = make_user(app_engine, px1, "requester")
    m0 = make_user(app_engine, px1, "requester")  # on PX1, but no grant on the restricted target
    grantee = make_user(app_engine, px1, "requester")  # on PX1 with a grant on the restricted target
    mx2 = make_user(app_engine, px2, "requester")
    ay = make_user(app_engine, py, "admin")
    my = make_user(app_engine, py, "requester")

    tx1o = make_target(app_engine, px1)
    tx1r = make_target(app_engine, px1, restricted_to=[(ax, "requester"), (grantee, "requester")])
    tx2o = make_target(app_engine, px2)
    tyo = make_target(app_engine, py)

    ax_client = _client(tmp_path, app_engine, ax["login"])
    code_px1_open = _post(ax_client, px1["slug"], tx1o["key"], "g20-px1-open", "g20 open px1").json()["code"]
    code_px1_restricted = _post(ax_client, px1["slug"], tx1r["key"], "g20-px1-r", "g20 restricted px1").json()["code"]
    code_px2_open = _post(ax_client, px2["slug"], tx2o["key"], "g20-px2-open", "g20 open px2").json()["code"]

    # Payload values that a foreign reader must never see.
    secret_px1 = f"g20-secret-px1-{uid()}"
    secret_restricted = f"g20-secret-restricted-{uid()}"
    _insert_event(app_engine, px1["id"], "agent.connected", {"note": secret_px1})
    _insert_event(
        app_engine,
        px1["id"],
        "inventory.updated",
        {"target": tx1r["key"], "run_id": str(uuid.uuid4()), "status": "succeeded", "item_count": 0, "note": secret_restricted},
    )
    _insert_event(app_engine, px2["id"], "agent.connected", {"note": f"g20-secret-px2-{uid()}"})
    _insert_event(app_engine, py["id"], "agent.connected", {"note": f"g20-secret-py-{uid()}"})

    return {
        "px1": px1,
        "px2": px2,
        "py": py,
        "ax": ax,
        "mx1": mx1,
        "m0": m0,
        "grantee": grantee,
        "mx2": mx2,
        "ay": ay,
        "my": my,
        "tx1o": tx1o,
        "tx1r": tx1r,
        "tx2o": tx2o,
        "tyo": tyo,
        "code_px1_open": code_px1_open,
        "code_px1_restricted": code_px1_restricted,
        "code_px2_open": code_px2_open,
        "secret_px1": secret_px1,
        "secret_restricted": secret_restricted,
        "tmp_path": tmp_path,
    }


# --- the restricted runtime role ----------------------------------------------------------------------------


def test_g20_00_the_test_connects_as_a_restricted_runtime_role(app_engine: Engine) -> None:
    with app_engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT current_user, "
                "(SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS is_super, "
                "(SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user) AS bypass_rls, "
                "(SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = 'platform_events') AS owner"
            )
        ).one()
    assert row.is_super is False
    assert row.bypass_rls is False
    assert row.owner != row.current_user, "the runtime role must not own the tables"


# --- list, detail and direct URL ------------------------------------------------------------------------------


def test_g20_01_project_list_shows_only_the_callers_projects(world: dict[str, Any], app_engine: Engine) -> None:
    ay = _client(world["tmp_path"], app_engine, world["ay"]["login"])
    listed = {item["slug"] for item in ay.get("/api/v1/projects").json()}
    assert world["py"]["slug"] in listed  # positive control
    assert world["px1"]["slug"] not in listed and world["px2"]["slug"] not in listed

    ax = _client(world["tmp_path"], app_engine, world["ax"]["login"])
    ax_listed = {item["slug"] for item in ax.get("/api/v1/projects").json()}
    assert {world["px1"]["slug"], world["px2"]["slug"]} <= ax_listed  # tenant admin sees both of tenant X
    assert world["py"]["slug"] not in ax_listed


def test_g20_02_project_detail_and_direct_url_deny_the_other_tenant(world: dict[str, Any], app_engine: Engine) -> None:
    ay = _client(world["tmp_path"], app_engine, world["ay"]["login"])
    slug = world["px1"]["slug"]
    forbidden = [slug, world["code_px1_open"], world["tx1o"]["key"], world["secret_px1"]]

    _assert_denied(ay.get(f"/api/v1/projects/{slug}"), forbidden=forbidden)
    _assert_denied(ay.get(f"/api/v1/projects/{slug}/targets"), forbidden=forbidden)
    _assert_denied(ay.get(f"/api/v1/projects/{slug}/requests/{world['code_px1_open']}"), forbidden=forbidden)
    _assert_denied(ay.get(f"/api/v1/projects/{slug}/requests/{world['code_px1_restricted']}"), forbidden=forbidden)

    ax = _client(world["tmp_path"], app_engine, world["ax"]["login"])
    positive = ax.get(f"/api/v1/projects/{slug}/requests/{world['code_px1_open']}")
    assert positive.status_code == 200 and world["code_px1_open"] in positive.text  # positive control


def test_g20_03_wrong_project_within_tenant_is_denied(world: dict[str, Any], app_engine: Engine) -> None:
    """MX2 is a requester on PX2 only. PX1 is in the same tenant as PX2 but MX2 has no membership there."""
    mx2 = _client(world["tmp_path"], app_engine, world["mx2"]["login"])
    forbidden = [world["px1"]["slug"], world["code_px1_open"], world["tx1o"]["key"], world["secret_px1"]]
    _assert_denied(mx2.get(f"/api/v1/projects/{world['px1']['slug']}"), forbidden=forbidden)
    _assert_denied(mx2.get(f"/api/v1/projects/{world['px1']['slug']}/targets"), forbidden=forbidden)
    _assert_denied(
        mx2.get(f"/api/v1/projects/{world['px1']['slug']}/requests/{world['code_px1_open']}"), forbidden=forbidden
    )
    own = mx2.get(f"/api/v1/projects/{world['px2']['slug']}/targets")
    assert own.status_code == 200 and world["tx2o"]["key"] in own.text  # positive control on its own project


def test_g20_04_restricted_target_is_denied_to_a_member_without_grant(world: dict[str, Any], app_engine: Engine) -> None:
    m0 = _client(world["tmp_path"], app_engine, world["m0"]["login"])
    slug = world["px1"]["slug"]
    targets = m0.get(f"/api/v1/projects/{slug}/targets")
    assert targets.status_code == 200
    assert world["tx1o"]["key"] in targets.text  # positive control: open target visible
    assert world["tx1r"]["key"] not in targets.text
    forbidden = [world["code_px1_restricted"], world["tx1r"]["key"], world["secret_restricted"]]
    _assert_denied(m0.get(f"/api/v1/projects/{slug}/requests/{world['code_px1_restricted']}"), forbidden=forbidden)

    grantee = _client(world["tmp_path"], app_engine, world["grantee"]["login"])
    granted = grantee.get(f"/api/v1/projects/{slug}/requests/{world['code_px1_restricted']}")
    assert granted.status_code == 200 and world["code_px1_restricted"] in granted.text  # positive control


# --- stream and replay ---------------------------------------------------------------------------------------


def test_g20_05_stream_and_replay_send_nothing_to_a_wrong_tenant(world: dict[str, Any], app_engine: Engine) -> None:
    # AY (tenant Y) opens PX1's stream context. The poll re-checks membership and sends nothing.
    foreign = _ctx(world["px1"], world["ay"], role="admin")
    for after in (0, 1):
        frames = asyncio.run(_collect(app_engine, foreign, after_id=after))
        text_out = _text(frames)
        assert _event_ids(frames) == []
        for value in (world["secret_px1"], world["secret_restricted"], world["px1"]["slug"]):
            assert value not in text_out


def test_g20_06_stream_and_replay_send_nothing_to_a_wrong_project(world: dict[str, Any], app_engine: Engine) -> None:
    foreign = _ctx(world["px1"], world["mx2"], role="requester")
    frames = asyncio.run(_collect(app_engine, foreign, after_id=0))
    assert _event_ids(frames) == []
    assert world["secret_px1"] not in _text(frames)

    allowed = _ctx(world["px1"], world["mx1"], role="requester")
    own = asyncio.run(_collect(app_engine, allowed, after_id=0))
    assert world["secret_px1"] in _text(own)  # positive control


def test_g20_07_restricted_target_events_never_reach_a_member_without_grant(
    world: dict[str, Any], app_engine: Engine
) -> None:
    m0 = _ctx(world["px1"], world["m0"], role="requester")
    frames = asyncio.run(_collect(app_engine, m0, after_id=0))
    text_out = _text(frames)
    assert world["secret_restricted"] not in text_out
    assert world["tx1r"]["key"] not in text_out
    assert world["secret_px1"] in text_out  # the project-wide event still arrives

    grantee = _ctx(world["px1"], world["grantee"], role="requester")
    granted = asyncio.run(_collect(app_engine, grantee, after_id=0))
    assert world["secret_restricted"] in _text(granted)  # positive control


def test_g20_08_revoked_role_with_an_open_stream_stops_and_a_saved_cursor_cannot_recover(
    world: dict[str, Any], app_engine: Engine
) -> None:
    ax = _client(world["tmp_path"], app_engine, world["ax"]["login"])
    px1 = world["px1"]
    member = world["mx1"]
    ctx = _ctx(px1, member, role="requester")

    async def open_then_revoke() -> tuple[list[str], int]:
        frames: list[str] = []
        saved = 0
        revoked = False
        async for frame in stream_events(app_engine, ctx, 0, poll_seconds=0.001, keepalive_seconds=60, max_polls=6):
            frames.append(frame)
            ids = _event_ids([frame])
            if ids and not revoked:
                saved = ids[-1]
                # Revoke the membership through the API while the stream is open.
                removed = ax.delete(f"/api/v1/projects/{px1['slug']}/members/{member['login']}")
                assert removed.status_code == 204, removed.status_code
                revoked = True
                # An event created after the revocation.
                _insert_event(app_engine, px1["id"], "agent.connected", {"note": "g20-after-revoke"})
        assert revoked, "the open stream sent no event to revoke after"
        return frames, saved

    frames, saved = asyncio.run(open_then_revoke())
    assert world["secret_px1"] in _text(frames)  # positive control: the stream worked before the revocation
    assert "g20-after-revoke" not in _text(frames)

    # Reconnect with the saved cursor: the role is gone, so nothing is replayed, not even the pre-revocation tail.
    reconnect = asyncio.run(_collect(app_engine, ctx, after_id=saved))
    assert _event_ids(reconnect) == []
    assert "g20-after-revoke" not in _text(reconnect)

    mx1 = _client(world["tmp_path"], app_engine, member["login"])
    _assert_denied(mx1.get(f"/api/v1/projects/{px1['slug']}/targets"), forbidden=[px1["slug"], world["tx1o"]["key"]])


# --- connection reuse and rolled-back events -------------------------------------------------------------------


def test_g20_09_a_failed_transaction_leaves_no_context_on_the_reused_connection(
    world: dict[str, Any], app_engine: Engine
) -> None:
    before = _event_ids(asyncio.run(_collect(app_engine, _ctx(world["px1"], world["mx1"]), after_id=0)))
    # A failing transaction on the pool: an event for a project that does not exist breaks the foreign key.
    with pytest.raises(IntegrityError):
        with app_engine.begin() as conn:
            conn.execute(
                insert(platform_events).values(
                    project_id=uuid.uuid4(), event_type="agent.connected", actor_type="system", payload={"note": "x"}
                )
            )
    # The next checkouts reuse pooled connections. Neither carries an authorization setting, and the reads match.
    with app_engine.connect() as conn:
        leftover = conn.execute(select(func.current_setting("sbe.user_id", True))).scalar()
    assert leftover in (None, "")
    after = _event_ids(asyncio.run(_collect(app_engine, _ctx(world["px1"], world["mx1"]), after_id=0)))
    assert after == before
    foreign = asyncio.run(_collect(app_engine, _ctx(world["px1"], world["ay"], role="admin"), after_id=0))
    assert _event_ids(foreign) == []


def test_g20_10_a_rolled_back_event_is_never_visible(world: dict[str, Any], app_engine: Engine) -> None:
    marker = f"g20-rolled-back-{uid()}"
    with app_engine.connect() as conn:
        trans = conn.begin()
        conn.execute(
            insert(platform_events).values(
                project_id=world["px1"]["id"],
                event_type="agent.connected",
                actor_type="system",
                actor_id="gap20-test",
                payload={"note": marker},
            )
        )
        trans.rollback()

    assert all(marker not in json.dumps(event) for event in fetch_events(app_engine, world["px1"]["id"], 0, limit=500))
    frames = asyncio.run(_collect(app_engine, _ctx(world["px1"], world["mx1"]), after_id=0))
    assert marker not in _text(frames)
    assert world["secret_px1"] in _text(frames)  # positive control


