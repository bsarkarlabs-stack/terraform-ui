-- TEST-ONLY (T-C7). Written while the API is stopped, so the rows go in directly as the owner role.
-- Each call adds one dashboard request (state Pending) and one request.created platform event for it, the same
-- rows the API writes for a normal create. Variables are passed by stack.py with psql -v:
--   code     request code, for example req-out-1a2b3c4d-1 (lower-case letters, digits and dashes)
--   summary  short text shown in the dashboard request list
\set ON_ERROR_STOP on

WITH p AS (
  SELECT id FROM projects WHERE slug = 'proj-demo'
),
t AS (
  SELECT tg.id FROM targets tg JOIN p ON tg.project_id = p.id WHERE tg.key = 'unified-uat'
),
u AS (
  SELECT id FROM users WHERE login = 'e2e-admin'
),
r AS (
  INSERT INTO requests (
    code, project_id, target_id, origin, execution_mode, operation, resource_type, summary,
    configuration, state, idempotency_key, input_hash, created_by_user_id
  )
  SELECT
    :'code', p.id, t.id, 'dashboard', 'manual_ide', 'create', 'aws_subnet', :'summary',
    '{}'::jsonb, 'Pending', 'outage-' || :'code', md5(:'code') || md5(:'code' || ':input'), u.id
  FROM p, t, u
  RETURNING id, project_id
)
INSERT INTO platform_events (project_id, event_type, request_id, actor_type, actor_id, payload)
SELECT r.project_id, 'request.created', r.id, 'system', 'e2e-outage', '{}'::jsonb
FROM r;
