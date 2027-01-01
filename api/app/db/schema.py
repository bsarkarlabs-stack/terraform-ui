"""Stage B database schema (SQLAlchemy Core). Mirrors docs/design/database.md section 3.

Rules encoded here: project_id on every business table; composite foreign keys (parent_id, project_id)
so a row cannot point into another project; CHECK on every enumerated value; partial unique indexes for
one open job, one active attempt, one active lease and one open identical request.

The migration (api/migrations/versions/0002_stage_b_schema.py) is generated from this metadata and then
extended by hand with the append-only triggers and the runtime grants.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.domain.agent_source import AGENT_SOURCES, DEFAULT_SOURCE
from app.domain.environment_types import STORED_ENVIRONMENTS
from app.domain.request_state import RequestState

metadata = MetaData()

# --- enumerations (also listed in the CHECK constraints) ---------------------------------------
ROLES = ("viewer", "requester", "approver", "auditor", "admin")
# Environment TYPE values (app/domain/environment_types.py). "other" is the legacy value of rows written before 0037.
ENVIRONMENTS = STORED_ENVIRONMENTS
STATUS_ACTIVE_DISABLED = ("active", "disabled")
CONNECTION_STATUS = ("unverified", "verified", "failed")
REPO_PROVIDERS = ("github",)
REPO_STATUS = ("unverified", "active", "disabled")
AGENT_STATUS = ("active", "disabled")
EXECUTION_MODES = ("manual_ide", "background_agent")
SESSION_STATUS = ("active", "lost", "closed")
ORIGINS = ("dashboard", "cursor")
OPERATIONS = ("create", "modify")
REQUEST_STATES = tuple(state.value for state in RequestState)
ACTOR_TYPES = ("user", "agent", "system")
JOB_STATUS = ("queued", "running", "succeeded", "failed", "cancelled")
JOB_FINISHED = ("succeeded", "failed", "cancelled")
ATTEMPT_STATUS = ("claimed", "running", "succeeded", "failed", "expired", "released", "cancelled")
ATTEMPT_ENDED = ("succeeded", "failed", "expired", "released", "cancelled")
VALIDATION_STATUS = ("not_run", "passed", "failed")
AUDIT_OUTCOMES = ("allowed", "denied", "error")
EVENT_TYPES = (
    "request.created",
    "request.claimed",
    "request.progress",
    "request.diff_submitted",
    "request.released",
    "request.failed",
    "request.retry_queued",
    "job.created",
    "attempt.started",
    "attempt.finished",
    "lease.expired",
    "agent.connected",
    "agent.closed",
    "agent.lost",
    "inventory.updated",  # D.8: a discovery run finished; project-scoped, payload has no AWS values
)
PAYLOAD_LIMIT_BYTES = 2048
VALIDATION_RESULTS = ("passed", "failed", "unavailable")  # a missing tool is "unavailable", never "passed"
CHECK_MODES = ("real", "simulated")
RUN_KINDS = ("plan", "apply", "verify")
RUN_ACTIVE = ("queued", "running")
RUN_FINISHED = ("succeeded", "failed", "uncertain", "cancelled")
APPROVAL_DECISIONS = ("approved", "rejected")
SUMMARY_LIMIT_BYTES = 8192
OPEN_REQUEST_STATES = tuple(s for s in REQUEST_STATES if s not in ("Completed", "Rejected"))


def _in(table: str, column: str, values: tuple[str, ...]) -> CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({quoted})", name=f"ck_{table}_{column}")


def _id() -> Column[Any]:
    # SQLAlchemy's type stubs reject the bare Uuid/DateTime classes here; the runtime types are correct.
    return Column("id", cast(Any, Uuid), primary_key=True, server_default=text("gen_random_uuid()"))


def _created() -> Column[Any]:
    return Column("created_at", cast(Any, DateTime(timezone=True)), nullable=False, server_default=text("now()"))


def _project(name: str = "project_id") -> Column[Any]:
    return Column(name, cast(Any, Uuid), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)


def _str(length: int) -> String:
    return String(length)


# --- identity and scope -----------------------------------------------------------------------
users = Table(
    "users",
    metadata,
    _id(),
    Column("login", _str(64), nullable=False, unique=True),
    Column("display_name", _str(120), nullable=False),
    Column("status", _str(16), nullable=False, server_default="active"),
    # Stage C: only a platform admin may create projects. Not assignable through any API route.
    Column("platform_admin", Boolean, nullable=False, server_default=text("false")),
    _created(),
    _in("users", "status", STATUS_ACTIVE_DISABLED),
)

projects = Table(
    "projects",
    metadata,
    _id(),
    Column("slug", _str(64), nullable=False, unique=True),
    Column("name", _str(120), nullable=False),
    Column("description", _str(500), nullable=False, server_default=""),
    Column("policy_label", _str(64), nullable=False, server_default="standard"),
    Column("status", _str(16), nullable=False, server_default="active"),
    Column("mcp_enabled", Boolean, nullable=False, server_default=text("false")),
    Column("workspace_mode", _str(16), nullable=False, server_default="isolated"),
    _created(),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    _in("projects", "status", ("active", "archived")),
    _in("projects", "workspace_mode", ("isolated", "worktree")),
    CheckConstraint("char_length(policy_label) BETWEEN 1 AND 64", name="ck_projects_policy_label_len"),
)

project_memberships = Table(
    "project_memberships",
    metadata,
    _id(),
    _project(),
    Column("user_id", Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("role", _str(16), nullable=False),
    _created(),
    UniqueConstraint("project_id", "user_id", name="uq_project_memberships_project_user"),
    _in("project_memberships", "role", ROLES),
)

aws_accounts = Table(
    "aws_accounts",
    metadata,
    _id(),
    _project(),
    Column("label", _str(120), nullable=False),
    Column("environment", _str(16), nullable=False),
    Column("account_ref", _str(120), nullable=False),  # opaque reference, never the 12-digit account ID
    Column("read_role_ref", _str(120), nullable=True),  # reference name only, never an ARN
    Column("connection_status", _str(16), nullable=False, server_default="unverified"),
    Column("status", _str(16), nullable=False, server_default="active"),
    _created(),
    UniqueConstraint("project_id", "label", name="uq_aws_accounts_project_label"),
    UniqueConstraint("id", "project_id", name="uq_aws_accounts_id_project"),
    _in("aws_accounts", "environment", ENVIRONMENTS),
    _in("aws_accounts", "connection_status", CONNECTION_STATUS),
    _in("aws_accounts", "status", STATUS_ACTIVE_DISABLED),
)

targets = Table(
    "targets",
    metadata,
    _id(),
    _project(),
    Column("aws_account_id", Uuid, nullable=True),
    Column("key", _str(64), nullable=False),
    Column("label", _str(120), nullable=False),
    Column("environment", _str(16), nullable=False),
    Column("environment_name", _str(64), nullable=True),  # customer-defined name; NULL reads as the key (0037)
    Column("region_label", _str(64), nullable=False),
    Column("branch", _str(120), nullable=False, server_default="main"),
    Column("state_key_ref", _str(120), nullable=True),  # reference name only, never the state
    Column("status", _str(16), nullable=False, server_default="active"),
    _created(),
    UniqueConstraint("project_id", "key", name="uq_targets_project_key"),
    UniqueConstraint("id", "project_id", name="uq_targets_id_project"),
    ForeignKeyConstraint(
        ["aws_account_id", "project_id"],
        ["aws_accounts.id", "aws_accounts.project_id"],
        name="fk_targets_account_project",
    ),
    _in("targets", "environment", ENVIRONMENTS),
    CheckConstraint(
        "environment_name IS NULL OR char_length(environment_name) BETWEEN 1 AND 64",
        name="ck_targets_environment_name_len",
    ),
    _in("targets", "status", STATUS_ACTIVE_DISABLED),
)

target_memberships = Table(
    "target_memberships",
    metadata,
    _id(),
    _project(),
    Column("target_id", Uuid, nullable=False),
    Column("user_id", Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("role", _str(16), nullable=False),
    _created(),
    UniqueConstraint("target_id", "user_id", name="uq_target_memberships_target_user"),
    ForeignKeyConstraint(
        ["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_target_memberships_target"
    ),
    _in("target_memberships", "role", ROLES),
)

repository_connections = Table(
    "repository_connections",
    metadata,
    _id(),
    _project(),
    Column("label", _str(120), nullable=False),
    Column("provider", _str(16), nullable=False, server_default="github"),
    Column("repo_ref", _str(200), nullable=False),  # owner/name only
    Column("default_branch", _str(120), nullable=False, server_default="main"),
    Column("credential_ref", _str(120), nullable=True),  # secret reference name only
    # 0035: the name of a local source in the operator's source registry (D6). Never a path.
    Column("source_name", _str(63), nullable=True),
    Column("status", _str(16), nullable=False, server_default="unverified"),
    _created(),
    UniqueConstraint("project_id", "label", name="uq_repository_connections_project_label"),
    CheckConstraint(
        "source_name IS NULL OR source_name ~ '^[a-z0-9][a-z0-9-]{0,62}$'",
        name="ck_repository_connections_source_name",
    ),
    UniqueConstraint("id", "project_id", name="uq_repository_connections_id_project"),
    _in("repository_connections", "provider", REPO_PROVIDERS),
    _in("repository_connections", "status", REPO_STATUS),
)

stacks = Table(
    "stacks",
    metadata,
    _id(),
    _project(),
    Column("target_id", Uuid, nullable=False),
    Column("repository_connection_id", Uuid, nullable=True),
    Column("source_dir", _str(200), nullable=False),
    Column("state_key_ref", _str(120), nullable=True),
    Column("status", _str(16), nullable=False, server_default="active"),
    _created(),
    UniqueConstraint("project_id", "target_id", "source_dir", name="uq_stacks_project_target_dir"),
    # GAP-4: one stack per state key within a project. NULL (no state key) is not constrained (PostgreSQL default).
    UniqueConstraint("project_id", "state_key_ref", name="uq_stacks_project_state_key"),
    UniqueConstraint("id", "project_id", name="uq_stacks_id_project"),
    UniqueConstraint("id", "target_id", name="uq_stacks_id_target"),
    ForeignKeyConstraint(["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_stacks_target"),
    ForeignKeyConstraint(
        ["repository_connection_id", "project_id"],
        ["repository_connections.id", "repository_connections.project_id"],
        name="fk_stacks_repository",
    ),
    _in("stacks", "status", STATUS_ACTIVE_DISABLED),
)

# --- agents, requests and work ----------------------------------------------------------------
agents = Table(
    "agents",
    metadata,
    _id(),
    _project(),
    Column("name", _str(64), nullable=False),
    Column("principal_ref", _str(120), nullable=False),
    Column("status", _str(16), nullable=False, server_default="active"),
    _created(),
    UniqueConstraint("project_id", "name", name="uq_agents_project_name"),
    UniqueConstraint("id", "project_id", name="uq_agents_id_project"),
    _in("agents", "status", AGENT_STATUS),
)

agent_sessions = Table(
    "agent_sessions",
    metadata,
    _id(),
    _project(),
    Column("agent_id", Uuid, nullable=False),
    Column("execution_mode", _str(24), nullable=False),
    Column("source", _str(24), nullable=False, server_default=DEFAULT_SOURCE),
    Column("status", _str(16), nullable=False, server_default="active"),
    Column("last_heartbeat_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("ended_at", DateTime(timezone=True), nullable=True),
    # Stage E (0006): the session credential is stored as a SHA-256 digest only. Sessions opened by a claim (Stage B)
    # have no credential, so the column is nullable and those rows can never pass the session check.
    Column("credential_digest", _str(64), nullable=True),
    # E.12: sessions expire after SBE_AGENT_SESSION_HOURS and can be revoked by a project admin.
    Column("expires_at", DateTime(timezone=True), nullable=False, server_default=text("now() + interval '12 hours'")),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("revoked_reason", _str(120), nullable=True),
    _created(),
    UniqueConstraint("id", "project_id", name="uq_agent_sessions_id_project"),
    CheckConstraint("(revoked_at IS NULL) = (revoked_reason IS NULL)", name="ck_agent_sessions_revoked_pair"),
    ForeignKeyConstraint(
        ["agent_id", "project_id"], ["agents.id", "agents.project_id"], name="fk_agent_sessions_agent"
    ),
    CheckConstraint("(status = 'closed') = (ended_at IS NOT NULL)", name="ck_agent_sessions_ended_matches_status"),
    CheckConstraint(
        "credential_digest IS NULL OR char_length(credential_digest) = 64", name="ck_agent_sessions_digest"
    ),
    _in("agent_sessions", "execution_mode", EXECUTION_MODES),
    _in("agent_sessions", "source", AGENT_SOURCES),
    _in("agent_sessions", "status", SESSION_STATUS),
    Index("ix_agent_sessions_project_status", "project_id", "status", "last_heartbeat_at"),
    Index(
        "uq_agent_sessions_credential",
        "credential_digest",
        unique=True,
        postgresql_where=text("credential_digest IS NOT NULL"),
    ),
)

# E.12: enrollment codes. Only the SHA-256 digest is stored; the code is shown once. Single use, one project.
agent_enrollments = Table(
    "agent_enrollments",
    metadata,
    _id(),
    # Named FKs: migration 0005 creates fk_agent_enrollments_project and fk_agent_enrollments_user.
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", ondelete="RESTRICT", name="fk_agent_enrollments_project"),
        nullable=False,
    ),
    Column("code_digest", _str(64), nullable=False, unique=True),
    # 0033: the session credential the platform created with the code (SHA-256 only). Codes made before 0033 have none.
    Column("credential_digest", _str(64), nullable=True),
    Column(
        "created_by_user_id",
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT", name="fk_agent_enrollments_user"),
        nullable=False,
    ),
    _created(),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True), nullable=True),
    Column("used_by_agent_session_id", Uuid, nullable=True),
    ForeignKeyConstraint(
        ["used_by_agent_session_id", "project_id"],
        ["agent_sessions.id", "agent_sessions.project_id"],
        name="fk_agent_enrollments_session_project",
    ),
    CheckConstraint("char_length(code_digest) = 64", name="ck_agent_enrollments_digest_len"),
    CheckConstraint(
        "credential_digest IS NULL OR char_length(credential_digest) = 64",
        name="ck_agent_enrollments_credential_len",
    ),
    CheckConstraint("(used_at IS NULL) = (used_by_agent_session_id IS NULL)", name="ck_agent_enrollments_used_pair"),
    Index("ix_agent_enrollments_project", "project_id", "created_at"),
)

requests = Table(
    "requests",
    metadata,
    _id(),
    Column("code", _str(32), nullable=False, unique=True),
    _project(),
    Column("target_id", Uuid, nullable=False),
    Column("stack_id", Uuid, nullable=True),
    Column("origin", _str(16), nullable=False),
    Column("execution_mode", _str(24), nullable=False),
    Column("operation", _str(16), nullable=False),
    Column("resource_type", _str(128), nullable=False),
    Column("summary", _str(200), nullable=False),
    Column("configuration", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("configuration_schema_version", Integer, nullable=False, server_default="1"),
    Column("state", _str(24), nullable=False),
    Column("state_version", Integer, nullable=False, server_default="0"),
    Column("fencing_epoch", BigInteger, nullable=False, server_default="0"),
    Column("idempotency_key", _str(128), nullable=False),
    Column("input_hash", _str(64), nullable=False),
    Column("created_by_user_id", Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
    Column("created_by_agent_id", Uuid, nullable=True),
    _created(),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("project_id", "idempotency_key", name="uq_requests_project_idempotency"),
    UniqueConstraint("id", "project_id", name="uq_requests_id_project"),
    UniqueConstraint("id", "target_id", name="uq_requests_id_target"),
    ForeignKeyConstraint(["target_id", "project_id"], ["targets.id", "targets.project_id"], name="fk_requests_target"),
    ForeignKeyConstraint(["stack_id", "project_id"], ["stacks.id", "stacks.project_id"], name="fk_requests_stack"),
    # R2: the stack must belong to the request's own target, not only to its project.
    ForeignKeyConstraint(["stack_id", "target_id"], ["stacks.id", "stacks.target_id"], name="fk_requests_stack_target"),
    ForeignKeyConstraint(
        ["created_by_agent_id", "project_id"], ["agents.id", "agents.project_id"], name="fk_requests_agent"
    ),
    CheckConstraint(
        "(origin = 'dashboard' AND created_by_user_id IS NOT NULL)"
        " OR (origin = 'cursor' AND created_by_agent_id IS NOT NULL)",
        name="ck_requests_origin_actor",
    ),
    CheckConstraint("state_version >= 0 AND fencing_epoch >= 0", name="ck_requests_versions"),
    CheckConstraint("char_length(summary) <= 200", name="ck_requests_summary_len"),
    CheckConstraint("pg_column_size(configuration) <= 16384", name="ck_requests_configuration_size"),
    _in("requests", "origin", ORIGINS),
    _in("requests", "execution_mode", EXECUTION_MODES),
    _in("requests", "operation", OPERATIONS),
    _in("requests", "state", REQUEST_STATES),
    Index("ix_requests_project_state_created", "project_id", "state", "created_at"),
    Index(
        "uq_requests_open_input",
        "project_id",
        "target_id",
        "input_hash",
        unique=True,
        postgresql_where=text(f"state IN ({', '.join(repr(s) for s in OPEN_REQUEST_STATES)})"),
    ),
)

request_events = Table(
    "request_events",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("from_state", _str(24), nullable=True),
    Column("to_state", _str(24), nullable=False),
    Column("actor_type", _str(16), nullable=False),
    Column("actor_id", _str(128), nullable=False),
    Column("execution_mode", _str(24), nullable=True),
    Column("reason", _str(200), nullable=True),
    _created(),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_request_events_request"
    ),
    _in("request_events", "actor_type", ACTOR_TYPES),
    _in("request_events", "to_state", REQUEST_STATES),
    Index("ix_request_events_request_id", "request_id", "id"),
)

jobs = Table(
    "jobs",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("kind", _str(24), nullable=False, server_default="code_change"),
    Column("execution_mode", _str(24), nullable=False),
    Column("status", _str(16), nullable=False),
    _created(),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("id", "project_id", name="uq_jobs_id_project"),
    UniqueConstraint("id", "request_id", name="uq_jobs_id_request"),
    ForeignKeyConstraint(["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_jobs_request"),
    CheckConstraint(
        "(status IN ('succeeded', 'failed', 'cancelled')) = (finished_at IS NOT NULL)",
        name="ck_jobs_finished_matches_status",
    ),
    _in("jobs", "execution_mode", EXECUTION_MODES),
    _in("jobs", "status", JOB_STATUS),
    Index(
        "uq_jobs_open_per_request",
        "request_id",
        unique=True,
        postgresql_where=text("status IN ('queued', 'running')"),
    ),
)

job_attempts = Table(
    "job_attempts",
    metadata,
    _id(),
    _project(),
    Column("job_id", Uuid, nullable=False),
    Column("request_id", Uuid, nullable=False),
    Column("attempt_no", Integer, nullable=False),
    Column("agent_session_id", Uuid, nullable=True),
    Column("lease_epoch", BigInteger, nullable=False),
    Column("status", _str(16), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("heartbeat_at", DateTime(timezone=True), nullable=True),
    Column("ended_at", DateTime(timezone=True), nullable=True),
    Column("end_reason", _str(64), nullable=True),
    _created(),
    UniqueConstraint("job_id", "attempt_no", name="uq_job_attempts_job_no"),
    UniqueConstraint("id", "project_id", name="uq_job_attempts_id_project"),
    UniqueConstraint("id", "request_id", name="uq_job_attempts_id_request"),
    ForeignKeyConstraint(["job_id", "project_id"], ["jobs.id", "jobs.project_id"], name="fk_job_attempts_job"),
    # R2: the job must belong to the attempt's own request, not only to its project.
    ForeignKeyConstraint(["job_id", "request_id"], ["jobs.id", "jobs.request_id"], name="fk_job_attempts_job_request"),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_job_attempts_request"
    ),
    ForeignKeyConstraint(
        ["agent_session_id", "project_id"],
        ["agent_sessions.id", "agent_sessions.project_id"],
        name="fk_job_attempts_session",
    ),
    CheckConstraint("attempt_no >= 1 AND lease_epoch >= 1", name="ck_job_attempts_numbers"),
    CheckConstraint(
        f"(status IN ({', '.join(repr(s) for s in ATTEMPT_ENDED)})) = (ended_at IS NOT NULL)",
        name="ck_job_attempts_ended_matches_status",
    ),
    _in("job_attempts", "status", ATTEMPT_STATUS),
    Index(
        "uq_job_attempts_active_per_job",
        "job_id",
        unique=True,
        postgresql_where=text("status IN ('claimed', 'running')"),
    ),
)

leases = Table(
    "leases",
    metadata,
    _id(),
    _project(),
    Column("job_attempt_id", Uuid, nullable=False),
    Column("request_id", Uuid, nullable=False),
    Column("agent_session_id", Uuid, nullable=False),
    Column("fencing_epoch", BigInteger, nullable=False),
    Column("token_digest", _str(64), nullable=False),  # SHA-256 hex only; the token is never stored
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("released_at", DateTime(timezone=True), nullable=True),
    Column("release_reason", _str(64), nullable=True),
    _created(),
    UniqueConstraint("request_id", "fencing_epoch", name="uq_leases_request_epoch"),
    ForeignKeyConstraint(
        ["job_attempt_id", "project_id"],
        ["job_attempts.id", "job_attempts.project_id"],
        name="fk_leases_attempt",
    ),
    # R2: the attempt must belong to the lease's own request.
    ForeignKeyConstraint(
        ["job_attempt_id", "request_id"],
        ["job_attempts.id", "job_attempts.request_id"],
        name="fk_leases_attempt_request",
    ),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_leases_request"
    ),
    ForeignKeyConstraint(
        ["agent_session_id", "project_id"],
        ["agent_sessions.id", "agent_sessions.project_id"],
        name="fk_leases_session",
    ),
    CheckConstraint("char_length(token_digest) = 64", name="ck_leases_digest_len"),
    CheckConstraint("released_at IS NULL OR release_reason IS NOT NULL", name="ck_leases_release_reason"),
    Index(
        "uq_leases_active_per_request",
        "request_id",
        unique=True,
        postgresql_where=text("released_at IS NULL"),
    ),
    Index("ix_leases_expiry", "expires_at", postgresql_where=text("released_at IS NULL")),
)

code_revisions = Table(
    "code_revisions",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("job_attempt_id", Uuid, nullable=True),
    Column("sequence", Integer, nullable=False),
    Column("base_ref", _str(120), nullable=True),
    Column("changed_files", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("diff_path", _str(300), nullable=False),  # path inside the work folder, never the patch
    Column("diff_sha256", _str(64), nullable=False),
    Column("validation_status", _str(16), nullable=False, server_default="not_run"),
    _created(),
    UniqueConstraint("request_id", "sequence", name="uq_code_revisions_request_sequence"),
    UniqueConstraint("id", "request_id", "diff_sha256", name="uq_code_revisions_binding"),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_code_revisions_request"
    ),
    ForeignKeyConstraint(
        ["job_attempt_id", "project_id"],
        ["job_attempts.id", "job_attempts.project_id"],
        name="fk_code_revisions_attempt",
    ),
    # R2: the attempt must belong to the revision's own request.
    ForeignKeyConstraint(
        ["job_attempt_id", "request_id"],
        ["job_attempts.id", "job_attempts.request_id"],
        name="fk_code_revisions_attempt_request",
    ),
    CheckConstraint("sequence >= 1", name="ck_code_revisions_sequence"),
    _in("code_revisions", "validation_status", VALIDATION_STATUS),
)

idempotency_records = Table(
    "idempotency_records",
    metadata,
    _id(),
    _project(),
    Column("scope", _str(48), nullable=False),
    Column("key", _str(128), nullable=False),
    Column("request_hash", _str(64), nullable=False),
    Column("result_request_id", Uuid, nullable=True),
    _created(),
    UniqueConstraint("project_id", "scope", "key", name="uq_idempotency_project_scope_key"),
    ForeignKeyConstraint(
        ["result_request_id", "project_id"],
        ["requests.id", "requests.project_id"],
        name="fk_idempotency_result_request",
    ),
    CheckConstraint("char_length(key) BETWEEN 8 AND 128", name="ck_idempotency_key_len"),
)


# --- validation, local commit, simulated runs, plans and approvals (0010) ------------------------
# Triggers in 0010 add the rules a constraint cannot express: only a passed validation is committed; only the latest,
# unexpired plan is decided, never by the requester; an apply run needs a live approval of that plan.
def _request_fk(table: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name=f"fk_{table}_request"
    )


def _when(name: str, nullable: bool = False) -> Column[Any]:
    return Column(name, cast(Any, DateTime(timezone=True)), nullable=nullable)


validation_results = Table(
    "validation_results",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("code_revision_id", Uuid, nullable=False),
    Column("diff_sha256", _str(64), nullable=False),
    Column("base_sha", _str(40), nullable=False),
    Column("status", _str(16), nullable=False),
    Column("mode", _str(16), nullable=False),
    Column("errors", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    _created(),
    UniqueConstraint("id", "request_id", "code_revision_id", "diff_sha256", name="uq_validation_results_binding"),
    _request_fk("validation_results"),
    ForeignKeyConstraint(
        ["code_revision_id", "request_id", "diff_sha256"],
        ["code_revisions.id", "code_revisions.request_id", "code_revisions.diff_sha256"],
        name="fk_validation_results_revision",
    ),
    CheckConstraint(f"pg_column_size(errors) <= {SUMMARY_LIMIT_BYTES}", name="ck_validation_results_errors_size"),
    _in("validation_results", "status", VALIDATION_RESULTS),
    _in("validation_results", "mode", CHECK_MODES),
)

local_commits = Table(
    "local_commits",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("code_revision_id", Uuid, nullable=False),
    Column("validation_result_id", Uuid, nullable=False),
    Column("diff_sha256", _str(64), nullable=False),
    Column("branch", _str(120), nullable=False),
    Column("base_sha", _str(40), nullable=False),
    Column("commit_sha", _str(40), nullable=False),
    _created(),
    UniqueConstraint("request_id", "code_revision_id", name="uq_local_commits_revision"),
    UniqueConstraint("id", "request_id", name="uq_local_commits_id_request"),
    UniqueConstraint("id", "request_id", "commit_sha", name="uq_local_commits_binding"),
    _request_fk("local_commits"),
    ForeignKeyConstraint(
        ["validation_result_id", "request_id", "code_revision_id", "diff_sha256"],
        [
            "validation_results.id",
            "validation_results.request_id",
            "validation_results.code_revision_id",
            "validation_results.diff_sha256",
        ],
        name="fk_local_commits_validation",
    ),
    CheckConstraint("branch LIKE 'req/%' OR branch LIKE 'feature/%'", name="ck_local_commits_branch"),
    CheckConstraint("commit_sha ~ '^[0-9a-f]{40}$' AND base_sha ~ '^[0-9a-f]{40}$'", name="ck_local_commits_sha"),
)

simulated_runs = Table(
    "simulated_runs",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("local_commit_id", Uuid, nullable=False),
    Column("kind", _str(16), nullable=False),
    Column("status", _str(16), nullable=False, server_default="queued"),
    Column("state_key_ref", _str(120), nullable=False),  # reference name only, never the state
    Column("dispatch_key", _str(128), nullable=False),
    Column("approval_id", Uuid, nullable=True),
    Column("callback_id", _str(128), nullable=True),
    Column("summary", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    _created(),
    _when("finished_at", nullable=True),
    UniqueConstraint("project_id", "dispatch_key", name="uq_simulated_runs_dispatch"),
    UniqueConstraint("callback_id", name="uq_simulated_runs_callback"),
    UniqueConstraint("approval_id", name="uq_simulated_runs_approval"),  # an approval is used once
    UniqueConstraint("id", "request_id", "local_commit_id", "state_key_ref", name="uq_simulated_runs_binding"),
    _request_fk("simulated_runs"),
    ForeignKeyConstraint(
        ["local_commit_id", "request_id"],
        ["local_commits.id", "local_commits.request_id"],
        name="fk_simulated_runs_commit",
    ),
    ForeignKeyConstraint(
        ["approval_id", "request_id"],
        ["approvals.id", "approvals.request_id"],
        name="fk_simulated_runs_approval",
        use_alter=True,
    ),
    CheckConstraint("(kind = 'apply') = (approval_id IS NOT NULL)", name="ck_simulated_runs_apply_approval"),
    CheckConstraint(
        f"(status IN ({', '.join(repr(s) for s in RUN_FINISHED)})) = (finished_at IS NOT NULL)",
        name="ck_simulated_runs_finished_matches_status",
    ),
    CheckConstraint(f"pg_column_size(summary) <= {SUMMARY_LIMIT_BYTES}", name="ck_simulated_runs_summary_size"),
    _in("simulated_runs", "kind", RUN_KINDS),
    _in("simulated_runs", "status", RUN_ACTIVE + RUN_FINISHED),
    Index(
        "uq_simulated_runs_active_per_state",
        "project_id",
        "state_key_ref",
        unique=True,
        postgresql_where=text("status IN ('queued', 'running')"),
    ),
)

plan_records = Table(
    "plan_records",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("run_id", Uuid, nullable=False),
    Column("local_commit_id", Uuid, nullable=False),
    Column("commit_sha", _str(40), nullable=False),
    Column("plan_digest", _str(64), nullable=False),
    Column("target_id", Uuid, nullable=False),
    Column("state_key_ref", _str(120), nullable=False),
    Column("summary", JSONB, nullable=False, server_default=text("'{}'::jsonb")),  # sanitized, never a raw plan
    _created(),
    _when("expires_at"),
    UniqueConstraint("request_id", "sequence", name="uq_plan_records_request_sequence"),
    UniqueConstraint("run_id", name="uq_plan_records_run"),
    UniqueConstraint("id", "request_id", "plan_digest", "commit_sha", name="uq_plan_records_binding"),
    _request_fk("plan_records"),
    ForeignKeyConstraint(
        ["request_id", "target_id"], ["requests.id", "requests.target_id"], name="fk_plan_records_target"
    ),
    ForeignKeyConstraint(
        ["run_id", "request_id", "local_commit_id", "state_key_ref"],
        [
            "simulated_runs.id",
            "simulated_runs.request_id",
            "simulated_runs.local_commit_id",
            "simulated_runs.state_key_ref",
        ],
        name="fk_plan_records_run",
    ),
    ForeignKeyConstraint(
        ["local_commit_id", "request_id", "commit_sha"],
        ["local_commits.id", "local_commits.request_id", "local_commits.commit_sha"],
        name="fk_plan_records_commit",
    ),
    CheckConstraint("sequence >= 1", name="ck_plan_records_sequence"),
    CheckConstraint("char_length(plan_digest) = 64", name="ck_plan_records_digest_len"),
    CheckConstraint("expires_at > created_at", name="ck_plan_records_expiry"),
    CheckConstraint(f"pg_column_size(summary) <= {SUMMARY_LIMIT_BYTES}", name="ck_plan_records_summary_size"),
)

approvals = Table(
    "approvals",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("plan_record_id", Uuid, nullable=False),
    Column("plan_digest", _str(64), nullable=False),
    Column("commit_sha", _str(40), nullable=False),
    Column("approver_user_id", Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    Column("decision", _str(16), nullable=False),
    Column("reason", _str(200), nullable=True),
    _created(),
    _when("expires_at"),
    UniqueConstraint("plan_record_id", name="uq_approvals_plan"),  # one decision per plan
    UniqueConstraint("id", "request_id", name="uq_approvals_id_request"),
    _request_fk("approvals"),
    ForeignKeyConstraint(
        ["plan_record_id", "request_id", "plan_digest", "commit_sha"],
        ["plan_records.id", "plan_records.request_id", "plan_records.plan_digest", "plan_records.commit_sha"],
        name="fk_approvals_plan",
    ),
    CheckConstraint("expires_at > created_at", name="ck_approvals_expiry"),
    _in("approvals", "decision", APPROVAL_DECISIONS),
)

# Raw plan document of a simulated saved plan. Server only: no API or UI route returns it (G04).
plan_artifacts = Table(
    "plan_artifacts",
    metadata,
    _id(),
    _project(),
    Column("request_id", Uuid, nullable=False),
    Column("plan_record_id", Uuid, ForeignKey("plan_records.id", ondelete="RESTRICT"), nullable=False, unique=True),
    Column("artifact", JSONB, nullable=False),
    _created(),
    CheckConstraint("pg_column_size(artifact) <= 65536", name="ck_plan_artifacts_size"),
)

# --- append-only history ----------------------------------------------------------------------
platform_events = Table(
    "platform_events",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),  # also the SSE event id
    _project(),
    Column("event_type", _str(48), nullable=False),
    Column("request_id", Uuid, nullable=True),
    Column("agent_session_id", Uuid, nullable=True),
    Column("job_attempt_id", Uuid, nullable=True),
    Column("actor_type", _str(16), nullable=False),
    Column("actor_id", _str(128), nullable=False),
    Column("payload", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    _created(),
    ForeignKeyConstraint(
        ["request_id", "project_id"], ["requests.id", "requests.project_id"], name="fk_platform_events_request"
    ),
    ForeignKeyConstraint(
        ["agent_session_id", "project_id"],
        ["agent_sessions.id", "agent_sessions.project_id"],
        name="fk_platform_events_session",
    ),
    ForeignKeyConstraint(
        ["job_attempt_id", "project_id"],
        ["job_attempts.id", "job_attempts.project_id"],
        name="fk_platform_events_attempt",
    ),
    CheckConstraint(f"pg_column_size(payload) <= {PAYLOAD_LIMIT_BYTES}", name="ck_platform_events_payload_size"),
    _in("platform_events", "event_type", EVENT_TYPES),
    _in("platform_events", "actor_type", ACTOR_TYPES),
    Index("ix_platform_events_project_id", "project_id", "id"),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    # Nullable only for denials of an unknown project, so the denial can still be recorded.
    Column("project_id", Uuid, ForeignKey("projects.id", ondelete="RESTRICT"), nullable=True),
    Column("actor_type", _str(16), nullable=False),
    Column("actor_id", _str(128), nullable=False),
    Column("action", _str(64), nullable=False),
    Column("outcome", _str(16), nullable=False),
    Column("target_type", _str(32), nullable=True),
    Column("target_id", _str(128), nullable=True),
    Column("request_id", Uuid, nullable=True),
    Column("detail", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    _created(),
    CheckConstraint(f"pg_column_size(detail) <= {PAYLOAD_LIMIT_BYTES}", name="ck_audit_events_detail_size"),
    _in("audit_events", "outcome", AUDIT_OUTCOMES),
    _in("audit_events", "actor_type", ACTOR_TYPES),
    Index("ix_audit_events_project_created", "project_id", "created_at"),
    Index("ix_audit_events_request", "request_id"),
)

APPEND_ONLY_TABLES = (
    "request_events",
    "platform_events",
    "audit_events",
    "validation_results",
    "local_commits",
    "plan_records",
    "approvals",
)
# app/db/inventory.py adds its tables to this metadata after this module has loaded, so the derivation below never sees
# them and they are named here. discovery_runs (run finish), inventory_items (upsert on conflict) and the two instance
# type catalog tables (refresh claim and upsert) and terraform_roots (upsert) are updated by the runtime.
# request_inventory_refs is insert-only (grant SELECT, INSERT), so it is not listed.
INVENTORY_MUTABLE_TABLES = (
    "discovery_runs",
    "inventory_items",
    "instance_type_catalog",
    "instance_type_refresh_state",
    "terraform_roots",
)
MUTABLE_TABLES = tuple(t.name for t in metadata.sorted_tables if t.name not in APPEND_ONLY_TABLES) + (
    INVENTORY_MUTABLE_TABLES
)


# Project onboarding drafts (migration 0032): the Create Project wizard's saved answers, owned by one user.
project_drafts = Table(
    "project_drafts",
    metadata,
    _id(),
    Column("owner_user_id", cast(Any, Uuid), ForeignKey("users.id"), nullable=False),
    Column("name", _str(120), nullable=False, server_default=""),
    Column("payload", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("step", SmallInteger, nullable=False, server_default=text("1")),
    Column("status", _str(16), nullable=False, server_default="draft"),
    Column("project_slug", _str(64), nullable=True),
    _created(),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("status IN ('draft', 'created')", name="ck_project_drafts_status"),
    CheckConstraint("step BETWEEN 1 AND 9", name="ck_project_drafts_step"),
)
# Migration 0032 creates this index; the model must declare it or the migrated-schema comparison reports it as removed.
Index("ix_project_drafts_owner", project_drafts.c.owner_user_id, project_drafts.c.updated_at)
# The runtime UPDATEs drafts (save, rename, step). Listed here because this table is defined after MUTABLE_TABLES above.
MUTABLE_TABLES = MUTABLE_TABLES + ("project_drafts",)


# --- simulated apply runs (G03, migration 0030). app/services/simulated_apply_store.py runs its SQL adapter on these.
# They live in this metadata so the migrated-schema comparison sees them. Simulated only: no plan content, state value
# or secret is stored.
apply_operations = Table(
    "apply_operations",
    metadata,
    Column("operation_id", String(32), primary_key=True),
    Column("project_slug", String(64), nullable=False),
    Column("request_id", String(64), nullable=False),
    Column("state_key", String(128), nullable=False),
    Column("status", String(32), nullable=False),
    Column("plan_digest", String(64), nullable=False),
    Column("source_sha", String(40), nullable=False),
    Column("backend", String(128), nullable=False),
    Column("run_id", Integer, nullable=True),
    Column("summary", JSON, nullable=True),
    Column("approval_id", String(64), nullable=True),
    Column("last_event_seq", Integer, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

apply_events = Table(
    "apply_events",
    metadata,
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("operation_id", String(32), ForeignKey("apply_operations.operation_id"), nullable=True),
    Column("state_key", String(128), nullable=True),
    Column("event", String(40), nullable=False),
    Column("status", String(32), nullable=False),
    Column("reason", String(64), nullable=True),
    Column("run_id", Integer, nullable=True),
    Column("summary", JSON, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

Index("ix_apply_operations_project", apply_operations.c.project_slug, apply_operations.c.operation_id)
Index("ix_apply_operations_state", apply_operations.c.state_key, apply_operations.c.status)
Index("ix_apply_events_operation", apply_events.c.operation_id, apply_events.c.seq)
# The simulated apply adapter UPDATEs apply_operations as a run moves on. Listed here because the table is defined after
# MUTABLE_TABLES above (same pattern as project_drafts). apply_events is insert-only.
MUTABLE_TABLES = MUTABLE_TABLES + ("apply_operations",)
