"""D04 pure rules (master 7.1): the freshness of an inventory row, exact identifier matching for the impact preview, and
the direct security-group references read from a Terraform source. No database, no network, no AWS call.

The source files are written by the tests into a temporary folder. They are benign fixtures, not generated Terraform.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest

from app.services.inventory import DECLARED_USERS_MAX_CHARS, _declared_users, _mentions, item_freshness

SEEN, NEWER = uuid.uuid4(), uuid.uuid4()


@pytest.mark.parametrize(
    ("latest_run_id", "status", "expected"),
    [
        (SEEN, "succeeded", ("current", None)),
        (SEEN, "partial", ("incomplete", "refresh_incomplete")),
        (SEEN, "failed", ("incomplete", "refresh_failed")),
        (NEWER, "failed", ("stale", "refresh_failed")),
        (NEWER, "partial", ("stale", "refresh_incomplete")),
        (NEWER, "succeeded", ("stale", "not_seen")),
        (None, None, ("stale", "no_finished_refresh")),
        (SEEN, "running", ("stale", "no_finished_refresh")),
    ],
)
def test_only_a_row_written_by_a_succeeded_latest_refresh_is_current(
    latest_run_id: uuid.UUID | None, status: str | None, expected: tuple[str, str | None]
) -> None:
    assert item_freshness(SEEN, latest_run_id, status) == expected


@pytest.mark.parametrize(
    ("value", "found"),
    [
        ("sg-0123456789abcdef0", True),
        (["sg-1111111111111111a", "sg-0123456789abcdef0"], True),
        ({"rules": [{"source_group_id": "sg-0123456789abcdef0"}]}, True),
        ("sg-1111111111111111a, sg-0123456789abcdef0", True),
        ("sg-0123456789abcdef01", False),  # a longer identifier is another group
        ("my-sg-0123456789abcdef0", False),
        ({"sg-0123456789abcdef0": "a key is not a value"}, False),
        (12, False),
        (None, False),
    ],
)
def test_an_identifier_matches_only_as_a_whole_value(value: Any, found: bool) -> None:
    assert _mentions(value, "sg-0123456789abcdef0") is found


def test_a_long_user_list_is_shortened_but_the_count_stays_true() -> None:
    users = [f"aws_instance.app_{index:04d}" for index in range(500)]
    stored = _declared_users(users)
    assert stored["used_by_count"] == "500"
    assert len(stored["used_by"]) <= DECLARED_USERS_MAX_CHARS
    assert all(user in users for user in stored["used_by"].split(","))  # no address is cut in the middle


ROOT_TF = """
provider "aws" {
  region = "us-east-1"
}
resource "aws_security_group" "web" {
  name        = "web"
  description = "text aws_security_group.quiet is not a reference"
  ingress {
    security_groups = [aws_security_group.web.id]
  }
}
resource "aws_security_group" "quiet" {
  name = "quiet"
}
resource "aws_instance" "a" {
  vpc_security_group_ids = [aws_security_group.web.id, data.aws_security_group.quiet.id]
}
resource "aws_db_instance" "db" {
  vpc_security_group_ids = concat([aws_security_group.web.id], var.more)
}
module "app" {
  source = "./modules/app"
  groups = [aws_security_group.web.id]
}
"""
MODULE_TF = """
variable "groups" {
  type = list(string)
}
resource "aws_security_group" "web" {
  name = "module-web"
}
resource "aws_instance" "b" {
  vpc_security_group_ids = [aws_security_group.web.id]
}
"""


def test_direct_security_group_references_are_read_as_addresses_only(tmp_path: Path) -> None:
    from app.discovery.terraform_source import discover_terraform_source

    (tmp_path / "modules" / "app").mkdir(parents=True)
    (tmp_path / "main.tf").write_text(ROOT_TF, encoding="utf-8")
    (tmp_path / "modules" / "app" / "main.tf").write_text(MODULE_TF, encoding="utf-8")

    result = discover_terraform_source(tmp_path)

    assert result.errors == []
    # The group itself, a data source and plain text are not users. A module's own group is a different group.
    assert result.security_group_users == {
        ".": {
            "aws_security_group.web": ("aws_db_instance.db", "aws_instance.a", "module.app"),
            "module.app.aws_security_group.web": ("module.app.aws_instance.b",),
        }
    }
