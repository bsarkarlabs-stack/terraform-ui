"""D.7 through the request-creation API: POST /api/v1/projects/{slug}/requests with existing_item_id.

T-D7-01: an item of another project (and an unknown id) is refused with 404 and writes no request.
T-D7-02: an unverified or not-deployed item is refused with 400 and writes no request; a bad resource type is refused.
T-D7-03: a valid item on a modify request is created with the reference stored (item id and observed run id); an
existing_item_id on a create request is refused. Requires PostgreSQL (the `tests` Compose service).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select

from app.db.schema import requests, targets
from tests.db.helpers import uid
from tests.db.test_inventory_modify import _item, _refs_for
from tests.db.test_requests_api import GOOD_BODY, _client, _headers, _project

URL_TEMPLATE = "/api/v1/projects/{slug}/requests"


def _target(engine: Engine, project: dict[str, Any]) -> dict[str, Any]:
    with engine.connect() as conn:
        row = conn.execute(
            select(targets.c.id, targets.c.key).where(
                targets.c.project_id == project["project_id"], targets.c.key == "unified-uat"
            )
        ).one()
    return {"id": row.id, "key": row.key}


def _modify_body(item_id: uuid.UUID) -> dict[str, Any]:
    return GOOD_BODY | {
        "operation": "modify",
        "configuration": {"resource_reference": "aws_subnet.app_a", "cidr_block": "10.10.4.0/24"},
        "existing_item_id": str(item_id),
    }


def _request_count(engine: Engine, project: dict[str, Any]) -> int:
    with engine.connect() as conn:
        return len(conn.execute(select(requests.c.id).where(requests.c.project_id == project["project_id"])).all())


# --- T-D7-01: another project's item, or an unknown id -------------------------------------------------------------


def test_T_D7_01_http_foreign_item_is_refused_and_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    other = _project(app_engine, "requester")
    foreign_item, _ = _item(app_engine, {"id": other["project_id"]}, _target(app_engine, other))
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        foreign = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(foreign_item), headers=_headers("d7f")
        )
        unknown = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(uuid.uuid4()), headers=_headers("d7u")
        )
    assert foreign.status_code == 404
    assert unknown.status_code == 404
    assert foreign.json()["detail"] == unknown.json()["detail"]
    assert _request_count(app_engine, project) == before


# --- T-D7-02: unverified, not-deployed, and wrong resource type ----------------------------------------------------


@pytest.mark.parametrize(
    ("deployment", "ownership"),
    [("not_deployed", "managed"), ("deployed", "unknown"), ("pending", "managed")],
)
def test_T_D7_02_http_unverified_or_not_deployed_item_is_refused(
    tmp_path: Path, app_engine: Engine, deployment: str, ownership: str
) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        _target(app_engine, project),
        deployment=deployment,
        ownership=ownership,
    )
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7v")
        )
    assert response.status_code == 400
    assert _request_count(app_engine, project) == before


def test_T_D7_02_http_bad_resource_type_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(app_engine, {"id": project["project_id"]}, _target(app_engine, project))
    body = _modify_body(item) | {"resource_type": "aws_not_in_catalog_" + uid()}
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("d7t"))
    assert response.status_code == 400
    assert _request_count(app_engine, project) == before


# --- T-D7-03: a valid item is stored with its item id and observed run id -----------------------------------------


def test_T_D7_03_http_valid_item_is_stored_on_the_request(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, run_id = _item(
        app_engine,
        {"id": project["project_id"]},
        _target(app_engine, project),
        deployment="deployed",
        ownership="unmanaged",
    )

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7ok")
        )
        assert created.status_code == 201, created.text
        code = created.json()["code"]

    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == code)).scalar_one()
    stored = _refs_for(app_engine, request_id)
    assert [(r.item_id, r.observed_run_id) for r in stored] == [(item, run_id)]


def test_T_D7_03_http_existing_item_on_a_create_request_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(app_engine, {"id": project["project_id"]}, _target(app_engine, project))
    body = GOOD_BODY | {"existing_item_id": str(item)}
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("d7c"))
    assert response.status_code == 400
    assert _request_count(app_engine, project) == before
