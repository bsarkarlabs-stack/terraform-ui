"""Stage F conflict check (phase 02f, F.4) and isolated validator (F.2 runner, F.13 isolation).

T-F2-04 and T-F13-02 test app/domain/validator_env.py. T-F2-01 to T-F2-03 judge fmt and validate
failures through ValidationService and assert the job folder is removed. T-F13-01 and T-F13-03
assert the current runner, worker and check scripts: `--network none` and CHECK_TIMEOUT. T-F13-04
asserts job cleanup after success, failure and an unavailable timeout. The F.4 conflict checks
run on real PostgreSQL 16 through POST /requests and through MCP create_request_from_cursor.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import Engine, func, insert, select, update

from app.db.schema import requests, stacks, targets
from app.domain.request_state import RequestState
from app.domain.validator_env import (
    ALLOWED_NAMES,
    build_validator_env,
    dropped_env_names,
    is_credential_name,
)
from app.services.activity import ActivityLog
from app.services.validation import ValidationService
from tests.db.conftest import app_engine, owner_engine  # noqa: F401 - PostgreSQL fixtures, skipped without env
from tests.db.helpers import uid
from tests.db.stage_b_support import Clock, build_agent_mcp, call_tool, make_source_repo, queue_for
from tests.db.test_requests_api import GOOD_BODY, _client, _headers, _project
from tests.validation_support import PASS, MemoryStore, log, make_source, note, request_for, simulated_worker

WORKSPACE = "/work/validation/ws-0000stagef"
FAKE_CREDENTIALS = {
    "AWS_ACCESS_KEY_ID": "FAKE_ACCESS_KEY_VALUE_FOR_TEST",
    "AWS_SECRET_ACCESS_KEY": "FAKE_SECRET_VALUE_FOR_TEST",
    "AWS_SESSION_TOKEN": "FAKE_SESSION_VALUE_FOR_TEST",
    "TF_VAR_db_password": "FAKE_TF_VAR_VALUE_FOR_TEST",
}
HOST_ENV = {
    "PATH": "/usr/local/bin:/usr/bin",
    "HOME": "/home/host-user-placeholder",
    "LANG": "C.UTF-8",
    **FAKE_CREDENTIALS,
}

REPO_ROOT = Path(__file__).resolve().parents[3]
VALIDATOR = REPO_ROOT / "validator"

FMT_FAIL = (1, log(fmt=1, tflint=0, trivy=0, init=0, validate=0), {})
VALIDATE_FAIL = (1, log(fmt=0, tflint=0, trivy=0, init=0, validate=1), {})
STEP_TIMEOUT = (1, log(fmt=0, tflint=124), {})
# D-041: the 409 text for a stack held by a different actor. It is the same for every holder.
GENERIC_DETAIL = "stack already has open request held by another actor"


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(REPO_ROOT)}"
    return path.read_text(encoding="utf-8")


def _compose_service(compose: str, name: str) -> str:
    lines = compose.splitlines()
    start = next((i for i, line in enumerate(lines) if line == f"  {name}:"), None)
    assert start is not None, f"compose service {name} is missing"
    end = next(
        (i for i, line in enumerate(lines[start + 1 :], start + 1) if line and not line.startswith(" ")),
        len(lines),
    )
    for i in range(start + 1, end):
        if lines[i].startswith("  ") and not lines[i].startswith("    ") and lines[i].rstrip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


def _service(tmp_path: Path, store: MemoryStore) -> ValidationService:
    return ValidationService(tmp_path / "work", store, max_attempts=3, wait_seconds=20.0, poll_seconds=0.02)


def _job_leftovers(tmp_path: Path) -> list[Path]:
    jobs = tmp_path / "work" / "_validation"
    return list(jobs.iterdir()) if jobs.is_dir() else []


def test_T_F2_01_stage_f_fmt_violation_becomes_needs_correction(tmp_path: Path) -> None:
    """T-F2-01 (F.2): `terraform fmt -check` failing in the workspace moves the request to NeedsCorrection."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": FMT_FAIL}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.stage) == ("failed", "checks")
    assert outcome.next_state is RequestState.NEEDS_CORRECTION
    assert "terraform-fmt" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F2_02_stage_f_validate_error_becomes_needs_correction(tmp_path: Path) -> None:
    """T-F2-02 (F.2): `terraform validate` failing in the workspace moves the request to NeedsCorrection."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": VALIDATE_FAIL}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.stage) == ("failed", "checks")
    assert outcome.next_state is RequestState.NEEDS_CORRECTION
    assert "terraform-validate" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F2_03_stage_f_workspace_deleted_after_the_run(tmp_path: Path) -> None:
    """T-F2-03 (F.2): the disposable workspace folder does not exist after the run, on success and on failure."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        passed = _service(tmp_path, MemoryStore()).validate(request_for(source, note(), "req-0a1b2c3d"))
    after_pass = _job_leftovers(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": FMT_FAIL}):
        failed = _service(tmp_path, MemoryStore()).validate(request_for(source, note("fmt"), "req-0a1b2c3e"))

    assert passed.status == "passed"
    assert failed.status == "failed"
    assert after_pass == []
    assert _job_leftovers(tmp_path) == []


def test_T_F2_04_stage_f_credential_variables_absent_from_child_environment() -> None:
    """T-F2-04 (F.2): credential variables are absent from the validator child environment."""
    child = build_validator_env(HOST_ENV, WORKSPACE)

    assert set(child) <= ALLOWED_NAMES
    assert not set(child) & set(FAKE_CREDENTIALS)
    assert all(value not in child.values() for value in FAKE_CREDENTIALS.values())
    assert set(FAKE_CREDENTIALS) <= set(dropped_env_names(HOST_ENV))


def test_T_F13_02_cloud_credential_variable_set_in_caller_is_absent_in_validator() -> None:
    child = build_validator_env(HOST_ENV, WORKSPACE)

    assert all(is_credential_name(name) for name in FAKE_CREDENTIALS)
    assert not any(is_credential_name(name) for name in child)
    assert child["HOME"] == WORKSPACE


def test_T_F13_01_configuration_disables_the_validator_network() -> None:
    """Configuration text only. The real network call from inside is in validator/tests/test_sandbox_real.py."""
    run_sh = _read(VALIDATOR / "run.sh")
    check_sh = _read(VALIDATOR / "check.sh")
    validator = _compose_service(_read(REPO_ROOT / "docker-compose.yml"), "validator")

    assert "--network none" in run_sh
    assert "network_mode: none" in validator
    assert "network interface is up" in check_sh
    assert "network route present" in check_sh
    assert 'die 4 "network interface is up"' in check_sh
    assert 'die 4 "network route present"' in check_sh


def test_T_F13_03_step_limit_is_configured_and_simulated_timeout_is_not_a_pass(tmp_path: Path) -> None:
    """Configuration text plus a SIMULATED exit code 124. No process is started or killed here.

    The real kill is in validator/tests/test_sandbox_real.py and test_validation_real_validator.py.
    """
    check_sh = _read(VALIDATOR / "check.sh")
    worker_sh = _read(VALIDATOR / "worker.sh")
    run_sh = _read(VALIDATOR / "run.sh")

    assert "T=${CHECK_TIMEOUT:-120}" in check_sh
    assert "T=${CHECK_TIMEOUT:-120}" in worker_sh
    assert 'CHECK_TIMEOUT="${CHECK_TIMEOUT:-120}"' in run_sh
    # Hard step limit: TERM, then KILL, then 124 or more. BusyBox timeout can return the tool's
    # own 0 or 1 after TERM, which would look like a pass or a user finding.
    for script in (check_sh, worker_sh):
        assert "limit() {" in script
        assert "kill -s TERM" in script
        assert "kill -s KILL" in script
        assert '[ "$rc" -ge 124 ] || rc=124' in script
        assert 'return "$rc"' in script
        assert 'timeout "$T"' not in script
    assert 'limit "$@"' in check_sh
    assert "limit tflint" in worker_sh
    assert "limit trivy" in worker_sh
    assert "WALL=${SBE_JOB_TIMEOUT:-600}" in worker_sh
    assert 'unavailable "$1" timeout' in worker_sh

    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": STEP_TIMEOUT}):
        outcome = _service(tmp_path, MemoryStore()).validate(request_for(source, note()))

    assert (outcome.status, outcome.next_state, outcome.terminal) == ("unavailable", None, False)
    assert outcome.status != "passed"
    assert "validator-unavailable" in {finding.rule_id for finding in outcome.feedback.findings}


def test_T_F13_04_workspace_deleted_after_run_on_success_and_failure(tmp_path: Path) -> None:
    """The workspace is removed after a successful run, a failed run, and an unavailable timeout."""
    source = make_source(tmp_path)
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": PASS}):
        passed = _service(tmp_path, MemoryStore()).validate(request_for(source, note(), "req-0a1b2c3d"))
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": VALIDATE_FAIL}):
        failed = _service(tmp_path, MemoryStore()).validate(request_for(source, note("validate"), "req-0a1b2c3e"))
    with simulated_worker(tmp_path / "work", {"base": PASS, "candidate": STEP_TIMEOUT}):
        timed_out = _service(tmp_path, MemoryStore()).validate(request_for(source, note("timeout"), "req-0a1b2c3f"))

    assert (passed.status, failed.status, timed_out.status) == ("passed", "failed", "unavailable")
    assert _job_leftovers(tmp_path) == []


def _target_id(engine: Engine, project_id: Any, key: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(targets.c.id).where(targets.c.project_id == project_id, targets.c.key == key)
        ).scalar_one()


def _add_stack(engine: Engine, project_id: Any, target_id: Any, source_dir: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(stacks).values(
                project_id=project_id, target_id=target_id, source_dir=source_dir, status="active"
            )
        )


def _request_count(engine: Engine, project_id: Any) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                select(func.count()).select_from(requests).where(requests.c.project_id == project_id)
            ).scalar_one()
        )


def _second_body(**changes: str) -> dict[str, Any]:
    configuration = dict(GOOD_BODY["configuration"])
    configuration.update(changes)
    return GOOD_BODY | {"summary": "Second subnet on the same stack", "configuration": configuration}


def test_T_F4_01_same_stack_blocked_with_the_other_request_code(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """A second open request for the same stack is blocked and the report names the other request code."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=GOOD_BODY, headers=_headers("f4-first"))
        assert first.status_code == 201, first.text
        first_code = first.json()["code"]
        blocked = client.post(
            url,
            json=_second_body(cidr_block="10.10.4.0/24", subnet_name="app-private-b"),
            headers=_headers("f4-second"),
        )

    assert blocked.status_code == 409, blocked.text
    assert first_code in str(blocked.json()["detail"])
    assert _request_count(app_engine, project["project_id"]) == 1
    with app_engine.connect() as conn:
        stored = conn.execute(select(requests.c.stack_id).where(requests.c.code == first_code)).scalar_one()
    assert stored is not None


def test_T_F4_02_different_stack_allowed(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """An open request on a different stack does not block a new request."""
    project = _project(app_engine, "requester")
    first_target = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], first_target, "stacks/net")
    other_key = f"other-{uid()[:8]}a"
    with app_engine.begin() as conn:
        other_id = conn.execute(
            insert(targets)
            .values(
                project_id=project["project_id"],
                key=other_key,
                label="Other UAT",
                environment="uat",
                region_label="mock-region",
            )
            .returning(targets.c.id)
        ).scalar_one()
    _add_stack(app_engine, project["project_id"], other_id, "stacks/app")

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=GOOD_BODY, headers=_headers("f4-a"))
        assert first.status_code == 201, first.text
        other = client.post(
            url,
            json=_second_body(cidr_block="10.10.5.0/24", subnet_name="app-private-c") | {"target_key": other_key},
            headers=_headers("f4-b"),
        )

    assert other.status_code == 201, other.text
    assert other.json()["code"] != first.json()["code"]
    assert _request_count(app_engine, project["project_id"]) == 2


def test_T_F4_01_replay_of_the_open_request_is_not_a_stack_conflict(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """The same idempotency key and input still replay; they are not reported as a stack conflict."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")
    key = _headers("f4-replay")

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=GOOD_BODY, headers=key)
        again = client.post(url, json=GOOD_BODY, headers=key)

    assert first.status_code == 201, first.text
    assert again.status_code == 200, again.text
    assert again.json()["code"] == first.json()["code"]
    assert _request_count(app_engine, project["project_id"]) == 1


def test_T_F4_01_closed_request_does_not_block_the_stack(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """A Rejected request is not open, so a new request on that stack is allowed."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")

    with _client(tmp_path, app_engine, project["login"]) as client:
        url = f"/api/v1/projects/{project['slug']}/requests"
        first = client.post(url, json=GOOD_BODY, headers=_headers("f4-closed"))
        assert first.status_code == 201, first.text
        with app_engine.begin() as conn:
            conn.execute(
                update(requests).where(requests.c.code == first.json()["code"]).values(state="Rejected")
            )
        second = client.post(
            url,
            json=_second_body(cidr_block="10.10.6.0/24", subnet_name="app-private-d"),
            headers=_headers("f4-after-close"),
        )

    assert second.status_code == 201, second.text
    assert _request_count(app_engine, project["project_id"]) == 2


def test_T_F4_01_concurrent_creates_on_one_stack_keep_one_open_request(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """Two creates that race on one stack leave one open request; the other is refused with that code."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")
    url = f"/api/v1/projects/{project['slug']}/requests"

    def post(index: int) -> tuple[int, str]:
        with _client(tmp_path, app_engine, project["login"]) as client:
            response = client.post(
                url,
                json=_second_body(cidr_block=f"10.10.{10 + index}.0/24", subnet_name=f"app-private-{index}"),
                headers=_headers(f"f4-race-{index}"),
            )
        detail = response.json().get("detail", response.json().get("code", ""))
        return response.status_code, str(detail)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(post, (1, 2)))

    statuses = sorted(status for status, _ in results)
    assert statuses == [201, 409]
    winner = next(detail for status, detail in results if status == 201)
    refused = next(detail for status, detail in results if status == 409)
    assert winner in refused
    assert _request_count(app_engine, project["project_id"]) == 1


def _cursor_mcp(engine: Engine, tmp_path: Path, slug: str) -> Any:
    queue = queue_for(
        engine, tmp_path / "work", make_source_repo(tmp_path / uid()), frozenset({slug}), Clock()
    )
    return build_agent_mcp(queue, ActivityLog(tmp_path / "work"), engine)


def _cursor_create(mcp: Any, slug: str, body: dict[str, Any], key: str) -> Any:
    return call_tool(
        mcp,
        "create_request_from_cursor",
        project_slug=slug,
        holder="creator",
        idempotency_key=key,
        **body,
    )


def _open_row(engine: Engine, code: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(requests.c.stack_id, requests.c.state, requests.c.origin).where(requests.c.code == code)
        ).one()


def test_T_F4_01_cursor_create_is_refused_when_dashboard_holds_the_stack(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """A dashboard create leaves an open request; a Cursor create by a different actor on that stack is refused with
    the generic 409 (D-041): the same text as any other holder, and no holder code, state or origin in the message."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")

    with _client(tmp_path, app_engine, project["login"]) as client:
        first = client.post(
            f"/api/v1/projects/{project['slug']}/requests", json=GOOD_BODY, headers=_headers("f4-dash-open")
        )
    assert first.status_code == 201, first.text
    first_code = first.json()["code"]
    assert first.json()["origin"] == "dashboard"
    stored = _open_row(app_engine, first_code)
    assert stored.stack_id is not None
    assert stored.state == "Pending"
    assert stored.origin == "dashboard"

    with pytest.raises(ToolError) as refused:
        _cursor_create(
            _cursor_mcp(app_engine, tmp_path, project["slug"]),
            project["slug"],
            _second_body(cidr_block="10.10.7.0/24", subnet_name="app-private-e"),
            f"f4-cursor-{uid()}-key",
        )
    # The MCP wrapper prefixes the tool name; the refusal itself is the generic text for a different actor.
    assert str(refused.value).endswith(GENERIC_DETAIL)
    assert first_code not in str(refused.value)
    assert "Pending" not in str(refused.value)
    assert "dashboard" not in str(refused.value)

    assert _request_count(app_engine, project["project_id"]) == 1
    still_open = _open_row(app_engine, first_code)
    assert still_open.stack_id is not None
    assert still_open.state == "Pending"
    assert still_open.origin == "dashboard"


def test_T_F4_01_dashboard_create_is_refused_when_cursor_holds_the_stack(
    app_engine: Engine,  # noqa: F811 - the fixture
    tmp_path: Path,
) -> None:
    """A Cursor create leaves an open request; a dashboard POST by a different actor on that stack returns the generic
    409 (D-041): the exact generic body, with no holder code, state or origin."""
    project = _project(app_engine, "requester")
    target_id = _target_id(app_engine, project["project_id"], "unified-uat")
    _add_stack(app_engine, project["project_id"], target_id, "stacks/net")

    created = _cursor_create(
        _cursor_mcp(app_engine, tmp_path, project["slug"]),
        project["slug"],
        GOOD_BODY,
        f"f4-cursor-open-{uid()}-key",
    )
    first_code = created["code"]
    assert created["origin"] == "cursor"
    stored = _open_row(app_engine, first_code)
    assert stored.stack_id is not None
    assert stored.state == "Pending"
    assert stored.origin == "cursor"

    with _client(tmp_path, app_engine, project["login"]) as client:
        blocked = client.post(
            f"/api/v1/projects/{project['slug']}/requests",
            json=_second_body(cidr_block="10.10.8.0/24", subnet_name="app-private-f"),
            headers=_headers("f4-dash-after-cursor"),
        )

    assert blocked.status_code == 409, blocked.text
    assert blocked.json() == {"detail": GENERIC_DETAIL}
    assert first_code not in blocked.text
    assert "Pending" not in blocked.text
    assert "cursor" not in blocked.text
    assert _request_count(app_engine, project["project_id"]) == 1
    still_open = _open_row(app_engine, first_code)
    assert still_open.stack_id is not None
    assert still_open.state == "Pending"
    assert still_open.origin == "cursor"
