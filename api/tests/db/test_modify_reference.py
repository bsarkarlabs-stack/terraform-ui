"""C4-5: a modify request names an existing resource by a typed reference. Until Stage D inventory exists the
reference is stored as unverified (reference_verified=false), and it is validated on the server, not only in the UI."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, text

from tests.db.test_requests_api import GOOD_BODY, _client, _headers, _project

URL_TEMPLATE = "/api/v1/projects/{slug}/requests"
MODIFY_BODY = GOOD_BODY | {
    "operation": "modify",
    "configuration": {"resource_reference": "aws_subnet.app_a", "cidr_block": "10.10.4.0/24"},
}


def test_t_c4_05_modify_with_typed_reference_alone_is_refused_under_d7_1(tmp_path: Path, app_engine: Engine) -> None:
    # Changed for D7-1 (owner rule, 29 Dec 2026): a modify must name an inventory item of this target. A typed
    # resource_reference alone is no longer accepted, so nothing is stored.
    project = _project(app_engine, "requester")
    with _client(tmp_path, app_engine, project["login"]) as client:
        created = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=MODIFY_BODY, headers=_headers("mod"))
    assert created.status_code == 400, created.text
    assert "inventory item" in created.json()["detail"]


def test_t_c4_05_modify_replay_of_a_refused_modify_writes_nothing(tmp_path: Path, app_engine: Engine) -> None:
    # Changed for D7-1: the replayed modify is refused the same way both times, and no request exists afterwards.
    project = _project(app_engine, "requester")
    key = _headers("modreplay")
    url = URL_TEMPLATE.format(slug=project["slug"])
    with _client(tmp_path, app_engine, project["login"]) as client:
        first = client.post(url, json=MODIFY_BODY, headers=key)
        again = client.post(url, json=MODIFY_BODY, headers=key)
    assert first.status_code == 400
    assert again.status_code == 400
    assert first.json() == again.json()


def test_t_c4_05_modify_without_reference_is_refused(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    body = MODIFY_BODY | {"configuration": {"cidr_block": "10.10.4.0/24"}}
    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("noref"))
    assert response.status_code == 400
    assert "resource_reference" in response.json()["detail"]


def test_t_c4_05_reference_must_match_resource_type(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    bad_references = [
        "aws_instance.web",  # another type
        "aws_subnet",  # no name
        "aws_subnet.app a",  # space
        "aws_subnet.../../etc",  # path-like
        "aws_subnet.a.b",  # dot in name
        "aws_subnet.9starts_with_digit",
        "AWS_SUBNET.app",  # wrong case for type
    ]
    url = URL_TEMPLATE.format(slug=project["slug"])
    with _client(tmp_path, app_engine, project["login"]) as client:
        for index, reference in enumerate(bad_references):
            body = MODIFY_BODY | {"configuration": {"resource_reference": reference}}
            response = client.post(url, json=body, headers=_headers(f"badref{index}"))
            assert response.status_code == 400, reference
            # The shape check (prepare_configuration) is what refuses it, with its own message, not any other 400.
            assert response.json()["detail"] == "resource_reference must look like aws_subnet.<name>", reference


def test_t_c4_05_reference_is_not_accepted_on_create(tmp_path: Path, app_engine: Engine) -> None:
    project = _project(app_engine, "requester")
    body = GOOD_BODY | {"configuration": GOOD_BODY["configuration"] | {"resource_reference": "aws_subnet.app_a"}}
    with _client(tmp_path, app_engine, project["login"]) as client:
        response = client.post(URL_TEMPLATE.format(slug=project["slug"]), json=body, headers=_headers("createref"))
    assert response.status_code == 400
    with app_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT count(*) FROM requests WHERE project_id = :p"), {"p": project["project_id"]}
        ).scalar_one()
    assert stored == 0
