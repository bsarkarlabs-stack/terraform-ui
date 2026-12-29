"""Discovery runs and inventory items (phase 02d, D.5). SQLAlchemy Core objects on the shared metadata, so Alembic
autogenerate and the migration round-trip test see them. The migration is api/migrations/versions/0004_discovery.py.

Rules encoded here: project_id on every row; the scope keys (project, target, account reference, region) stored on
every row; composite foreign keys so a row cannot point into another project; CHECK on every enumerated status; a
run is idempotent per (project, idempotency key). Items keep the three D.4 status fields separate.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.db.schema import metadata

RUN_KINDS = ("aws",)
RUN_STATUSES = ("running", "succeeded", "failed", "partial")
RESOURCE_TYPES = (
    "vpc",
    "subnet",
    "security_group",
    "route_table",
    "ami",
    "instance",
    "instance_profile",
    "key_pair",  # GAP-6, migration 0004g. Instance types are a reference catalog (terraform_instance_types), not here.
)
SOURCE_STATUSES = ("ok", "partial", "failed", "not_run", "pending")
DEPLOYMENT_STATUSES = ("deployed", "not_deployed", "unknown", "not_verified", "pending")
OWNERSHIP_STATUSES = ("managed", "unmanaged", "unknown", "not_verified", "pending")
ATTRIBUTES_LIMIT_BYTES = 4096
# D.7: a Terraform source revision is the 40-hex commit of the source that defines the item. Checked before storing.
SOURCE_REVISION_PATTERN = "^[0-9a-f]{40}$"
REFERENCE_MODES = ("direct", "config_only")


def _in(table: str, column: str, values: tuple[str, ...]) -> CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({quoted})", name=f"ck_{table}_{column}")


def _id() -> Column[Any]:
    return Column("id", cast(Any, Uuid), primary_key=True, server_default=text("gen_random_uuid()"))


def _created() -> Column[Any]:
    return Column("created_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()"))


def _project() -> Column[Any]:
    return Column("project_id", cast(Any, Uuid), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)


discovery_runs = Table(
    "discovery_runs",
    metadata,
    _id(),
    _project(),
    Column("target_id", cast(Any, Uuid), nullable=False),
    Column("account_ref", String(120), nullable=False),  # opaque reference, never the 12-digit account ID
    Column("region", String(64), nullable=False),  # region label
    Column("kind", String(16), nullable=False),
    Column("status", String(16), nullable=False),
    Column("error_code", String(64), nullable=True),  # short code only, never a message
    Column("idempotency_key", String(128), nullable=False),
    Column("requested_by", String(64), nullable=False),  # login, for the audit trail
    Column("item_count", Integer, nullable=False, server_default="0"),
    Column("started_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()")),
    Column("finished_at", cast(Any, DateTime(timezone=True)), nullable=True),
    _created(),
    ForeignKeyConstraint(
        ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_discovery_runs_target"
    ),
    UniqueConstraint("project_id", "idempotency_key", name="uq_discovery_runs_project_key"),
    UniqueConstraint("id", "project_id", name="uq_discovery_runs_id_project"),
    UniqueConstraint("id", "target_id", name="uq_discovery_runs_id_target"),
    CheckConstraint(
        "(status = 'running' AND finished_at IS NULL) OR (status <> 'running' AND finished_at IS NOT NULL)",
        name="ck_discovery_runs_finished",
    ),
    CheckConstraint("item_count >= 0", name="ck_discovery_runs_item_count"),
    _in("discovery_runs", "kind", RUN_KINDS),
    _in("discovery_runs", "status", RUN_STATUSES),
    Index("ix_discovery_runs_project_target_started", "project_id", "target_id", "started_at"),
)

inventory_items = Table(
    "inventory_items",
    metadata,
    _id(),
    _project(),
    Column("target_id", cast(Any, Uuid), nullable=False),
    Column("account_ref", String(120), nullable=False),
    Column("region", String(64), nullable=False),
    Column("stack", String(200), nullable=True),  # Terraform stack, when a declaration matches (D.3 not wired yet)
    Column("terraform_address", String(300), nullable=True),
    Column("resource_type", String(32), nullable=False),
    Column("identifier", String(128), nullable=False),  # the cloud resource identifier
    Column("name", String(256), nullable=True),  # a hint (Name tag or name), never identity
    Column("source_status", String(16), nullable=False),
    Column("deployment_status", String(16), nullable=False),
    Column("ownership_status", String(16), nullable=False),
    Column("attributes", cast(Any, JSONB), nullable=False, server_default=text("'{}'::jsonb")),
    Column("observed_run_id", cast(Any, Uuid), nullable=False),
    Column("observed_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()")),
    Column("source_revision", String(40), nullable=True),  # D.3/D.7: commit of the Terraform source (40-hex)
    _created(),
    ForeignKeyConstraint(
        ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_inventory_items_target"
    ),
    ForeignKeyConstraint(
        ["observed_run_id", "project_id"],
        ["discovery_runs.id", "discovery_runs.project_id"],
        name="fk_inventory_items_run",
    ),
    # R2: the observing run must be a run of the item's own target, not only of its project.
    ForeignKeyConstraint(
        ["observed_run_id", "target_id"],
        ["discovery_runs.id", "discovery_runs.target_id"],
        name="fk_inventory_items_run_target",
    ),
    UniqueConstraint("target_id", "resource_type", "identifier", name="uq_inventory_items_target_identifier"),
    UniqueConstraint("id", "project_id", name="uq_inventory_items_id_project"),
    UniqueConstraint("id", "target_id", name="uq_inventory_items_id_target"),
    CheckConstraint(
        f"pg_column_size(attributes) <= {ATTRIBUTES_LIMIT_BYTES}", name="ck_inventory_items_attributes_size"
    ),
    _in("inventory_items", "resource_type", RESOURCE_TYPES),
    _in("inventory_items", "source_status", SOURCE_STATUSES),
    _in("inventory_items", "deployment_status", DEPLOYMENT_STATUSES),
    _in("inventory_items", "ownership_status", OWNERSHIP_STATUSES),
    CheckConstraint(
        f"source_revision IS NULL OR source_revision ~ '{SOURCE_REVISION_PATTERN}'",
        name="ck_inventory_items_source_revision",
    ),
    Index("ix_inventory_items_project_target", "project_id", "target_id"),
)

# D.7: a modify request references an existing resource by an inventory item of the same project and target. The
# reference is its own row (requests is not changed): the item id and the discovery run that observed the item, so a
# stale reference stays visible after later runs. One reference per request.
request_inventory_refs = Table(
    "request_inventory_refs",
    metadata,
    _id(),
    _project(),
    Column("request_id", cast(Any, Uuid), nullable=False),
    Column("target_id", cast(Any, Uuid), nullable=False),
    Column("item_id", cast(Any, Uuid), nullable=False),
    # direct: the run that observed the deployed item. config_only: NULL, the source identity below is stored instead.
    Column("observed_run_id", cast(Any, Uuid), nullable=True),
    Column("reference_mode", String(16), nullable=False, server_default=text("'direct'")),
    Column("repository_ref", String(200), nullable=True),  # owner/name, config_only only
    Column("stack", String(200), nullable=True),  # config_only only
    Column("terraform_address", String(300), nullable=True),  # config_only only
    Column("source_revision", String(40), nullable=True),  # config_only only
    _created(),
    CheckConstraint("reference_mode IN ('direct', 'config_only')", name="ck_request_inventory_refs_reference_mode"),
    CheckConstraint(
        "(reference_mode = 'direct' AND observed_run_id IS NOT NULL) OR "
        "(reference_mode = 'config_only' AND observed_run_id IS NULL AND repository_ref IS NOT NULL "
        "AND stack IS NOT NULL AND terraform_address IS NOT NULL "
        f"AND source_revision IS NOT NULL AND source_revision ~ '{SOURCE_REVISION_PATTERN}')",
        name="ck_request_inventory_refs_shape",
    ),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_request_inventory_refs_request"
    ),
    ForeignKeyConstraint(
        ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_request_inventory_refs_target"
    ),
    ForeignKeyConstraint(
        ["item_id", "project_id"],
        ["inventory_items.id", "inventory_items.project_id"],
        name="fk_request_inventory_refs_item",
    ),
    ForeignKeyConstraint(
        ["observed_run_id", "project_id"],
        ["discovery_runs.id", "discovery_runs.project_id"],
        name="fk_request_inventory_refs_run",
    ),
    # R2: the request, item and run must all belong to the reference's own target, not only to its project.
    ForeignKeyConstraint(
        ["request_id", "target_id"],
        ["requests.id", "requests.target_id"],
        name="fk_request_inventory_refs_request_target",
    ),
    ForeignKeyConstraint(
        ["item_id", "target_id"],
        ["inventory_items.id", "inventory_items.target_id"],
        name="fk_request_inventory_refs_item_target",
    ),
    ForeignKeyConstraint(
        ["observed_run_id", "target_id"],
        ["discovery_runs.id", "discovery_runs.target_id"],
        name="fk_request_inventory_refs_run_target",
    ),
    UniqueConstraint("request_id", "project_id", name="uq_request_inventory_refs_request"),
)

# GAP-5 (architecture review): Terraform root metadata, one row per target and root stack, refreshed by each run that
# reads the source. The lock file is recorded as present or absent only; its content, state and plan are never stored.
terraform_roots = Table(
    "terraform_roots",
    metadata,
    _id(),
    # Named FK: migration 0004f creates fk_terraform_roots_project (the constraint name must match the migration).
    Column(
        "project_id",
        cast(Any, Uuid),
        ForeignKey("projects.id", ondelete="RESTRICT", name="fk_terraform_roots_project"),
        nullable=False,
    ),
    Column("target_id", cast(Any, Uuid), nullable=False),
    Column("stack", String(200), nullable=False),  # the root folder relative to the source ("." for the root)
    Column("required_version", String(64), nullable=True),  # a literal constraint only, never an expression
    Column("providers", cast(Any, JSONB), nullable=False, server_default=text("'[]'::jsonb")),  # [{name, version}]
    Column("lock_file_present", Boolean, nullable=False),
    Column("source_revision", String(40), nullable=True),  # the 40-hex commit of the source (D.7)
    Column("observed_run_id", cast(Any, Uuid), nullable=False),
    Column("observed_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()")),
    _created(),
    ForeignKeyConstraint(
        ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_terraform_roots_target"
    ),
    ForeignKeyConstraint(
        ["observed_run_id", "project_id"],
        ["discovery_runs.id", "discovery_runs.project_id"],
        name="fk_terraform_roots_run",
    ),
    # R2: the observing run must be a run of the root's own target.
    ForeignKeyConstraint(
        ["observed_run_id", "target_id"],
        ["discovery_runs.id", "discovery_runs.target_id"],
        name="fk_terraform_roots_run_target",
    ),
    UniqueConstraint("project_id", "target_id", "stack", name="uq_terraform_roots_target_stack"),
    CheckConstraint("jsonb_typeof(providers) = 'array'", name="ck_terraform_roots_providers_array"),
    CheckConstraint("pg_column_size(providers) <= 16384", name="ck_terraform_roots_providers_size"),
    CheckConstraint(
        f"source_revision IS NULL OR source_revision ~ '{SOURCE_REVISION_PATTERN}'",
        name="ck_terraform_roots_source_revision",
    ),
)

# GAP-6 rework (owner approval): regional instance types are a reference catalog, not deployed inventory. The catalog
# is not project data: DescribeInstanceTypes returns what a region offers, not what an account owns, so these tables
# have no project_id and no link to inventory_items. Searches are paginated; a refresh is at most once per 24 hours
# per region (instance_type_refresh_state); a failed refresh keeps the last good rows and marks them stale.
instance_type_catalog = Table(
    "instance_type_catalog",
    metadata,
    _id(),
    Column("region", String(64), nullable=False),  # region label
    Column("name", String(64), nullable=False),  # e.g. t3.micro
    Column("family", String(32), nullable=False),  # the part before the first dot, e.g. t3
    Column("current_generation", Boolean, nullable=False, server_default=text("true")),
    Column("stale", Boolean, nullable=False, server_default=text("false")),
    Column("observed_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()")),
    _created(),
    UniqueConstraint("region", "name", name="uq_instance_type_catalog_region_name"),
    CheckConstraint("char_length(family) BETWEEN 1 AND 32", name="ck_instance_type_catalog_family_len"),
    Index("ix_instance_type_catalog_region_family", "region", "family"),
)

instance_type_refresh_state = Table(
    "instance_type_refresh_state",
    metadata,
    Column("region", String(64), primary_key=True),
    Column("last_attempt_at", cast(Any, DateTime(timezone=True)), nullable=True),
    Column("last_success_at", cast(Any, DateTime(timezone=True)), nullable=True),
    Column("status", String(16), nullable=False, server_default=text("'never'")),
    Column("error_code", String(64), nullable=True),  # short code only, never a message
    CheckConstraint("status IN ('never', 'fresh', 'stale')", name="ck_instance_type_refresh_state_status"),
)
