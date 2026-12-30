"""Bind an approval to the authenticated session user and an authorized approver.

Revision ID: 0011_approval_session_bind
Revises: 0010_lifecycle_records

The runtime role can INSERT approvals. Revision 0010 rejects self-approval, a stale plan and an expired
plan, but it still accepts any approver_user_id the inserter names. This revision replaces
sbe_check_approval so that:

- sbe.user_id must be set for the transaction and must equal NEW.approver_user_id
- that user must be active and allowed to approve the request target (project admin, or project
  approver/admin on an open target, or target approver/admin on a restricted target)

The application sets sbe.user_id from the authenticated session in the same transaction as the insert.
Raw SQL that omits the setting, or names a different user, is refused. Identity columns of requests stay
frozen by the 0010 trigger.

Downgrade restores the 0010 approval check. Only the owner role runs migrations.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0011_approval_session_bind"
down_revision: str | None = "0010_lifecycle_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK_APPROVAL_0011 = """
CREATE OR REPLACE FUNCTION sbe_check_approval() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
  req public.requests%ROWTYPE;
  plan public.plan_records%ROWTYPE;
  actor uuid;
  member_role text;
  effective_role text;
BEGIN
  BEGIN
    actor := NULLIF(current_setting('sbe.user_id', true), '')::uuid;
  EXCEPTION WHEN invalid_text_representation THEN
    actor := NULL;
  END;
  IF actor IS NULL OR actor IS DISTINCT FROM NEW.approver_user_id THEN
    RAISE EXCEPTION 'approver must be the authenticated session user' USING ERRCODE = 'check_violation';
  END IF;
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
  SELECT m.role INTO member_role
    FROM public.project_memberships m
    JOIN public.users u ON u.id = m.user_id
   WHERE m.project_id = NEW.project_id
     AND m.user_id = NEW.approver_user_id
     AND u.status = 'active';
  IF member_role = 'admin' THEN
    effective_role := 'admin';
  ELSIF member_role IS NULL THEN
    effective_role := NULL;
  ELSIF EXISTS (SELECT 1 FROM public.target_memberships t WHERE t.target_id = req.target_id) THEN
    SELECT t.role INTO effective_role
      FROM public.target_memberships t
     WHERE t.target_id = req.target_id
       AND t.user_id = NEW.approver_user_id
       AND t.project_id = NEW.project_id;
  ELSE
    effective_role := member_role;
  END IF;
  IF effective_role IS NULL OR effective_role NOT IN ('approver', 'admin') THEN
    RAISE EXCEPTION 'approver is not authorized for this target' USING ERRCODE = 'check_violation';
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
"""

_CHECK_APPROVAL_0010 = """
CREATE OR REPLACE FUNCTION sbe_check_approval() RETURNS trigger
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
"""


def upgrade() -> None:
    op.execute(_CHECK_APPROVAL_0011)


def downgrade() -> None:
    op.execute(_CHECK_APPROVAL_0010)
