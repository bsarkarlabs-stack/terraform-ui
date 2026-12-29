"""Stage E.19 simulated creation and modification scenarios (phase 02e). Real local git, fixture data only.

Each scenario comes from tests/fixtures/stage_e/<name>/ (BEFORE and AFTER folders, scenario.json). The test makes a
local source repository from BEFORE, claims the request, copies AFTER over the clone, and submits. No AWS, Git remote,
Terraform or Cursor call is made.

- T-E19-01: subnet creation (aws_subnet, create) reaches CodeReady with the expected changed-file list.
- T-E19-02: EC2 creation (aws_instance, create) reaches CodeReady with the expected changed-file list.
- T-E19-03: a security-group port change modifies only the targeted rule block.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.domain.request_state import RequestState
from app.services.request_queue import RequestQueue
from app.services.workspace import Workspaces
from app.store.requests import InMemoryRequestStore, RequestRecord, demo_records

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "stage_e"
T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
TTL = timedelta(minutes=15)
PROJECTS = frozenset({"proj-demo"})
REQUEST_SUBNET = "req-0101"
REQUEST_SECURITY_GROUP = "req-0303"

# `resource "<type>" "<name>" {` at the start of a line. The body is found by brace counting.
_RESOURCE_START = re.compile(r'^resource "([^"]+)" "([^"]+)" \{[ \t]*$', re.MULTILINE)
_ATTRIBUTE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$", re.MULTILINE)


class FakeClock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test helper, list arguments, no shell
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


def _scenario(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((FIXTURES / name / "scenario.json").read_text(encoding="utf-8"))
    return loaded


def _resource_blocks(text: str) -> dict[str, str]:
    """Each top-level resource block as text, keyed by 'type.name'."""
    blocks: dict[str, str] = {}
    for match in _RESOURCE_START.finditer(text):
        depth = 0
        end = match.end()
        for index in range(match.end() - 1, len(text)):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break
        blocks[f"{match.group(1)}.{match.group(2)}"] = text[match.start() : end]
    return blocks


def _attributes(block: str) -> dict[str, str]:
    return {key: value for key, value in _ATTRIBUTE.findall(block)}


def _run_scenario(name: str, request_id: str, tmp_path: Path) -> tuple[dict[str, Any], RequestRecord, Path]:
    """Claim, copy AFTER over the clone, submit. Returns the scenario, the stored record and the work folder."""
    scenario = _scenario(name)
    before_dir = FIXTURES / name / scenario["before_dir"]
    after_dir = FIXTURES / name / scenario["after_dir"]

    source = tmp_path / "source"
    source.mkdir()
    _git(source, "init", "-q")
    for file_name in scenario["files"]:
        shutil.copyfile(before_dir / file_name, source / file_name)
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", f"fixture {name} before")

    work = tmp_path / "work"
    clock = FakeClock()
    queue = RequestQueue(
        store=InMemoryRequestStore(demo_records()),
        workspaces=Workspaces(work, str(source)),
        allowed_projects=PROJECTS,
        lease_ttl=TTL,
        clock=clock,
    )
    _, token = queue.claim(request_id, "agent-a")
    for file_name in scenario["files"]:
        shutil.copyfile(after_dir / file_name, work / request_id / file_name)
    stored = queue.submit_code_diff(request_id, token)
    return scenario, stored, work


def _fixture_text(name: str, folder: str) -> str:
    return (FIXTURES / name / folder / "main.tf").read_text(encoding="utf-8")


def _assert_creation(name: str, request_id: str, address: str, tmp_path: Path) -> None:
    scenario, stored, _ = _run_scenario(name, request_id, tmp_path)

    assert stored.state == RequestState.CODE_READY
    assert list(stored.changed_files) == scenario["expected_changed_files"]
    assert not set(scenario["forbidden_changed_paths"]) & set(stored.changed_files)
    # The fixture adds exactly the expected resource: absent in BEFORE, present in AFTER, with the expected type.
    assert address not in _resource_blocks(_fixture_text(name, scenario["before_dir"]))
    assert address in _resource_blocks(_fixture_text(name, scenario["after_dir"]))
    change = scenario["expected_resource_changes"][0]
    assert change["action"] == "create"
    assert change["address"] == address
    assert address.startswith(f"{change['type']}.")


# --- T-E19-01 and T-E19-02 (creation) ---------------------------------------------------------------------


def test_t_e19_01_subnet_creation_reaches_code_ready_with_the_expected_files(tmp_path: Path) -> None:
    """E.19-2 T-E19-01: the agent adds one aws_subnet; the only changed file is main.tf; state CodeReady."""
    _assert_creation("subnet-create", REQUEST_SUBNET, "aws_subnet.this", tmp_path)


def test_t_e19_02_ec2_creation_reaches_code_ready_with_the_expected_files(tmp_path: Path) -> None:
    """E.19-2 T-E19-02: the agent adds one aws_instance; the only changed file is main.tf; state CodeReady."""
    _assert_creation("ec2-create", REQUEST_SUBNET, "aws_instance.this", tmp_path)


# --- T-E19-03 (modification) ------------------------------------------------------------------------------


def test_t_e19_03_security_group_port_change_modifies_only_the_targeted_rule(tmp_path: Path) -> None:
    """E.19-3 T-E19-03: only aws_security_group_rule.app_ingress_app changes, and only its from_port and to_port."""
    scenario, stored, work = _run_scenario("sg-rule-port-modify", REQUEST_SECURITY_GROUP, tmp_path)
    target = scenario["targeted_block"]["address"]

    assert stored.state == RequestState.CODE_READY
    assert list(stored.changed_files) == scenario["expected_changed_files"]

    before_blocks = _resource_blocks(_fixture_text("sg-rule-port-modify", "before"))
    after_blocks = _resource_blocks(_fixture_text("sg-rule-port-modify", "after"))
    assert set(before_blocks) == set(after_blocks)
    for address in before_blocks:
        if address != target:
            assert before_blocks[address] == after_blocks[address], f"{address} must not change"

    before_attrs = _attributes(before_blocks[target])
    after_attrs = _attributes(after_blocks[target])
    changed = {key for key in before_attrs if before_attrs[key] != after_attrs.get(key)}
    assert changed == set(scenario["targeted_block"]["changed_attributes"])
    for key in changed:
        assert before_attrs[key] == str(scenario["targeted_block"]["before_values"][key])
        assert after_attrs[key] == str(scenario["targeted_block"]["after_values"][key])

    # The stored patch touches only the two port lines of the targeted rule. The header comments are fixture labels
    # (they name the stage and the scenario), not Terraform, so their '#' lines are not part of the rule check.
    assert stored.diff_ref is not None
    patch_lines = (work / stored.diff_ref).read_text(encoding="utf-8").splitlines()
    edited = [
        line[1:]
        for line in patch_lines
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---")) and not line[1:].lstrip().startswith("#")
    ]
    assert edited, "the stored patch must contain the port change"
    assert all(re.search(r"\b(from_port|to_port)\b", line) for line in edited)
