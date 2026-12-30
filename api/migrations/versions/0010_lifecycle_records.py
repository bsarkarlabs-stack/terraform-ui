"""Request lifecycle states and the records behind them (master 10 and 17.4).

Revision ID: 0010_lifecycle_records
Revises: 0009_membership_delete_grant

- requests.state and request_events.to_state accept CodeCommitted, Planning, AwaitingApproval, Applying, Verifying.
  The open-input unique index covers them, so a request in flight still blocks an identical one.
- New tables: validation_results, local_commits, simulated_runs, plan_records, approvals.
- validation_results, local_commits, plan_records and approvals are append-only (grants and triggers).
- simulated_runs: the runtime may update status, callback_id, summary and finished_at only; a finished run is frozen.
- The runtime loses UPDATE on code_revisions and nobody but the owner keeps TEMP. Trigger functions pin search_path
  and qualify every table.
- Who asked (requests origin and creator), a session's agent, an enrollment's creator (fixed at insert) and its session (set once) cannot change: the
  self-approval check reads them.
- Triggers enforce what constraints cannot: commit only after a passed validation; a decision only on the latest
  unexpired plan and never by the requester (or the person who enrolled the agent that made or worked the request);
  an apply run only with a live approval. They lock the request row, so concurrent writers are serialized.

Downgrade drops the new tables. State checks are restored NOT VALID because history rows cannot be rewritten.
Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0010_lifecycle_records"
down_revision: str | None = "0009_membership_delete_grant"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STATES = ("Pending", "Claimed", "CodeReady", "NeedsCorrection", "Validated", "Completed", "Failed", "Rejected")
NEW_STATES = (*OLD_STATES, "CodeCommitted", "Planning", "AwaitingApproval", "Applying", "Verifying")
STATE_CHECKS = (("requests", "state"), ("request_events", "to_state"))
APPEND_ONLY = ("validation_results", "local_commits", "plan_records", "approvals")


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _open_input_index(states: tuple[str, ...]) -> None:
    open_states = tuple(s for s in states if s not in ("Completed", "Rejected"))
    op.drop_index("uq_requests_open_input", table_name="requests")
    op.create_index(
        "uq_requests_open_input",
        "requests",
        ["project_id", "target_id", "input_hash"],
        unique=True,
        postgresql_where=sa.text(f"state IN ({_in_list(open_states)})"),
    )


def _uuid(name: str, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.Uuid(), nullable=nullable)


def _text(name: str, length: int, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.String(length), nullable=nullable)


def _json(name: str, default: str) -> sa.Column[Any]:
    return sa.Column(name, JSONB(), server_default=sa.text(f"'{default}'::jsonb"), nullable=False)


def _time(name: str, nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _table(name: str, *items: Any) -> None:
    """A project-scoped table with its id, project, request and creation time."""
    op.create_table(
        name,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _uuid("project_id"),
        _uuid("request_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        *items,
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["request_id", "project_id"], ["requests.id", "requests.project_id"], name=f"fk_{name}_request"
        ),
    )


def _fk(name: str, columns: list[str], table: str, referred: list[str]) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(columns, [f"{table}.{c}" for c in referred], name=name)


def upgrade() -> None:
    for table, column in STATE_CHECKS:
        op.drop_constraint(f"ck_{table}_{column}", table, type_="check")
        op.create_check_constraint(f"ck_{table}_{column}", table, f"{column} IN ({_in_list(NEW_STATES)})")
    _open_input_index(NEW_STATES)
    op.create_unique_constraint("uq_code_revisions_binding", "code_revisions", ["id", "request_id", "diff_sha256"])

    _table(
        "validation_results",
        _uuid("code_revision_id"),
        _text("diff_sha256", 64),
        _text("base_sha", 40),
        _text("status", 16),
        _text("mode", 16),
        _json("errors", "[]"),
        sa.UniqueConstraint(
            "id", "request_id", "code_revision_id", "diff_sha256", name="uq_validation_results_binding"
        ),
        _fk(
            "fk_validation_results_revision",
            ["code_revision_id", "request_id", "diff_sha256"],
            "code_revisions",
            ["id", "request_id", "diff_sha256"],
        ),
        sa.CheckConstraint("pg_column_size(errors) <= 8192", name="ck_validation_results_errors_size"),
        sa.CheckConstraint("status IN ('passed', 'failed', 'unavailable')", name="ck_validation_results_status"),
        sa.CheckConstraint("mode IN ('real', 'simulated')", name="ck_validation_results_mode"),
    )
    _table(
        "local_commits",
        _uuid("code_revision_id"),
        _uuid("validation_result_id"),
        _text("diff_sha256", 64),
        _text("branch", 120),
        _text("base_sha", 40),
        _text("commit_sha", 40),
        sa.UniqueConstraint("request_id", "code_revision_id", name="uq_local_commits_revision"),
        sa.UniqueConstraint("id", "request_id", name="uq_local_commits_id_request"),
        sa.UniqueConstraint("id", "request_id", "commit_sha", name="uq_local_commits_binding"),
        _fk(
            "fk_local_commits_validation",
            ["validation_result_id", "request_id", "code_revision_id", "diff_sha256"],
            "validation_results",
            ["id", "request_id", "code_revision_id", "diff_sha256"],
        ),
        sa.CheckConstraint("branch LIKE 'req/%'", name="ck_local_commits_branch"),
        sa.CheckConstraint(
            "commit_sha ~ '^[0-9a-f]{40}$' AND base_sha ~ '^[0-9a-f]{40}$'", name="ck_local_commits_sha"
        ),
    )
    _table(
        "simulated_runs",
        _uuid("local_commit_id"),
        _text("kind", 16),
        sa.Column("status", sa.String(16), server_default="queued", nullable=False),
        _text("state_key_ref", 120),
        _text("dispatch_key", 128),
        _uuid("approval_id", nullable=True),
        _text("callback_id", 128, nullable=True),
        _json("summary", "{}"),
        _time("finished_at", nullable=True),
        sa.UniqueConstraint("project_id", "dispatch_key", name="uq_simulated_runs_dispatch"),
        sa.UniqueConstraint("callback_id", name="uq_simulated_runs_callback"),
        sa.UniqueConstraint("approval_id", name="uq_simulated_runs_approval"),
        sa.UniqueConstraint("id", "request_id", "local_commit_id", "state_key_ref", name="uq_simulated_runs_binding"),
        _fk("fk_simulated_runs_commit", ["local_commit_id", "request_id"], "local_commits", ["id", "request_id"]),
        sa.CheckConstraint("(kind = 'apply') = (approval_id IS NOT NULL)", name="ck_simulated_runs_apply_approval"),
        sa.CheckConstraint(
            "(status IN ('succeeded', 'failed', 'uncertain', 'cancelled')) = (finished_at IS NOT NULL)",
            name="ck_simulated_runs_finished_matches_status",
        ),
        sa.CheckConstraint("pg_column_size(summary) <= 8192", name="ck_simulated_runs_summary_size"),
        sa.CheckConstraint("kind IN ('plan', 'apply', 'verify')", name="ck_simulated_runs_kind"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'uncertain', 'cancelled')",
            name="ck_simulated_runs_status",
        ),
    )
    op.create_index(
        "uq_simulated_runs_active_per_state",
        "simulated_runs",
        ["project_id", "state_key_ref"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    _table(
        "plan_records",
        sa.Column("sequence", sa.Integer(), nullable=False),
        _uuid("run_id"),
        _uuid("local_commit_id"),
        _text("commit_sha", 40),
        _text("plan_digest", 64),
        _uuid("target_id"),
        _text("state_key_ref", 120),
        _json("summary", "{}"),
        _time("expires_at"),
        sa.UniqueConstraint("request_id", "sequence", name="uq_plan_records_request_sequence"),
        sa.UniqueConstraint("run_id", name="uq_plan_records_run"),
        sa.UniqueConstraint("id", "request_id", "plan_digest", "commit_sha", name="uq_plan_records_binding"),
        _fk("fk_plan_records_target", ["request_id", "target_id"], "requests", ["id", "target_id"]),
        _fk(
            "fk_plan_records_run",
            ["run_id", "request_id", "local_commit_id", "state_key_ref"],
            "simulated_runs",
            ["id", "request_id", "local_commit_id", "state_key_ref"],
        ),
        _fk(
            "fk_plan_records_commit",
            ["local_commit_id", "request_id", "commit_sha"],
            "local_commits",
            ["id", "request_id", "commit_sha"],
        ),
        sa.CheckConstraint("sequence >= 1", name="ck_plan_records_sequence"),
        sa.CheckConstraint("char_length(plan_digest) = 64", name="ck_plan_records_digest_len"),
        sa.CheckConstraint("expires_at > created_at", name="ck_plan_records_expiry"),
        sa.CheckConstraint("pg_column_size(summary) <= 8192", name="ck_plan_records_summary_size"),
    )
    _table(
        "approvals",
        _uuid("plan_record_id"),
        _text("plan_digest", 64),
        _text("commit_sha", 40),
        _uuid("approver_user_id"),
        _text("decision", 16),
        _text("reason", 200, nullable=True),
        _time("expires_at"),
        sa.UniqueConstraint("plan_record_id", name="uq_approvals_plan"),
        sa.UniqueConstraint("id", "request_id", name="uq_approvals_id_request"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="RESTRICT"),
        _fk(
            "fk_approvals_plan",
            ["plan_record_id", "request_id", "plan_digest", "commit_sha"],
            "plan_records",
            ["id", "request_id", "plan_digest", "commit_sha"],
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_approvals_expiry"),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="ck_approvals_decision"),
    )
    op.create_foreign_key(
        "fk_simulated_runs_approval",
        "simulated_runs",
        "approvals",
        ["approval_id", "request_id"],
        ["id", "request_id"],
    )

    op.execute(
        """
        CREATE FUNCTION sbe_check_local_commit() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM public.validation_results v
                         WHERE v.id = NEW.validation_result_id AND v.status = 'passed') THEN
            RAISE EXCEPTION 'only a passed validation can be committed' USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE FUNCTION sbe_check_plan() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
          PERFORM 1 FROM public.requests WHERE id = NEW.request_id FOR UPDATE;
          IF NOT EXISTS (SELECT 1 FROM public.simulated_runs r WHERE r.id = NEW.run_id AND r.kind = 'plan'
                         AND r.status IN ('running', 'succeeded')) THEN
            RAISE EXCEPTION 'a plan record needs a live or succeeded plan run' USING ERRCODE = 'check_violation';
          END IF;
          IF EXISTS (SELECT 1 FROM public.plan_records p
                     WHERE p.request_id = NEW.request_id AND p.sequence >= NEW.sequence) THEN
            RAISE EXCEPTION 'plan sequence must increase' USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE FUNCTION sbe_check_approval() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        DECLARE
          req public.requests%ROWTYPE;
          plan public.plan_records%ROWTYPE;
        BEGIN
          SELECT * INTO req FROM public.requests WHERE id = NEW.request_id FOR UPDATE;
          SELECT * INTO plan FROM public.plan_records WHERE id = NEW.plan_record_id;
          IF req.created_by_user_id = NEW.approver_user_id OR EXISTS (
               SELECT 1 FROM public.agent_enrollments e
               JOIN public.agent_sessions s ON s.id = e.used_by_agent_session_id
               WHERE e.created_by_user_id = NEW.approver_user_id
                 AND (s.agent_id = req.created_by_agent_id
                      OR s.id IN (SELECT l.agent_session_id FROM public.leases l WHERE l.request_id = req.id))) THEN
            RAISE EXCEPTION 'self-approval is not allowed' USING ERRCODE = 'check_violation';
          END IF;
          IF EXISTS (SELECT 1 FROM public.plan_records p
                     WHERE p.request_id = NEW.request_id AND p.sequence > plan.sequence) THEN
            RAISE EXCEPTION 'the plan is stale' USING ERRCODE = 'check_violation';
          END IF;
          IF plan.expires_at <= clock_timestamp() OR NEW.expires_at > plan.expires_at THEN
            RAISE EXCEPTION 'the plan has expired or the approval outlives it' USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE FUNCTION sbe_check_apply() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
          PERFORM 1 FROM public.requests WHERE id = NEW.request_id FOR UPDATE;
          IF NOT EXISTS (
               SELECT 1 FROM public.approvals a JOIN public.plan_records p ON p.id = a.plan_record_id
               WHERE a.id = NEW.approval_id AND a.request_id = NEW.request_id AND a.decision = 'approved'
                 AND a.expires_at > clock_timestamp()
                 AND p.local_commit_id = NEW.local_commit_id AND p.state_key_ref = NEW.state_key_ref
                 AND NOT EXISTS (SELECT 1 FROM public.plan_records n
                                 WHERE n.request_id = p.request_id AND n.sequence > p.sequence)) THEN
            RAISE EXCEPTION 'apply needs a live approval of the latest plan' USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE FUNCTION sbe_guard_run() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
          IF TG_OP <> 'UPDATE' OR OLD.finished_at IS NOT NULL THEN
            RAISE EXCEPTION 'a run cannot be removed, and a finished run cannot change'
              USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END
        $$;

        CREATE TRIGGER trg_local_commits_check BEFORE INSERT ON local_commits
          FOR EACH ROW EXECUTE FUNCTION sbe_check_local_commit();
        CREATE TRIGGER trg_plan_records_check BEFORE INSERT ON plan_records
          FOR EACH ROW EXECUTE FUNCTION sbe_check_plan();
        CREATE TRIGGER trg_approvals_check BEFORE INSERT ON approvals
          FOR EACH ROW EXECUTE FUNCTION sbe_check_approval();
        CREATE TRIGGER trg_simulated_runs_apply BEFORE INSERT ON simulated_runs
          FOR EACH ROW WHEN (NEW.kind = 'apply') EXECUTE FUNCTION sbe_check_apply();
        CREATE TRIGGER trg_simulated_runs_guard BEFORE UPDATE OR DELETE ON simulated_runs
          FOR EACH ROW EXECUTE FUNCTION sbe_guard_run();
        CREATE TRIGGER trg_simulated_runs_no_truncate BEFORE TRUNCATE ON simulated_runs
          FOR EACH STATEMENT EXECUTE FUNCTION sbe_reject_change();
        """
    )
    for table in APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_change BEFORE UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION sbe_reject_change()"
        )
        op.execute(
            f"CREATE TRIGGER trg_{table}_no_truncate BEFORE TRUNCATE ON {table} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION sbe_reject_change()"
        )

    op.execute(
        """
        CREATE FUNCTION sbe_reject_identity_change() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
          RAISE EXCEPTION 'the identity columns of % cannot change', TG_TABLE_NAME USING ERRCODE = 'check_violation';
        END
        $$;

        CREATE TRIGGER trg_requests_identity BEFORE UPDATE ON public.requests FOR EACH ROW
          WHEN (OLD.origin IS DISTINCT FROM NEW.origin
                OR OLD.created_by_user_id IS DISTINCT FROM NEW.created_by_user_id
                OR OLD.created_by_agent_id IS DISTINCT FROM NEW.created_by_agent_id)
          EXECUTE FUNCTION sbe_reject_identity_change();
        CREATE TRIGGER trg_agent_sessions_identity BEFORE UPDATE ON public.agent_sessions FOR EACH ROW
          WHEN (OLD.agent_id IS DISTINCT FROM NEW.agent_id)
          EXECUTE FUNCTION sbe_reject_identity_change();
        CREATE TRIGGER trg_agent_enrollments_identity BEFORE UPDATE ON public.agent_enrollments FOR EACH ROW
          WHEN (OLD.created_by_user_id IS DISTINCT FROM NEW.created_by_user_id
                OR (OLD.used_by_agent_session_id IS NOT NULL
                    AND OLD.used_by_agent_session_id IS DISTINCT FROM NEW.used_by_agent_session_id))
          EXECUTE FUNCTION sbe_reject_identity_change();
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT SELECT, INSERT ON validation_results, local_commits, plan_records, approvals TO sbe_app;
            GRANT SELECT, INSERT ON simulated_runs TO sbe_app;
            GRANT UPDATE (status, callback_id, summary, finished_at) ON simulated_runs TO sbe_app;
            -- No runtime path updates a revision, and its digest is what validation and commit bind to.
            REVOKE UPDATE ON code_revisions FROM sbe_app;
            -- PUBLIC holds TEMP by default; a temp table can shadow a real one in unqualified SQL.
            EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC, sbe_app', current_database());
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sbe_app') THEN
            GRANT UPDATE ON code_revisions TO sbe_app;
            EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
          END IF;
        END
        $$;
        """
    )
    for table in ("requests", "agent_sessions", "agent_enrollments"):
        op.execute(f"DROP TRIGGER trg_{table}_identity ON {table}")
    op.execute("DROP FUNCTION sbe_reject_identity_change()")
    op.drop_constraint("fk_simulated_runs_approval", "simulated_runs", type_="foreignkey")
    for table in ("approvals", "plan_records", "simulated_runs", "local_commits", "validation_results"):
        op.drop_table(table)
    for function in ("local_commit", "plan", "approval", "apply"):
        op.execute(f"DROP FUNCTION sbe_check_{function}()")
    op.execute("DROP FUNCTION sbe_guard_run()")
    op.drop_constraint("uq_code_revisions_binding", "code_revisions", type_="unique")
    for table, column in STATE_CHECKS:
        op.drop_constraint(f"ck_{table}_{column}", table, type_="check")
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT ck_{table}_{column} "
            f"CHECK ({column} IN ({_in_list(OLD_STATES)})) NOT VALID"
        )
    _open_input_index(OLD_STATES)
