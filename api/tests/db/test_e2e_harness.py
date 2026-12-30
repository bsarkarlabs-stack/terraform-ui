"""The acceptance harness itself (TEST-ONLY, C02): the simulated agent's `create` and `fail` commands, and the inventory
fixture.

`create` and `fail` run against the real app on a real uvicorn server and real PostgreSQL 16: HTTP enrollment, the MCP
endpoint with its bearer token and session header, then the product tools. The agent is simulated; it is not Cursor.
The proj-demo part of the fixture is applied to a fresh project instead of proj-demo, so no other test sees its rows.
The proj-modify part uses the real slug, after the test database has the three e2e identities.
"""

from __future__ import annotations

import io
import json
import socket
import threading
import time
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from sqlalchemy import Engine, insert, select

from app.config import AppSettings
from app.db.inventory import discovery_runs, inventory_items
from app.db.schema import (
    aws_accounts,
    project_memberships,
    projects,
    repository_connections,
    requests,
    stacks,
    targets,
    users,
)
from app.main import create_app
from app.services.inventory import ModifyReferenceError, read_inventory_for_agent, resolve_modify_item
from app.settings import McpSettings
from tests.db.helpers import insert_user, uid
from tests.db.stage_b_support import make_project, make_source_repo, make_user
from tests.e2e import client, simulated_agent
from tests.e2e.stack import INVENTORY_SQL

TOKEN = "harness-token-not-a-secret-0123456789"  # noqa: S105 - test fixture, not a real token
TARGET = "unified-uat"  # the target the fixture and the simulated agent use


def _project(engine: Engine) -> dict[str, Any]:
    project = make_project(engine)
    with engine.begin() as conn:
        project["target_id"] = conn.execute(
            insert(targets)
            .values(
                project_id=project["id"], key=TARGET, label="Harness", environment="uat", region_label="mock-region"
            )
            .returning(targets.c.id)
        ).scalar_one()
    return project


# --- the create command ------------------------------------------------------------------------


@pytest.fixture
def live(app_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The real app on a loopback port, and the simulated agent pointed at it."""
    monkeypatch.setenv("APP_ENV", "local")
    project = _project(app_engine)
    login = make_user(app_engine, project, "admin")["login"]
    mcp = McpSettings(
        token=TOKEN,
        projects=frozenset({project["slug"]}),
        work_dir=tmp_path / "work",
        source_repo=str(make_source_repo(tmp_path)),
        lease_ttl=timedelta(minutes=15),
        seed_demo=False,
    )
    settings = AppSettings(
        app_env="local",
        database_url=None,
        auth_mode="local_test",
        dev_user_login=login,
        heartbeat_timeout=timedelta(seconds=120),
        sweep_interval=timedelta(seconds=60),
    )
    app = create_app(mcp, app_settings=settings, engine=app_engine)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("uvicorn did not start")
        time.sleep(0.05)
    monkeypatch.setenv("E2E_API_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("E2E_MCP_TOKEN", TOKEN)
    monkeypatch.setattr(client, "PROJECT", project["slug"])
    try:
        yield project
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def _stored(engine: Engine, project: dict[str, Any]) -> list[Any]:
    with engine.connect() as conn:
        return list(
            conn.execute(
                select(requests.c.code, requests.c.origin, requests.c.state, requests.c.summary).where(
                    requests.c.project_id == project["id"]
                )
            ).all()
        )


@pytest.mark.simulated
def test_create_prints_one_json_line_and_the_same_key_replays_the_request(
    app_engine: Engine, live: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    key = f"harness-{uid()}"

    assert simulated_agent.main(["create", "Harness create", key]) == 0
    first = capsys.readouterr().out
    assert first.count("\n") == 1
    reply = json.loads(first)
    assert set(reply) == {"code", "state", "origin"}
    assert (reply["state"], reply["origin"]) == ("Pending", "cursor")
    assert _stored(app_engine, live) == [(reply["code"], "cursor", "Pending", "Harness create")]

    # A new process has a new agent session. The same key and summary still give the same request.
    assert simulated_agent.main(["create", "Harness create", key]) == 0
    assert json.loads(capsys.readouterr().out) == reply
    assert len(_stored(app_engine, live)) == 1

    # The same key with other input is refused by the API. Nothing is created and stdout stays empty.
    assert simulated_agent.main(["create", "Another summary", key]) == 1
    refused = capsys.readouterr()
    assert refused.out == ""
    assert "idempotency key was already used with different input" in refused.err
    assert len(_stored(app_engine, live)) == 1

    assert simulated_agent.main(["create", "Harness create 2", f"harness-{uid()}"]) == 0
    assert json.loads(capsys.readouterr().out)["code"] != reply["code"]
    assert len(_stored(app_engine, live)) == 2


@pytest.mark.simulated
def test_create_with_a_refused_token_fails_without_showing_it(
    app_engine: Engine, live: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wrong = f"wrong-token-{uid()}"
    monkeypatch.setenv("E2E_MCP_TOKEN", wrong)

    assert simulated_agent.main(["create", "Harness refused", f"harness-{uid()}"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("create failed: ") and output.err.count("\n") == 1
    assert wrong not in output.err and TOKEN not in output.err
    assert _stored(app_engine, live) == []


def test_a_refusal_that_quotes_a_secret_is_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("E2E_MCP_TOKEN", TOKEN)
    agent = client.SimulatedAgent()
    text = simulated_agent.safe_message(client.McpToolError(f"no\n{TOKEN} {agent.credential} {'x' * 900}"), agent)
    assert TOKEN not in text and agent.credential not in text and "\n" not in text
    assert text.startswith("refused: no [redacted] [redacted]") and len(text) <= 320
    assert TOKEN not in simulated_agent.safe_message(RuntimeError(TOKEN), agent)


@pytest.mark.parametrize(
    "argv",
    [
        ["create"],
        ["create", "summary only"],
        ["create", "summary", "good-key-01", "extra"],
        ["create", "  ", "good-key-01"],
        ["create", "summary", "short"],
        ["create", "summary", "bad key with spaces"],
        ["claim"],
        ["unknown", "req-1"],
        ["fail"],
        ["fail", ""],
        ["fail", "req 1"],
        ["fail", "req-1", "extra"],
    ],
)
def test_bad_arguments_exit_2_and_call_nothing(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def never(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("no agent may be started for bad arguments")

    monkeypatch.setattr(simulated_agent, "SimulatedAgent", never)
    assert simulated_agent.main(argv) == 2
    output = capsys.readouterr()
    assert output.out == "" and output.err


@pytest.mark.simulated
def test_fail_claims_waits_for_stdin_and_marks_the_request_failed(
    app_engine: Engine, live: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert simulated_agent.main(["create", "Harness fail", f"harness-{uid()}"]) == 0
    code = json.loads(capsys.readouterr().out)["code"]
    monkeypatch.setattr(simulated_agent.sys, "stdin", io.StringIO("go\n"))

    assert simulated_agent.main(["fail", code]) == 0

    printed = capsys.readouterr()
    assert printed.err == ""
    assert printed.out.count("\n") == 1
    assert json.loads(printed.out) == {"code": code, "state": "Claimed"}
    assert _stored(app_engine, live) == [(code, "cursor", "Failed", "Harness fail")]


@pytest.mark.simulated
def test_fail_with_a_refused_token_fails_without_showing_it(
    app_engine: Engine, live: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert simulated_agent.main(["create", "Harness fail refused", f"harness-{uid()}"]) == 0
    code = json.loads(capsys.readouterr().out)["code"]
    wrong = f"wrong-token-{uid()}"
    monkeypatch.setenv("E2E_MCP_TOKEN", wrong)
    monkeypatch.setattr(simulated_agent.sys, "stdin", io.StringIO("go\n"))

    assert simulated_agent.main(["fail", code]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("fail failed: ") and output.err.count("\n") == 1
    assert wrong not in output.err and TOKEN not in output.err
    assert _stored(app_engine, live) == [(code, "cursor", "Pending", "Harness fail refused")]


# --- the inventory fixture ---------------------------------------------------------------------


def _apply(owner: Engine, sql: str) -> None:
    body = "\n".join(line for line in sql.splitlines() if not line.startswith("\\"))
    with owner.begin() as conn:
        conn.exec_driver_sql(body)


def _seed(owner: Engine, project: dict[str, Any]) -> None:
    """Apply the proj-demo part of the real fixture to this project. The proj-modify part is left out."""
    sql = INVENTORY_SQL.read_text(encoding="utf-8")
    assert sql.count("'proj-demo'") == 1
    demo, marker, _modify = sql.partition("-- T-C02 modify.")
    assert marker
    _apply(owner, demo.replace("'proj-demo'", f"'{project['slug']}'"))


def _identities(owner: Engine) -> None:
    """The three e2e logins. proj-demo is not required: the modify seed looks up e2e-admin by login."""
    with owner.begin() as conn:
        for login, admin in (("e2e-admin", True), ("e2e-requester", False), ("e2e-auditor", False)):
            exists = conn.execute(select(users.c.id).where(users.c.login == login)).first()
            if exists is None:
                user_id = insert_user(login, f"{login} (test identity)")
                conn.execute(users.update().where(users.c.id == user_id).values(platform_admin=admin))


def _demo_project(owner: Engine) -> dict[str, Any]:
    """proj-demo and unified-uat, the project the first half of the fixture writes."""
    with owner.begin() as conn:
        found = conn.execute(select(projects.c.id).where(projects.c.slug == "proj-demo")).scalar_one_or_none()
        if found is None:
            project_id = conn.execute(
                insert(projects).values(slug="proj-demo", name="Demo project").returning(projects.c.id)
            ).scalar_one()
        else:
            project_id = found
        target = conn.execute(
            select(targets.c.id).where(targets.c.project_id == project_id, targets.c.key == TARGET)
        ).scalar_one_or_none()
        if target is None:
            target = conn.execute(
                insert(targets)
                .values(
                    project_id=project_id,
                    key=TARGET,
                    label="Unified UAT",
                    environment="uat",
                    region_label="mock-region",
                )
                .returning(targets.c.id)
            ).scalar_one()
    return {"id": project_id, "slug": "proj-demo", "target_id": target}


def _modify_snapshot(engine: Engine) -> dict[str, Any]:
    with engine.connect() as conn:
        project = conn.execute(select(projects.c.id, projects.c.status).where(projects.c.slug == "proj-modify")).one()
        members = list(
            conn.execute(
                select(users.c.login, project_memberships.c.role)
                .join(project_memberships, project_memberships.c.user_id == users.c.id)
                .where(project_memberships.c.project_id == project.id)
                .order_by(users.c.login)
            ).all()
        )
        accounts = list(
            conn.execute(
                select(aws_accounts.c.label, aws_accounts.c.account_ref, aws_accounts.c.environment).where(
                    aws_accounts.c.project_id == project.id
                )
            ).all()
        )
        target = conn.execute(
            select(targets.c.id, targets.c.environment, targets.c.key).where(
                targets.c.project_id == project.id, targets.c.key == TARGET
            )
        ).one()
        connections = list(
            conn.execute(
                select(
                    repository_connections.c.label,
                    repository_connections.c.provider,
                    repository_connections.c.repo_ref,
                    repository_connections.c.credential_ref,
                    repository_connections.c.status,
                ).where(repository_connections.c.project_id == project.id)
            ).all()
        )
        stack_rows = list(
            conn.execute(
                select(stacks.c.source_dir, stacks.c.status, stacks.c.repository_connection_id).where(
                    stacks.c.project_id == project.id
                )
            ).all()
        )
        items = list(
            conn.execute(
                select(
                    inventory_items.c.identifier,
                    inventory_items.c.terraform_address,
                    inventory_items.c.stack,
                    inventory_items.c.source_status,
                    inventory_items.c.deployment_status,
                    inventory_items.c.ownership_status,
                    inventory_items.c.source_revision,
                    inventory_items.c.id,
                )
                .where(inventory_items.c.project_id == project.id)
                .order_by(inventory_items.c.identifier)
            ).all()
        )
        runs = conn.execute(
            select(discovery_runs.c.id).where(discovery_runs.c.project_id == project.id)
        ).all()
    return {
        "status": project.status,
        "members": members,
        "accounts": accounts,
        "target": (target.key, target.environment),
        "target_id": target.id,
        "project_id": project.id,
        "connections": connections,
        "stacks": stack_rows,
        "items": items,
        "runs": len(runs),
    }


def _rows(engine: Engine, project: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The effective statuses, as the inventory page and the modify selector read them."""
    with engine.connect() as conn:
        items = read_inventory_for_agent(conn, project["id"], project["target_id"], TARGET, None)
        ids = dict(
            conn.execute(
                select(inventory_items.c.identifier, inventory_items.c.id).where(
                    inventory_items.c.project_id == project["id"]
                )
            ).all()
        )
    return {item["name"]: {**item, "id": ids[item["identifier"]]} for item in items}


def _selectable(rows: dict[str, dict[str, Any]]) -> set[str]:
    """modifyChoices in web/lib/selector-fields.ts, for the configuration-only case (no fixture row is deployed)."""
    return {
        name
        for name, row in rows.items()
        if row["ownership_status"] == "managed"
        and row["source_status"] == "ok"
        and row["stack"]
        and row["terraform_address"]
    }


def test_the_fixture_offers_the_managed_security_group_and_keeps_the_unlinked_rows(
    owner_engine: Engine, app_engine: Engine
) -> None:
    project = _project(app_engine)
    _seed(owner_engine, project)
    rows = _rows(app_engine, project)

    group = rows["e2e-managed-sg"]
    assert (group["stack"], group["terraform_address"]) == ("e2e-network", "aws_security_group.web")
    assert (group["resource_type"], group["deployment_status"]) == ("security_group", "not_verified")
    assert _selectable(rows) == {"e2e-mock-vpc", "e2e-managed-sg"}
    # T-D10-01 needs these two unlinked, and flows.spec.ts C4-5 needs no managed subnet on this target.
    for name in ("e2e-app-subnet", "e2e-web-sg"):
        assert rows[name]["stack"] is None and rows[name]["ownership_status"] == "not_verified"
    assert not [n for n, r in rows.items() if r["resource_type"] == "subnet" and r["ownership_status"] == "managed"]
    # T-D10-01 and T-D10-03: nothing is shown as deployed, so no create selector offers a fixture value.
    assert {row["deployment_status"] for row in rows.values()} == {"not_verified"}

    _seed(owner_engine, project)
    assert _rows(app_engine, project) == rows, "a second seed changes nothing"


def test_the_seed_adds_the_managed_group_to_a_volume_that_has_the_older_rows(
    owner_engine: Engine, app_engine: Engine
) -> None:
    project = _project(app_engine)
    _seed(owner_engine, project)
    with owner_engine.begin() as conn:
        conn.execute(
            inventory_items.delete().where(
                inventory_items.c.project_id == project["id"], inventory_items.c.identifier == "sg-e2e-managed"
            )
        )
    assert "e2e-managed-sg" not in _rows(app_engine, project)

    _seed(owner_engine, project)
    assert "e2e-managed-sg" in _selectable(_rows(app_engine, project))


def test_the_managed_group_gets_the_same_modify_answer_as_the_fixture_vpc(
    owner_engine: Engine, app_engine: Engine
) -> None:
    """Both can be selected in the form, and the API refuses to store either: a configuration-only change also needs a
    source revision and an active stack with a repository connection. The fixture adds no connection, because every
    claim in the project would then be refused (workspace_binding, H5)."""
    project = _project(app_engine)
    _seed(owner_engine, project)
    rows = _rows(app_engine, project)

    for resource_type, name in (("aws_vpc", "e2e-mock-vpc"), ("aws_security_group", "e2e-managed-sg")):
        with app_engine.connect() as conn, pytest.raises(ModifyReferenceError) as refused:
            resolve_modify_item(conn, project["id"], project["target_id"], resource_type, rows[name]["id"])
        assert refused.value.code == "not_verified", name


def test_the_modify_project_accepts_both_managed_items_and_a_second_seed_changes_nothing(
    owner_engine: Engine, app_engine: Engine
) -> None:
    _identities(owner_engine)
    demo = _demo_project(owner_engine)
    sql = INVENTORY_SQL.read_text(encoding="utf-8")
    _apply(owner_engine, sql)
    first = _modify_snapshot(app_engine)

    assert first["status"] == "active"
    assert first["members"] == [("e2e-admin", "admin")]
    assert first["accounts"] == [("Modify fixture account", "e2e-modify-account", "uat")]
    assert first["target"] == (TARGET, "uat")
    assert first["connections"] == [("e2e-modify-repo", "github", "e2e-fixture/network", None, "active")]
    assert [(row.source_dir, row.status) for row in first["stacks"]] == [("e2e-network", "active")]
    assert first["runs"] == 1
    by_address = {row.terraform_address: row for row in first["items"]}
    assert set(by_address) == {"aws_security_group.web", "aws_subnet.app"}
    for address, resource_type in (("aws_security_group.web", "aws_security_group"), ("aws_subnet.app", "aws_subnet")):
        row = by_address[address]
        assert (row.stack, row.source_status, row.deployment_status, row.ownership_status) == (
            "e2e-network",
            "ok",
            "not_verified",
            "managed",
        )
        assert row.source_revision == "a" * 40
        with app_engine.connect() as conn:
            resolved = resolve_modify_item(conn, first["project_id"], first["target_id"], resource_type, row.id)
        assert resolved.reference_mode == "config_only"
        assert resolved.terraform_address == address
        assert resolved.stack == "e2e-network"
        assert resolved.source_revision == row.source_revision

    with app_engine.connect() as conn:
        demo_connections = conn.execute(
            select(repository_connections.c.id).where(repository_connections.c.project_id == demo["id"])
        ).all()
        managed_subnets = conn.execute(
            select(inventory_items.c.id).where(
                inventory_items.c.project_id == demo["id"],
                inventory_items.c.resource_type == "subnet",
                inventory_items.c.ownership_status == "managed",
            )
        ).all()
    assert demo_connections == []
    assert managed_subnets == []

    _apply(owner_engine, sql)
    assert _modify_snapshot(app_engine) == first
