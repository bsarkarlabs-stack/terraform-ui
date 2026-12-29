"""GAP-5 persistence on real PostgreSQL 16 (architecture review, 29 Dec 2026): a discovery run stores the Terraform root
metadata of each root stack, through the runtime role (sbe_app) and in the same run as the inventory.

The source is a temporary folder written by the test. The lock file carries a marker that must never be stored. The
AWS collector is a stub: no AWS call, no git process, no Terraform state or plan.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, insert, select

from app.db.inventory import discovery_runs, terraform_roots
from app.integrations.aws_discovery import AwsDiscoveryResult, CollectorOutcome
from app.services.inventory import execute_run
from tests.db.helpers import new_target, uid
from tests.db.stage_b_support import make_project

LOCK_MARKER = "LOCK_CONTENT_MARKER_FOR_TEST"
REVISION = "0123456789abcdef0123456789abcdef01234567"
ROOT_TF = """terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "eu-west-1"
}
"""


def _source(tmp_path: Path) -> Path:
    root = tmp_path / f"source-{uid()}"
    (root / "stacks" / "net").mkdir(parents=True)
    (root / "stacks" / "net" / "main.tf").write_text(ROOT_TF, encoding="utf-8")
    git = root / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git / "refs" / "heads" / "main").write_text(REVISION + "\n", encoding="utf-8")
    return root


def _run(engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID) -> uuid.UUID:
    with engine.begin() as conn:
        run_id = conn.execute(
            insert(discovery_runs)
            .values(
                project_id=project_id,
                target_id=target_id,
                account_ref="ref-gap5",
                region="us-east-1",
                kind="aws",
                status="running",
                idempotency_key=f"gap5-{uid()}",
                requested_by="seed",
                item_count=0,
                started_at=datetime.now(UTC),
            )
            .returning(discovery_runs.c.id)
        ).scalar_one()
    return uuid.UUID(str(run_id))


def _collector(read_role_ref: str | None, region: str) -> AwsDiscoveryResult:
    outcomes = (CollectorOutcome("vpc", True, 1, 0, None),)
    return AwsDiscoveryResult(status="succeeded", error_code=None, items=(), outcomes=outcomes)


def _discover(engine: Engine, project_id: uuid.UUID, target_id: uuid.UUID, root: Path | None) -> uuid.UUID:
    run_id = _run(engine, project_id, target_id)
    execute_run(engine, run_id, collect=_collector, source=lambda: root)
    return run_id


def _roots(engine: Engine, target_id: uuid.UUID) -> dict[str, Any]:
    with engine.connect() as conn:
        rows = conn.execute(select(terraform_roots).where(terraform_roots.c.target_id == target_id)).all()
    return {row.stack: row for row in rows}


def test_gap5_a_run_stores_the_root_metadata_and_presence_of_the_lock_file_only(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    with app_engine.begin() as conn:
        target_id = new_target(conn, project["id"])
    root = _source(tmp_path)
    (root / "stacks" / "net" / ".terraform.lock.hcl").write_text(
        f'provider "registry.terraform.io/hashicorp/aws" {{ # {LOCK_MARKER}\n}}\n', encoding="utf-8"
    )

    run_id = _discover(app_engine, project["id"], target_id, root)

    row = _roots(app_engine, target_id)["stacks/net"]
    assert row.required_version == ">= 1.5.0"
    assert row.providers == [{"name": "aws", "version": "~> 5.0"}]
    assert row.lock_file_present is True
    assert row.source_revision == REVISION
    assert row.observed_run_id == run_id
    stored = json.dumps(
        {"required_version": row.required_version, "providers": row.providers, "lock": row.lock_file_present}
    )
    assert LOCK_MARKER not in stored


def test_gap5_a_later_run_refreshes_the_row_and_shows_a_removed_lock_file_as_absent(
    app_engine: Engine, tmp_path: Path
) -> None:
    project = make_project(app_engine)
    with app_engine.begin() as conn:
        target_id = new_target(conn, project["id"])
    root = _source(tmp_path)
    lock = root / "stacks" / "net" / ".terraform.lock.hcl"
    lock.write_text("# lock\n", encoding="utf-8")
    _discover(app_engine, project["id"], target_id, root)
    lock.unlink()

    second = _discover(app_engine, project["id"], target_id, root)

    rows = _roots(app_engine, target_id)
    assert list(rows) == ["stacks/net"], "one row per root stack, updated in place"
    assert rows["stacks/net"].lock_file_present is False
    assert rows["stacks/net"].observed_run_id == second


def test_gap5_a_run_without_a_source_stores_no_root_metadata(app_engine: Engine) -> None:
    project = make_project(app_engine)
    with app_engine.begin() as conn:
        target_id = new_target(conn, project["id"])

    _discover(app_engine, project["id"], target_id, None)

    assert _roots(app_engine, target_id) == {}
