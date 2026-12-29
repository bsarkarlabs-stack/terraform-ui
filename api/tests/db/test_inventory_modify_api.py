"""D.7 through the request-creation API: POST /api/v1/projects/{slug}/requests with existing_item_id.

The four eligibility cases, as the API answers them (the fixed messages are the ones the frontend shows):
(a) T-D7-03: deployed and managed, direct modify, 201 with the reference stored (item id and observed run id).
(b) T-D7-05: managed, Git-defined, deployment unknown, not_verified or not_deployed, with a verified source identity:
    configuration-only change, 201 with no observed run needed. T-D7-07: that request is a normal Pending coding
    request with one queued manual_ide job (it does not skip Stage F or G).
(c) T-D7-04: unmanaged, 400 with the not_managed message (route to the Import workflow).
(d) T-D7-02: unverified, 400 with the not_verified message.
T-D7-01: an item of another project (and an unknown id) is refused with 404 and writes no request.
T-D7-06: a deployed item without an observed run is refused with 409 and the fixed message, never 500.
An existing_item_id on a create request is refused. Requires PostgreSQL (the `tests` Compose service).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select

from app.db.schema import jobs, requests, targets
from app.services.inventory import MODIFY_REFERENCE_MESSAGES
from tests.db.helpers import uid
from tests.db.test_inventory_modify import (
    REPOSITORY,
    REVISION,
    STACK,
    _item,
    _null_run_item,
    _refs_for,
    _stack,
    _without_observed_run_column,
)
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


def _stored_for(app_engine: Engine, created: Any) -> list[Any]:
    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == created.json()["code"])).scalar_one()
    return _refs_for(app_engine, request_id)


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


# --- T-D7-02 (case d): unverified items are refused with 400 and the not_verified message ---------------------------


@pytest.mark.parametrize(
    ("deployment", "ownership"),
    [("deployed", "unknown"), ("pending", "managed"), ("unknown", "managed")],
)
def test_T_D7_02_http_unverified_item_is_refused(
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
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_verified"]
    assert _request_count(app_engine, project) == before


@pytest.mark.parametrize("deployment", ["unknown", "not_verified", "not_deployed"])
def test_T_D7_05_http_verified_source_is_accepted_whatever_its_unverified_deployment(
    tmp_path: Path, app_engine: Engine, deployment: str
) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    _stack(app_engine, {"id": project["project_id"]}, target)
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        target,
        deployment=deployment,
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
        source_revision=REVISION,
    )

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers(f"d7g{deployment}")
        )
    assert created.status_code == 201, created.text
    assert [(r.reference_mode, r.observed_run_id) for r in _stored_for(app_engine, created)] == [("config_only", None)]


# --- T-D7-07: an accepted configuration-only request is a normal Pending coding request ---------------------------


def test_T_D7_07_an_accepted_config_only_request_is_pending_with_a_queued_manual_job(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    _stack(app_engine, {"id": project["project_id"]}, target)
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        target,
        deployment="not_verified",
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
        source_revision=REVISION,
    )

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7p")
        )
    assert created.status_code == 201, created.text
    assert created.json()["state"] == "Pending"
    with app_engine.connect() as conn:
        request_id = conn.execute(select(requests.c.id).where(requests.c.code == created.json()["code"])).scalar_one()
        job_rows = conn.execute(
            select(jobs.c.execution_mode, jobs.c.status).where(jobs.c.request_id == request_id)
        ).all()
    assert [(row.execution_mode, row.status) for row in job_rows] == [("manual_ide", "queued")]


def test_T_D7_02_http_bad_resource_type_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(app_engine, {"id": project["project_id"]}, _target(app_engine, project))
    body = _modify_body(item) | {"resource_type": "aws_not_in_catalog_" + uid()}
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("d7t"))
    assert response.status_code == 400
    assert _request_count(app_engine, project) == before


# --- T-D7-03 (case a): a managed, deployed item is stored for a direct modify --------------------------------


def test_T_D7_03_http_valid_item_is_stored_on_the_request(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, run_id = _item(
        app_engine,
        {"id": project["project_id"]},
        _target(app_engine, project),
        deployment="deployed",
        ownership="managed",
    )

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7ok")
        )
    assert created.status_code == 201, created.text
    stored = _stored_for(app_engine, created)
    assert [(r.item_id, r.reference_mode, r.observed_run_id) for r in stored] == [(item, "direct", run_id)]


# --- T-D7-04 (case c): an unmanaged item is refused with the not_managed message ----------------------------------


def test_T_D7_04_http_unmanaged_item_is_refused_and_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        _target(app_engine, project),
        deployment="deployed",
        ownership="unmanaged",
    )
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7m")
        )
    assert response.status_code == 400
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_managed"]
    assert _request_count(app_engine, project) == before


# --- T-D7-05 (case b): a managed, not-deployed item is accepted for a configuration-only change ---------------------


def test_T_D7_05_http_managed_not_deployed_item_is_accepted_for_a_config_only_change(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    _stack(app_engine, {"id": project["project_id"]}, target)
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        target,
        deployment="not_deployed",
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
        source_revision=REVISION,
    )

    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7cf")
        )
    assert created.status_code == 201, created.text
    stored = _stored_for(app_engine, created)
    assert [(r.item_id, r.reference_mode, r.observed_run_id, r.repository_ref) for r in stored] == [
        (item, "config_only", None, REPOSITORY)
    ]


def test_T_D7_05_http_config_only_without_a_source_revision_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    _stack(app_engine, {"id": project["project_id"]}, target)
    item, _ = _item(
        app_engine,
        {"id": project["project_id"]},
        target,
        deployment="not_deployed",
        ownership="managed",
        stack=STACK,
        terraform_address="aws_subnet.app_a",
    )
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(
            URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7nr")
        )
    assert response.status_code == 400
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["not_verified"]
    assert _request_count(app_engine, project) == before


# --- T-D7-06: a deployed item without an observed run is a 409, never a 500 ------------------------------------------


def test_T_D7_06_http_item_without_an_observed_run_is_a_conflict(
    tmp_path: Path, app_engine: Engine, owner_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    target = _target(app_engine, project)
    before = _request_count(app_engine, project)

    with _without_observed_run_column(owner_engine):
        with owner_engine.begin() as seed:  # committed before the request, so the API can see the item
            item = _null_run_item(seed, {"id": project["project_id"]}, target, "deployed")
        with _client(tmp_path, app_engine, project["login"]) as client:
            response = client.post(
                URL_TEMPLATE.format(slug=project["slug"]), json=_modify_body(item), headers=_headers("d7n")
            )
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == MODIFY_REFERENCE_MESSAGES["no_observed_run"]
    assert _request_count(app_engine, project) == before


def test_T_D7_03_http_existing_item_on_a_create_request_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    item, _ = _item(app_engine, {"id": project["project_id"]}, _target(app_engine, project))
    body = GOOD_BODY | {"existing_item_id": str(item)}
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("d7c"))
    assert response.status_code == 400
    assert _request_count(app_engine, project) == before


def test_T_D7_01_http_modify_without_an_inventory_item_is_refused_and_writes_nothing(
    tmp_path: Path, app_engine: Engine
) -> None:
    # D7-1 (owner rule): a typed resource_reference alone never makes a modify. The item must be named.
    project = _project(app_engine, "requester")
    body = {k: v for k, v in _modify_body(uuid.uuid4()).items() if k != "existing_item_id"}
    before = _request_count(app_engine, project)

    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("d7n"))
    assert response.status_code == 400
    assert "inventory item" in response.json()["detail"]
    assert _request_count(app_engine, project) == before
