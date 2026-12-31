"""Models match migrations 0004d to 0006 (Stage E, E.0). No database: the expected columns and constraint names are
written from the migration files, which are the source of truth. The same check against a migrated PostgreSQL schema
is tests/db/test_schema_matches_migrations.py (it needs a database and is skipped without one)."""

from __future__ import annotations

from sqlalchemy import Table

from app.db.inventory import (
    RESOURCE_TYPES,
    instance_type_catalog,
    instance_type_refresh_state,
    inventory_items,
    terraform_roots,
)
from app.db.schema import agent_enrollments, agent_sessions, metadata, stacks

EXPECTED_COLUMNS: dict[str, set[str]] = {
    # 0004d (source), 0005 (expires_at, revoked_at, revoked_reason), 0006 (credential_digest)
    "agent_sessions": {
        "id",
        "project_id",
        "agent_id",
        "execution_mode",
        "source",
        "status",
        "last_heartbeat_at",
        "ended_at",
        "expires_at",
        "revoked_at",
        "revoked_reason",
        "credential_digest",
        "created_at",
    },
    # 0005 (E0-3)
    "agent_enrollments": {
        "id",
        "project_id",
        "code_digest",
        "credential_digest",  # 0033
        "created_by_user_id",
        "created_at",
        "expires_at",
        "used_at",
        "used_by_agent_session_id",
    },
    # 0004f (GAP-5)
    "terraform_roots": {
        "id",
        "project_id",
        "target_id",
        "stack",
        "required_version",
        "providers",
        "lock_file_present",
        "source_revision",
        "observed_run_id",
        "observed_at",
        "created_at",
    },
    # 0004h (GAP-6 rework)
    "instance_type_catalog": {
        "id",
        "region",
        "name",
        "family",
        "current_generation",
        "stale",
        "observed_at",
        "created_at",
    },
    "instance_type_refresh_state": {"region", "last_attempt_at", "last_success_at", "status", "error_code"},
}

# Named constraints and indexes that the migrations create (a subset check: the model may hold more).
EXPECTED_NAMES: dict[str, set[str]] = {
    "agent_sessions": {"ck_agent_sessions_revoked_pair", "ck_agent_sessions_digest", "uq_agent_sessions_credential"},
    "agent_enrollments": {
        "fk_agent_enrollments_project",
        "fk_agent_enrollments_user",
        "fk_agent_enrollments_session_project",
        "ck_agent_enrollments_digest_len",
        "ck_agent_enrollments_used_pair",
        "ix_agent_enrollments_project",
    },
    "stacks": {"uq_stacks_project_state_key"},  # 0004e (GAP-4)
    "terraform_roots": {
        "fk_terraform_roots_project",
        "fk_terraform_roots_target",
        "fk_terraform_roots_run",
        "uq_terraform_roots_target_stack",
        "ck_terraform_roots_providers_array",
        "ck_terraform_roots_providers_size",
        "ck_terraform_roots_source_revision",
    },
    "instance_type_catalog": {
        "uq_instance_type_catalog_region_name",
        "ck_instance_type_catalog_family_len",
        "ix_instance_type_catalog_region_family",
    },
    "instance_type_refresh_state": {"ck_instance_type_refresh_state_status"},
    "inventory_items": {"ck_inventory_items_resource_type"},  # 0004g, replaced by 0004h
}

# 0004h: the final resource type set (0004g added key_pair; 0004h removed instance_type).
MIGRATED_RESOURCE_TYPES = (
    "vpc",
    "subnet",
    "security_group",
    "route_table",
    "ami",
    "instance",
    "instance_profile",
    "key_pair",
)


def _tables() -> dict[str, Table]:
    return {
        "agent_sessions": agent_sessions,
        "agent_enrollments": agent_enrollments,
        "stacks": stacks,
        "terraform_roots": terraform_roots,
        "instance_type_catalog": instance_type_catalog,
        "instance_type_refresh_state": instance_type_refresh_state,
        "inventory_items": inventory_items,
    }


def _names(table: Table) -> set[str]:
    names = [constraint.name for constraint in table.constraints] + [index.name for index in table.indexes]
    return {name for name in names if isinstance(name, str)}


def test_new_and_changed_tables_have_the_migrated_columns() -> None:
    for name, columns in EXPECTED_COLUMNS.items():
        assert {column.name for column in metadata.tables[name].columns} == columns, name


def test_migrated_constraints_and_indexes_are_modelled() -> None:
    for name, expected in EXPECTED_NAMES.items():
        missing = expected - _names(_tables()[name])
        assert not missing, f"{name} is missing {sorted(missing)}"


def test_agent_session_columns_match_the_migration_nullability() -> None:
    assert agent_sessions.c.expires_at.nullable is False  # 0005: NOT NULL with a 12-hour default
    assert agent_sessions.c.revoked_at.nullable is True  # 0005: set together with revoked_reason
    assert agent_sessions.c.revoked_reason.nullable is True
    assert agent_sessions.c.credential_digest.nullable is True  # 0006: NULL for Stage B sessions
    assert agent_sessions.c.source.nullable is False  # 0004d


def test_resource_types_match_the_final_migrated_check() -> None:
    assert tuple(RESOURCE_TYPES) == MIGRATED_RESOURCE_TYPES
    assert "instance_type" not in RESOURCE_TYPES  # 0004h removed it from inventory
