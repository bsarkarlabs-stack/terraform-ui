-- TEST-ONLY (Stage C.10 acceptance stack, project sbe-e2e). Creates the three browser test identities in proj-demo.
-- Run by api/tests/e2e/stack.py as the owner role, after the migrate job. Idempotent (ON CONFLICT DO NOTHING).
-- These logins exist only in the e2e database. They are not production users and grant nothing outside proj-demo.
\set ON_ERROR_STOP on

INSERT INTO users (login, display_name, status, platform_admin)
VALUES
  ('e2e-requester', 'E2E requester (test identity)', 'active', false),
  ('e2e-auditor', 'E2E auditor (test identity)', 'active', false),
  ('e2e-admin', 'E2E admin (test identity)', 'active', true)
ON CONFLICT (login) DO NOTHING;

-- The local test admin is a Platform Admin (owner RBAC rule: only a platform admin creates projects). The INSERT above
-- does not change a row that already exists in a kept volume, so the flag is set here as well. Only this login.
UPDATE users SET platform_admin = true WHERE login = 'e2e-admin';

INSERT INTO project_memberships (project_id, user_id, role)
SELECT p.id, u.id, m.role
FROM projects p
CROSS JOIN (VALUES ('e2e-requester', 'requester'), ('e2e-auditor', 'auditor'), ('e2e-admin', 'admin'))
  AS m(login, role)
JOIN users u ON u.login = m.login
WHERE p.slug = 'proj-demo'
ON CONFLICT (project_id, user_id) DO NOTHING;
