"""Context detection (phase 02f, F.6): pure stack detection over repository paths and file text.

Every input is an in-memory mapping. The tests also prove that the module never touches the file system or starts a
process: the file-system and process entry points are replaced with functions that fail the test.
"""

from __future__ import annotations

import ast
import builtins
import os
import pathlib
import subprocess

import pytest

from app.domain import stack_detection
from app.domain.stack_detection import RefusalCode, StackDetection, detect_stack

ROOT_UAT = """
terraform {
  backend "s3" {
    key = "state/uat"
  }
}

module "network" {
  source = "../../modules/network"
}
"""

ROOT_PROD = """
terraform {
  backend "s3" {
    key = "state/prod"
  }
}
"""

NETWORK = """
resource "aws_subnet" "app" {
  cidr_block = "10.0.1.0/24"
}
"""

MODULE_WITH_PROVIDER_ONLY = """
terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}
"""


def _detect(files: dict[str, str], requested: str | None = None) -> StackDetection:
    return detect_stack(list(files), files, requested)


def _refusal_code(result: StackDetection) -> RefusalCode:
    assert result.refusal is not None
    return result.refusal.code


def test_t_f6_01_detection_matches_the_requested_stack() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, "modules/network/main.tf": NETWORK}

    result = _detect(files, requested="envs/uat")

    assert result.ok
    assert result.stack == "envs/uat"
    assert result.candidates == ("envs/uat",)
    assert result.modules == ("modules/network",)
    assert result.refusal is None


def test_t_f6_01_single_root_is_chosen_without_a_request() -> None:
    result = _detect({"envs/uat/main.tf": ROOT_UAT, "modules/network/main.tf": NETWORK})

    assert result.stack == "envs/uat"
    assert result.modules == ("modules/network",)


def test_t_f6_02_ambiguous_stacks_are_refused_without_a_request() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, "envs/prod/main.tf": ROOT_PROD}

    result = _detect(files)

    assert not result.ok
    assert result.stack is None
    assert _refusal_code(result) is RefusalCode.AMBIGUOUS_STACKS


def test_t_f6_02_with_a_request_the_matching_root_is_chosen() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, "envs/prod/main.tf": ROOT_PROD}

    result = _detect(files, requested="envs/prod")

    assert result.ok
    assert result.stack == "envs/prod"
    assert result.candidates == ("envs/prod", "envs/uat")


def test_t_f6_02_requested_directory_that_is_not_a_root_is_a_mismatch() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT}

    result = _detect(files, requested="envs/dev")

    assert _refusal_code(result) is RefusalCode.STACK_MISMATCH
    assert result.stack is None


def test_t_f6_02_no_root_stack_is_refused() -> None:
    files = {"modules/network/main.tf": NETWORK}

    result = _detect(files)

    assert _refusal_code(result) is RefusalCode.NO_STACK


def test_a_root_without_main_tf_is_not_a_stack() -> None:
    files = {"envs/uat/backend.tf": ROOT_UAT}

    assert _refusal_code(_detect(files)) is RefusalCode.NO_STACK


def test_a_terraform_block_without_backend_or_providers_is_not_a_stack() -> None:
    files = {"envs/uat/main.tf": 'terraform {\n  required_version = ">= 1.5"\n}\n'}

    assert _refusal_code(_detect(files)) is RefusalCode.NO_STACK


def test_a_root_that_a_stack_calls_is_owned_and_not_a_second_candidate() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, "modules/network/main.tf": MODULE_WITH_PROVIDER_ONLY}

    result = _detect(files)

    assert result.ok
    assert result.stack == "envs/uat"
    assert result.candidates == ("envs/uat",)
    assert result.modules == ("modules/network",)


def test_a_root_owned_by_another_root_cannot_be_requested() -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, "modules/network/main.tf": MODULE_WITH_PROVIDER_ONLY}

    result = _detect(files, requested="modules/network")

    assert _refusal_code(result) is RefusalCode.STACK_MISMATCH


def test_t_f6_03_module_outside_the_repository_is_refused() -> None:
    root = ROOT_UAT.replace("../../modules/network", "../../../outside/network")

    result = _detect({"envs/uat/main.tf": root})

    assert _refusal_code(result) is RefusalCode.PATH_ESCAPES_REPOSITORY
    assert result.refusal is not None
    assert result.refusal.file == "envs/uat/main.tf"


@pytest.mark.parametrize(
    "source",
    ["/etc/modules/network", "C:/modules/network", "../../../../x"],
)
def test_t_f6_03_absolute_or_escaping_module_sources_are_refused(source: str) -> None:
    root = ROOT_UAT.replace("../../modules/network", source)

    result = _detect({"envs/uat/main.tf": root})

    assert _refusal_code(result) is RefusalCode.PATH_ESCAPES_REPOSITORY


def test_a_local_module_in_a_shared_directory_inside_the_repository_is_accepted() -> None:
    root = ROOT_UAT.replace("../../modules/network", "../../shared/tags")
    files = {"envs/uat/main.tf": root, "shared/tags/main.tf": NETWORK}

    result = _detect(files)

    assert result.ok
    assert result.modules == ("shared/tags",)


def test_modules_are_followed_transitively_and_sorted() -> None:
    network = NETWORK.replace("resource", 'module "subnet" {\n  source = "../subnet"\n}\n\nresource', 1)
    files = {
        "envs/uat/main.tf": ROOT_UAT,
        "modules/network/main.tf": network,
        "modules/subnet/main.tf": NETWORK,
    }

    result = _detect(files)

    assert result.ok
    assert result.modules == ("modules/network", "modules/subnet")


def test_module_cycles_terminate_and_are_reported_once() -> None:
    files = {
        "envs/uat/main.tf": ROOT_UAT.replace("../../modules/network", "../../modules/a"),
        "modules/a/main.tf": 'module "b" {\n  source = "../b"\n}\n',
        "modules/b/main.tf": 'module "a" {\n  source = "../a"\n}\n',
    }

    result = _detect(files)

    assert result.ok
    assert result.modules == ("modules/a", "modules/b")


def test_a_local_module_with_no_terraform_files_is_unresolved() -> None:
    root = ROOT_UAT.replace("../../modules/network", "../../modules/missing")

    result = _detect({"envs/uat/main.tf": root})

    assert _refusal_code(result) is RefusalCode.MODULE_UNRESOLVED
    assert result.refusal is not None
    assert result.refusal.file == "envs/uat/main.tf"


def test_an_expression_module_source_is_unresolved_when_the_stack_reaches_it() -> None:
    root = ROOT_UAT.replace('"../../modules/network"', '"${var.module_source}"')

    result = _detect({"envs/uat/main.tf": root})

    assert _refusal_code(result) is RefusalCode.MODULE_UNRESOLVED


def test_registry_and_git_sources_are_not_local_references() -> None:
    root = ROOT_UAT.replace("../../modules/network", "terraform-aws-modules/vpc/aws")

    result = _detect({"envs/uat/main.tf": root})

    assert result.ok
    assert result.modules == ()


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("envs//uat/main.tf", RefusalCode.INVALID_PATH),
        ("envs/./uat/main.tf", RefusalCode.INVALID_PATH),
        ("envs\\uat\\main.tf", RefusalCode.INVALID_PATH),
        ("envs/uat/../../../x/main.tf", RefusalCode.PATH_ESCAPES_REPOSITORY),
        ("/abs/envs/uat/main.tf", RefusalCode.PATH_ESCAPES_REPOSITORY),
        ("C:/envs/uat/main.tf", RefusalCode.PATH_ESCAPES_REPOSITORY),
    ],
)
def test_unsafe_repository_paths_are_refused(path: str, code: RefusalCode) -> None:
    files = {"envs/uat/main.tf": ROOT_UAT, path: "# note\n"}

    result = _detect(files, requested="envs/uat")

    assert _refusal_code(result) is code
    assert result.stack is None


def test_an_unsafe_requested_stack_is_refused() -> None:
    result = _detect({"envs/uat/main.tf": ROOT_UAT}, requested="../envs/uat")

    assert _refusal_code(result) is RefusalCode.PATH_ESCAPES_REPOSITORY


def test_a_terraform_file_with_no_text_is_unreadable() -> None:
    result = detect_stack(["envs/uat/main.tf"], {}, None)

    assert _refusal_code(result) is RefusalCode.UNREADABLE_SOURCE
    assert result.refusal is not None
    assert result.refusal.file == "envs/uat/main.tf"


def test_a_parse_failure_is_refused_and_the_text_is_not_echoed() -> None:
    sentinel = "SENTINEL-VALUE-7731"
    broken_text = f'variable "key" {{\n  default = "{sentinel}"\n'

    result = _detect({"envs/uat/main.tf": ROOT_UAT, "envs/uat/bad.tf": broken_text})

    assert _refusal_code(result) is RefusalCode.UNREADABLE_SOURCE
    assert result.refusal is not None
    assert result.refusal.file == "envs/uat/bad.tf"
    assert sentinel not in str(result.refusal)


def test_non_terraform_files_do_not_create_stacks() -> None:
    files = {"envs/uat/main.tf.example": ROOT_UAT, "envs/uat/terraform.tfvars.example": "x = 1\n"}

    assert _refusal_code(_detect(files)) is RefusalCode.NO_STACK


def test_refusal_has_no_stack_and_ok_is_false() -> None:
    result = _detect({})

    assert result.stack is None
    assert result.modules == ()
    assert result.ok is False


def test_detection_never_touches_the_file_system_or_starts_a_process(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("stack detection must not touch the file system or start a process")

    for name in ("open", "walk", "listdir", "stat", "scandir", "readlink"):
        monkeypatch.setattr(os, name, refuse, raising=False)
    monkeypatch.setattr(builtins, "open", refuse)
    monkeypatch.setattr(pathlib.Path, "read_text", refuse)
    monkeypatch.setattr(pathlib.Path, "open", refuse)
    monkeypatch.setattr(pathlib.Path, "exists", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)

    result = _detect({"envs/uat/main.tf": ROOT_UAT, "modules/network/main.tf": NETWORK}, requested="envs/uat")

    assert result.ok
    assert result.modules == ("modules/network",)


def test_module_source_imports_no_file_system_or_process_module() -> None:
    tree = ast.parse(pathlib.Path(stack_detection.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])

    assert imported.isdisjoint({"os", "subprocess", "pathlib", "shutil", "socket", "glob", "tempfile"})
