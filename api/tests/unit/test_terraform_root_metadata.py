"""GAP-5 (architecture review, 29 Dec 2026): Terraform root metadata at discovery. Files only, no subprocess.

A root stack reports its literal version constraint, its provider names with their version constraints, and whether a
lock file is present. The lock file is only tested for existence: its content is never read, so a marker written into
it never reaches the result. Expressions, secret-shaped values and symbolic links are not reported.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.discovery.terraform_source import discover_terraform_source

LOCK_MARKER = "LOCK_CONTENT_MARKER_FOR_TEST"
LOCK_FILE = ".terraform.lock.hcl"
ROOT_TF = """terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source = "hashicorp/random"
    }
  }
}

provider "aws" {
  region = "eu-west-1"
}
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _root(tmp_path: Path, stack: str = "stacks/net", main: str = ROOT_TF) -> Path:
    root = tmp_path / "source"
    _write(root / stack / "main.tf", main)
    return root


def _meta(root: Path, stack: str) -> Any:
    result = discover_terraform_source(root)
    matches = [item for item in result.roots if item.stack == stack]
    assert len(matches) == 1, result.roots
    return matches[0]


def test_gap5_root_reports_the_version_constraint_and_the_provider_versions(tmp_path: Path) -> None:
    meta = _meta(_root(tmp_path), "stacks/net")

    assert meta.required_version == ">= 1.5.0"
    providers = {item.name: item.version for item in meta.providers}
    assert providers == {"aws": "~> 5.0", "random": None}
    assert meta.lock_file_present is False


def test_gap5_a_lock_file_is_reported_as_present_and_its_content_is_never_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path)
    _write(root / "stacks/net" / LOCK_FILE, f'provider "registry.terraform.io/hashicorp/aws" {{ # {LOCK_MARKER}\n}}\n')
    lock_path = (root / "stacks/net" / LOCK_FILE).resolve()
    original_read_text = Path.read_text
    original_read_bytes = Path.read_bytes
    original_open = Path.open

    def guarded_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if self.resolve() == lock_path:
            raise AssertionError("the lock file content must not be read")
        return original_read_text(self, *args, **kwargs)

    def guarded_read_bytes(self: Path) -> bytes:
        if self.resolve() == lock_path:
            raise AssertionError("the lock file content must not be read")
        return original_read_bytes(self)

    def guarded_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.resolve() == lock_path:
            raise AssertionError("the lock file content must not be opened")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)
    monkeypatch.setattr(Path, "open", guarded_open)

    meta = _meta(root, "stacks/net")

    assert meta.lock_file_present is True
    assert LOCK_MARKER not in repr(meta)


def test_gap5_a_lock_file_in_the_root_folder_is_detected(tmp_path: Path) -> None:
    root = _root(tmp_path, stack=".", main=ROOT_TF)
    _write(root / LOCK_FILE, "# lock\n")

    meta = _meta(root, ".")

    assert meta.lock_file_present is True


def test_gap5_a_lock_file_in_a_module_folder_does_not_mark_the_root(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _write(root / "modules/net" / LOCK_FILE, "# lock\n")

    meta = _meta(root, "stacks/net")

    assert meta.lock_file_present is False


def test_gap5_an_expression_version_is_not_reported(tmp_path: Path) -> None:
    main = """terraform {
  required_version = var.tf_version
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "${var.aws_version}"
    }
  }
}
"""
    meta = _meta(_root(tmp_path, main=main), "stacks/net")

    assert meta.required_version is None
    assert [(item.name, item.version) for item in meta.providers] == [("aws", None)]


def test_gap5_a_secret_shaped_version_is_not_reported(tmp_path: Path) -> None:
    secret_like = "AKIA" + "F" * 16  # built from parts: no credential-shaped literal in the repository
    main = f"""terraform {{
  required_version = "{secret_like}"
}}

provider "aws" {{
  region = "eu-west-1"
}}
"""
    meta = _meta(_root(tmp_path, main=main), "stacks/net")

    assert meta.required_version is None


def test_gap5_a_root_without_a_terraform_block_has_no_version_and_no_providers(tmp_path: Path) -> None:
    main = 'provider "aws" {\n  region = "eu-west-1"\n}\n'
    meta = _meta(_root(tmp_path, main=main), "stacks/net")

    assert meta.required_version is None
    assert [(item.name, item.version) for item in meta.providers] == [("aws", None)]


def test_gap5_a_lock_file_that_is_a_symbolic_link_is_not_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _root(tmp_path)
    _write(root / "stacks/net" / LOCK_FILE, "# lock\n")
    lock_path = (root / "stacks/net" / LOCK_FILE).resolve()
    original_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        # Symbolic links need a privilege this Windows host may not grant, so the link check is simulated on the lock
        # file only. Every other path is answered by the real filesystem.
        if self.resolve() == lock_path:
            return True
        return original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)

    meta = _meta(root, "stacks/net")

    assert meta.lock_file_present is False


def test_gap5_a_root_is_reported_once_for_each_root_stack(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _write(root / "stacks/app" / "main.tf", 'provider "aws" {\n  region = "eu-west-1"\n}\n')

    result = discover_terraform_source(root)

    assert sorted(item.stack for item in result.roots) == sorted(result.stacks)
