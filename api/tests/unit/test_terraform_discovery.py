"""Unit tests for read-only Terraform source discovery (phase 02d, D.3). No network, no database, no subprocess."""

import dataclasses
import os
from pathlib import Path

import pytest

from app.discovery import terraform_source
from app.discovery.terraform_source import DiscoveryError, discover_terraform_source, to_inventory_rows

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "terraform-sample"

ROOT_MAIN = """
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}
"""


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_link(link: Path, target: Path, *, is_dir: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """Create a real symbolic link. Where the host refuses symlinks (Windows without privilege), create a plain
    entry and make Path.is_symlink report it as a link, so the refusal path still runs."""
    try:
        os.symlink(target, link, target_is_directory=is_dir)
        return
    except OSError:
        pass
    if is_dir:
        link.mkdir()
    else:
        link.write_text("", encoding="utf-8")
    original_is_symlink = Path.is_symlink
    link_resolved = link.resolve()

    def fake_is_symlink(self: Path) -> bool:
        return self.resolve() == link_resolved or original_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)


def test_t_d3_01_root_stack_and_module_found() -> None:
    result = discover_terraform_source(SAMPLE)

    assert result.stacks == ["."]
    assert result.modules == ["modules/network"]


def test_t_d3_02_resource_addresses_listed() -> None:
    result = discover_terraform_source(SAMPLE)
    by_address = {record.address: record for record in result.resources}

    assert "aws_subnet.private" in by_address
    assert "module.network.aws_vpc.main" in by_address
    assert "module.network.aws_subnet.private" in by_address

    root_subnet = by_address["aws_subnet.private"]
    assert root_subnet.resource_type == "aws_subnet"
    assert root_subnet.name == "private"
    assert root_subnet.file == "main.tf"
    assert root_subnet.stack == "."

    module_subnet = by_address["module.network.aws_subnet.private"]
    assert module_subnet.file == "modules/network/main.tf"
    assert module_subnet.stack == "."


def test_t_d3_02_inventory_rows_carry_only_allowed_keys() -> None:
    rows = to_inventory_rows(discover_terraform_source(SAMPLE))
    row = next(r for r in rows if r["terraform_address"] == "aws_subnet.private")

    assert set(row) == {"resource_type", "name", "terraform_address", "status", "source", "identifier"}
    assert row["status"] == "terraform_defined"
    assert row["source"] == "terraform"
    assert row["identifier"] is None


def test_t_d3_03_variable_and_output_names_only() -> None:
    result = discover_terraform_source(SAMPLE)

    assert result.variables["."] == {
        "vpc_id": "string",
        "cidr_block": "string",
        "availability_zones": "list(string)",
        "tags": "map(string)",
    }
    assert result.outputs["."] == ["network_private_subnet_id", "sample_subnet_address"]

    dump = repr(dataclasses.asdict(result))
    leaked_values = ("vpc-mock-01", "10.0.0.0/16", "eu-west-1a", "sbe-mock-state-bucket", "cidrsubnet")
    for leaked in leaked_values:
        assert leaked not in dump


def test_t_d3_04_unparseable_file_is_reported_and_rest_still_parses() -> None:
    result = discover_terraform_source(SAMPLE)

    assert [e.path for e in result.errors] == ["broken/broken.tf"]
    assert result.errors[0].message.startswith("HCL syntax error")
    assert result.stacks == ["."]
    assert result.modules == ["modules/network"]
    assert "module.network.aws_subnet.private" in {r.address for r in result.resources}


def test_t_d3_05_module_source_escaping_root_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    _write(tmp_path, "outside/main.tf", 'resource "aws_s3_bucket" "escaped" {}\n')
    _write(source, "main.tf", ROOT_MAIN + 'module "escape" {\n  source = "../outside"\n}\n')

    read_paths: list[Path] = []
    original_read = terraform_source._read_source_text

    def recording_read(root: Path, path: Path) -> str:
        read_paths.append(path.resolve())
        return original_read(root, path)

    monkeypatch.setattr(terraform_source, "_read_source_text", recording_read)
    result = discover_terraform_source(source)

    assert result.stacks == ["."]
    assert result.modules == []
    assert DiscoveryError(path="main.tf", message="module source escapes source root") in result.errors
    assert "aws_s3_bucket" not in repr(dataclasses.asdict(result))
    source_resolved = source.resolve()
    assert read_paths, "the root stack should have been read"
    assert all(p.is_relative_to(source_resolved) for p in read_paths)


def test_t_d3_05_symlinked_module_directory_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    outside = tmp_path / "outside"
    _write(outside, "main.tf", 'resource "aws_s3_bucket" "escaped" {}\n')
    _write(source, "main.tf", ROOT_MAIN + 'module "linked" {\n  source = "./linked"\n}\n')
    _make_link(source / "linked", outside, is_dir=True, monkeypatch=monkeypatch)

    result = discover_terraform_source(source)

    assert result.modules == []
    assert any(e.path == "main.tf" and "symbolic link" in e.message for e in result.errors)
    assert any(e.path == "linked" and "symbolic link" in e.message for e in result.errors)
    assert "aws_s3_bucket" not in repr(dataclasses.asdict(result))


def test_t_d3_05_symlinked_tf_file_is_not_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    outside = tmp_path / "outside.tf"
    outside.write_text('resource "aws_s3_bucket" "escaped" {}\n', encoding="utf-8")
    _write(source, "main.tf", ROOT_MAIN)
    _make_link(source / "leak.tf", outside, is_dir=False, monkeypatch=monkeypatch)

    result = discover_terraform_source(source)

    assert DiscoveryError(path="leak.tf", message="symbolic link refused") in result.errors
    assert "aws_s3_bucket" not in repr(dataclasses.asdict(result))


def test_secret_looking_identifier_is_refused(tmp_path: Path) -> None:
    # Built by concatenation so the committed source never contains a key-shaped literal.
    fake_key_id = "AKIA" + "ABCDEFGHIJKLMNOP"
    _write(tmp_path, "main.tf", ROOT_MAIN + f'resource "aws_subnet" "{fake_key_id}" {{}}\n')

    result = discover_terraform_source(tmp_path)

    assert result.resources == []
    assert DiscoveryError(path="main.tf", message="name refused: looks like a secret") in result.errors
    assert fake_key_id not in repr(dataclasses.asdict(result))


def test_complex_variable_type_is_reduced_to_its_head(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "main.tf",
        ROOT_MAIN + 'variable "settings" {\n  type = object({ name = string, size = number })\n}\n',
    )

    result = discover_terraform_source(tmp_path)

    assert result.variables["."] == {"settings": "object"}


def test_module_cycle_is_reported_not_followed(tmp_path: Path) -> None:
    _write(tmp_path, "main.tf", ROOT_MAIN + 'module "self" {\n  source = "./"\n}\n')

    result = discover_terraform_source(tmp_path)

    assert result.stacks == ["."]
    assert DiscoveryError(path="main.tf", message="module call cycle refused") in result.errors


def test_missing_root_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        discover_terraform_source(tmp_path / "does-not-exist")


def test_attribute_values_never_reach_the_result(tmp_path: Path) -> None:
    value = "not-a-real-value-123"
    _write(tmp_path, "main.tf", ROOT_MAIN + f'resource "aws_subnet" "private" {{\n  cidr_block = "{value}"\n}}\n')

    result = discover_terraform_source(tmp_path)

    assert [r.address for r in result.resources] == ["aws_subnet.private"]
    assert value not in repr(dataclasses.asdict(result))
    assert value not in repr(to_inventory_rows(result))


def test_T_D01_planted_terraform_tfstate_is_never_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    marker = "tfstate-must-not-be-read-marker"
    _write(tmp_path, "main.tf", ROOT_MAIN + 'resource "aws_subnet" "private" {}\n')
    state = tmp_path / "terraform.tfstate"
    state.write_text(f'{{"secret": "{marker}"}}\n', encoding="utf-8")
    backup = tmp_path / "terraform.tfstate.backup"
    backup.write_text(f'{{"secret": "{marker}-backup"}}\n', encoding="utf-8")

    opened: list[Path] = []
    original_read = terraform_source._read_source_text

    def recording_read(root: Path, path: Path) -> str:
        opened.append(path.resolve())
        return original_read(root, path)

    monkeypatch.setattr(terraform_source, "_read_source_text", recording_read)
    original_open = Path.open

    def tracking_open(self: Path, *args: object, **kwargs: object) -> object:
        opened.append(self.resolve())
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", tracking_open)
    result = discover_terraform_source(tmp_path)

    assert [r.address for r in result.resources] == ["aws_subnet.private"]
    dump = repr(dataclasses.asdict(result))
    assert marker not in dump
    assert marker + "-backup" not in dump
    assert all("tfstate" not in path.name for path in opened)
    with pytest.raises(terraform_source._RefusedPathError, match="Terraform state"):
        terraform_source._read_source_text(tmp_path.resolve(), state)


def test_T_D01_two_project_sources_do_not_bleed(tmp_path: Path) -> None:
    source_a = tmp_path / "project-a"
    source_b = tmp_path / "project-b"
    _write(source_a, "main.tf", ROOT_MAIN + 'resource "aws_subnet" "east_subnet" {}\n')
    _write(source_b, "main.tf", ROOT_MAIN + 'resource "aws_subnet" "west_subnet" {}\n')

    result_a = discover_terraform_source(source_a)
    result_b = discover_terraform_source(source_b)

    assert [r.address for r in result_a.resources] == ["aws_subnet.east_subnet"]
    assert [r.address for r in result_b.resources] == ["aws_subnet.west_subnet"]
