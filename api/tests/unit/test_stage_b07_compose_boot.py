"""B07 host-side checks for the Compose boot and restart topology (T-B07). No Docker, no containers, no network.

The container run (Aman, T-B07, fresh project and restart) is the proof of boot and restart. These checks read the
files and pin what can be decided from them: service set, start order and health gates, one-shot migration,
restart policy, runtime role, port binding, persistent volumes, no fixed container names, required .env keys,
the mock source inputs and the runbook steps.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
COMPOSE = REPO_ROOT / "docker-compose.yml"
ENV_EXAMPLE = REPO_ROOT / ".env.example"
GITIGNORE = REPO_ROOT / ".gitignore"
MOCK_SCRIPT = REPO_ROOT / "scripts" / "make-mock-source.sh"
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "hcl" / "valid-subnet"
RUNBOOK = REPO_ROOT / "docs" / "runbooks" / "LOCAL_TESTS.md"

EXPECTED_SERVICES = {"db", "migrate", "api", "validator", "web", "tests"}
LONG_RUNNING = ("db", "api", "web", "validator")


@pytest.fixture(scope="module")
def compose_text() -> str:
    return COMPOSE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def compose(compose_text: str) -> dict:
    data = yaml.safe_load(compose_text)
    assert isinstance(data, dict), "docker-compose.yml must parse to a mapping"
    return data


def _service(compose: dict, name: str) -> dict:
    services = compose["services"]
    assert name in services, f"compose service {name} is missing"
    return services[name]


def _conditions(service: dict) -> dict[str, str]:
    depends = service.get("depends_on", {})
    if isinstance(depends, list):
        return {name: "service_started" for name in depends}
    return {name: (spec or {}).get("condition", "service_started") for name, spec in depends.items()}


def test_service_set_is_the_documented_topology(compose: dict) -> None:
    assert set(compose["services"]) == EXPECTED_SERVICES


def test_migrate_is_a_one_shot_that_runs_alembic_then_seed(compose: dict) -> None:
    migrate = _service(compose, "migrate")
    assert migrate["restart"] == "no"
    command = " ".join(migrate["command"])
    assert "alembic upgrade head" in command
    assert command.index("alembic upgrade head") < command.index("app.seed")
    assert migrate["environment"]["APP_ENV"] == "local"
    assert "ports" not in migrate


def test_database_health_check_only_passes_once_the_final_server_listens(compose: dict) -> None:
    # The postgres entrypoint starts a temporary server with listen_addresses='' while it runs db/init scripts.
    # pg_isready without -h uses the Unix socket, which that temporary server accepts, so the health check would
    # pass before the role exists and before TCP is open. A TCP probe fails until the final server listens.
    db = _service(compose, "db")
    test = db["healthcheck"]["test"]
    assert test[0] == "CMD-SHELL"
    probe = test[1]
    assert "pg_isready" in probe
    assert re.search(r"-h\s+(127\.0\.0\.1|localhost)\b", probe), probe


def test_migrate_waits_for_a_healthy_database(compose: dict) -> None:
    assert _conditions(_service(compose, "migrate")) == {"db": "service_healthy"}


def test_api_waits_for_database_health_and_completed_migration(compose: dict) -> None:
    assert _conditions(_service(compose, "api")) == {
        "db": "service_healthy",
        "migrate": "service_completed_successfully",
    }


def test_web_waits_for_a_healthy_api(compose: dict) -> None:
    assert _conditions(_service(compose, "web")) == {"api": "service_healthy"}


def test_long_running_services_restart_unless_stopped(compose: dict) -> None:
    for name in LONG_RUNNING:
        assert _service(compose, name)["restart"] == "unless-stopped", name


def test_runtime_api_uses_the_runtime_role_and_never_the_owner_url(compose: dict) -> None:
    api_env = _service(compose, "api")["environment"]
    assert "DATABASE_URL_MIGRATE" not in api_env
    assert "sbe_app:" in api_env["DATABASE_URL"]
    assert "DATABASE_URL_MIGRATE" in _service(compose, "migrate")["environment"]


def test_only_loopback_host_ports_and_no_database_port(compose: dict) -> None:
    assert "ports" not in _service(compose, "db")
    for name in ("api", "web"):
        for mapping in _service(compose, name)["ports"]:
            assert str(mapping).startswith("127.0.0.1:"), f"{name} publishes {mapping}"


def test_host_ports_can_be_moved_so_a_second_project_coexists(compose_text: str) -> None:
    assert "${API_HOST_PORT:-8000}" in compose_text
    assert "${WEB_HOST_PORT:-3000}" in compose_text


def test_no_fixed_container_names_so_other_projects_are_not_touched(compose: dict) -> None:
    for name, service in compose["services"].items():
        assert "container_name" not in service, f"{name} sets a fixed container name"


def test_tests_service_is_profile_gated_and_others_start_by_default(compose: dict) -> None:
    assert _service(compose, "tests")["profiles"] == ["test"]
    for name in EXPECTED_SERVICES - {"tests"}:
        assert "profiles" not in _service(compose, name), name


def test_persistent_volumes_are_named_and_declared(compose: dict) -> None:
    declared = set(compose.get("volumes", {}))
    assert {"db-data", "platform-state"} <= declared
    assert "db-data:/var/lib/postgresql/data" in _service(compose, "db")["volumes"]
    assert any(str(v).startswith("platform-state:") for v in _service(compose, "api")["volumes"])


def test_no_privileged_container_or_docker_socket(compose_text: str) -> None:
    assert "privileged: true" not in compose_text
    assert "docker.sock" not in compose_text


def test_every_required_env_key_is_in_env_example(compose_text: str) -> None:
    required = set(re.findall(r"\$\{([A-Z_][A-Z0-9_]*):\?", compose_text))
    example_keys = {
        line.split("=", 1)[0].strip()
        for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    assert required, "expected at least one required variable"
    assert required <= example_keys, sorted(required - example_keys)


def test_mock_source_build_inputs_exist_and_are_ignored(compose: dict) -> None:
    script = MOCK_SCRIPT.read_text(encoding="utf-8")
    match = re.search(r"^files=\((.*?)\)", script, re.MULTILINE)
    assert match, "make-mock-source.sh must list its files"
    for name in match.group(1).split():
        assert (FIXTURE_DIR / name).is_file(), f"missing fixture {name}"
    assert "./.mock-source:/srv/source:ro" in _service(compose, "api")["volumes"]
    ignored = GITIGNORE.read_text(encoding="utf-8").splitlines()
    assert ".mock-source/" in ignored
    assert "work/" in ignored


def _b07_section() -> str:
    text = RUNBOOK.read_text(encoding="utf-8")
    start = text.find("## Compose boot and restart (T-B07)")
    assert start != -1, "LOCAL_TESTS.md has no T-B07 section"
    end = text.find("\n## ", start + 1)
    return text[start : end if end != -1 else len(text)]


def test_runbook_b07_steps_cover_fresh_start_and_restart() -> None:
    section = _b07_section()
    assert "-p sbe-aarav-b07" in section
    assert "make-mock-source.sh" in section
    assert "work/_validation" in section
    assert ".env.example" in section
    assert "up -d --build" in section
    assert "restart api web" in section
    assert "migrate" in section


def test_runbook_b07_has_no_destructive_commands() -> None:
    section = _b07_section()
    for forbidden in ("down -v", "--volumes", "volume rm", "volume prune", "system prune", "rm -rf", "reset"):
        assert forbidden not in section, forbidden
