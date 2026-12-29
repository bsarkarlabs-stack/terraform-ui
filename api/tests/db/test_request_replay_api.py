"""T-C6 on real PostgreSQL 16: a same-key replay of a create returns the same request (200) and writes no second row."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, select

from app.db.schema import requests
from tests.db.test_requests_api import GOOD_BODY, _client, _headers, _project

URL_TEMPLATE = "/api/v1/projects/{slug}/requests"


def test_T_C6_same_key_replay_of_a_create_returns_the_same_request_and_no_second_row(
    tmp_path: Path, app_engine: Engine
) -> None:
    project = _project(app_engine, "requester")
    url = URL_TEMPLATE.format(slug=project["slug"])
    key = _headers("c6")
    with _client(tmp_path, app_engine, project["login"]) as client:
        first = client.post(url, json=GOOD_BODY, headers=key)
        again = client.post(url, json=GOOD_BODY, headers=key)

    assert first.status_code == 201, first.text
    assert again.status_code == 200, again.text
    assert again.json()["code"] == first.json()["code"]
    with app_engine.connect() as conn:
        codes = conn.execute(select(requests.c.code).where(requests.c.project_id == project["project_id"])).all()
    assert len(codes) == 1
