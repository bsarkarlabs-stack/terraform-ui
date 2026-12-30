-- TEST-ONLY (T-D10-01, T-D10-03). Adds one fixture discovery run and its inventory items for proj-demo / unified-uat.
-- No AWS call is made: the e2e stack has no AWS account. The run is marked partial with error_code e2e_fixture, so it
-- is never a succeeded run and the Stage D pending panel stays visible. Every value is a fixture name, not a real one.
-- DEF-10: the stored statuses are honest for a partial run. No deployment is verified, so deployed and not_deployed are
-- stored as not_verified. A managed status with no stack linkage is stored as not_verified. Only the Git-defined VPC
-- and security group (stack e2e-network) keep managed, as their verified identity. The read paths apply the same gate again.
-- C02: e2e-managed-sg is a separate row, because the seed never updates e2e-web-sg in a kept volume. No managed subnet is
-- added to unified-uat: flows.spec.ts C4-5 checks that this target has none.
-- T-D04: e2e-managed-sg and e2e-modify-web-sg store used_by_count > 1, so change-impact is shared. INSERT uses WHERE NOT
-- EXISTS, so a kept volume keeps old empty attributes unless the UPDATE at the end of this file runs.
-- Idempotent: the run is added once, and each item is added only when its identifier is not yet in the target. The runtime role has no DELETE, so none is used.
\set ON_ERROR_STOP on

WITH t AS (
  SELECT tg.id, tg.project_id
  FROM targets tg
  JOIN projects p ON p.id = tg.project_id
  WHERE p.slug = 'proj-demo' AND tg.key = 'unified-uat'
),
r AS (
  INSERT INTO discovery_runs (
    project_id, target_id, account_ref, region, kind, status, error_code,
    idempotency_key, requested_by, item_count, started_at, finished_at
  )
  SELECT t.project_id, t.id, 'e2e-fixture-account', 'mock-region', 'aws', 'partial', 'e2e_fixture',
         'e2e-fixture-run-0001', 'e2e-fixture', 7, now(), now()
  FROM t
  WHERE NOT EXISTS (
    SELECT 1 FROM discovery_runs d WHERE d.target_id = t.id AND d.requested_by = 'e2e-fixture'
  )
  RETURNING id, project_id, target_id
),
run AS (
  SELECT id, project_id, target_id FROM r
  UNION ALL
  SELECT d.id, t.project_id, t.id FROM discovery_runs d JOIN t ON d.target_id = t.id
  WHERE d.requested_by = 'e2e-fixture'
)
INSERT INTO inventory_items (
  project_id, target_id, account_ref, region, stack, terraform_address, resource_type, identifier, name,
  source_status, deployment_status, ownership_status, attributes, observed_run_id, observed_at
)
SELECT run.project_id, run.target_id, 'e2e-fixture-account', 'mock-region', v.stack,
       v.terraform_address, v.resource_type, v.identifier, v.name,
       v.source_status, v.deployment_status, v.ownership_status, v.attributes, run.id, now()
FROM run
CROSS JOIN (VALUES
  (NULL, 'aws_subnet.app',                  'subnet',           'subnet-e2e-app',        'e2e-app-subnet',     'ok',      'not_verified', 'not_verified', '{}'::jsonb),
  (NULL, NULL,                              'vpc',              'vpc-e2e-shared',        'e2e-shared-vpc',     'ok',      'not_verified', 'unmanaged', '{}'::jsonb),
  (NULL, NULL,                              'subnet',           'subnet-e2e-unverified', 'e2e-unverified',     'partial', 'not_verified', 'not_verified', '{}'::jsonb),
  (NULL, 'aws_security_group.web',          'security_group',   'sg-e2e-web',            'e2e-web-sg',         'ok',      'not_verified', 'not_verified', '{}'::jsonb),
  (NULL, NULL,                              'ami',              'ami-0e2e0001',          'e2e-base-ami',       'ok',      'not_verified', 'unmanaged', '{}'::jsonb),
  (NULL, 'aws_iam_instance_profile.app',    'instance_profile', 'e2e-app-profile',       'e2e-app-profile',    'ok',      'not_verified', 'not_verified', '{}'::jsonb),
  (NULL, 'aws_route_table.private',         'route_table',      'rtb-e2e-private',       'e2e-private-rt',     'ok',      'not_verified', 'not_verified', '{}'::jsonb),
  ('e2e-network', 'aws_vpc.mock', 'vpc', 'vpc-mock-01', 'e2e-mock-vpc', 'ok', 'not_verified', 'managed', '{}'::jsonb),
  ('e2e-network', 'aws_security_group.web', 'security_group', 'sg-e2e-managed', 'e2e-managed-sg', 'ok', 'not_verified', 'managed',
   '{"used_by":"aws_instance.web,aws_instance.app","used_by_count":"2"}'::jsonb)
) AS v(stack, terraform_address, resource_type, identifier, name, source_status, deployment_status, ownership_status, attributes)
WHERE NOT EXISTS (
  SELECT 1 FROM inventory_items i WHERE i.target_id = run.target_id AND i.identifier = v.identifier
);

-- T-C02 modify. A second project, kept out of proj-demo: a repository connection would refuse every claim there (H5),
-- and flows.spec.ts C4-5 needs no managed subnet on that target. Fixture names only. No 12-digit account id, no ARN,
-- no credential. seed-inventory runs after the identity seed, so e2e-admin already exists. Re-running adds nothing.
INSERT INTO projects (slug, name, status)
SELECT 'proj-modify', 'Modify fixture (test only)', 'active'
WHERE NOT EXISTS (SELECT 1 FROM projects WHERE slug = 'proj-modify');

INSERT INTO project_memberships (project_id, user_id, role)
SELECT p.id, u.id, 'admin'
FROM projects p
JOIN users u ON u.login = 'e2e-admin'
WHERE p.slug = 'proj-modify'
  AND NOT EXISTS (
    SELECT 1 FROM project_memberships m WHERE m.project_id = p.id AND m.user_id = u.id
  );

INSERT INTO aws_accounts (
  project_id, label, environment, account_ref, read_role_ref, connection_status, status
)
SELECT p.id, 'Modify fixture account', 'uat', 'e2e-modify-account', NULL, 'unverified', 'active'
FROM projects p
WHERE p.slug = 'proj-modify'
  AND NOT EXISTS (
    SELECT 1 FROM aws_accounts a WHERE a.project_id = p.id AND a.label = 'Modify fixture account'
  );

INSERT INTO targets (project_id, aws_account_id, key, label, environment, region_label, status)
SELECT p.id, a.id, 'unified-uat', 'Unified UAT', 'uat', 'mock-region', 'active'
FROM projects p
JOIN aws_accounts a ON a.project_id = p.id AND a.label = 'Modify fixture account'
WHERE p.slug = 'proj-modify'
  AND NOT EXISTS (
    SELECT 1 FROM targets t WHERE t.project_id = p.id AND t.key = 'unified-uat'
  );

INSERT INTO repository_connections (
  project_id, label, provider, repo_ref, default_branch, credential_ref, status
)
SELECT p.id, 'e2e-modify-repo', 'github', 'e2e-fixture/network', 'main', NULL, 'active'
FROM projects p
WHERE p.slug = 'proj-modify'
  AND NOT EXISTS (
    SELECT 1 FROM repository_connections c WHERE c.project_id = p.id AND c.label = 'e2e-modify-repo'
  );

INSERT INTO stacks (project_id, target_id, repository_connection_id, source_dir, status)
SELECT p.id, t.id, c.id, 'e2e-network', 'active'
FROM projects p
JOIN targets t ON t.project_id = p.id AND t.key = 'unified-uat'
JOIN repository_connections c ON c.project_id = p.id AND c.label = 'e2e-modify-repo'
WHERE p.slug = 'proj-modify'
  AND NOT EXISTS (
    SELECT 1 FROM stacks s WHERE s.project_id = p.id AND s.target_id = t.id AND s.source_dir = 'e2e-network'
  );

WITH t AS (
  SELECT tg.id, tg.project_id
  FROM targets tg
  JOIN projects p ON p.id = tg.project_id
  WHERE p.slug = 'proj-modify' AND tg.key = 'unified-uat'
),
r AS (
  INSERT INTO discovery_runs (
    project_id, target_id, account_ref, region, kind, status, error_code,
    idempotency_key, requested_by, item_count, started_at, finished_at
  )
  SELECT t.project_id, t.id, 'e2e-modify-account', 'mock-region', 'aws', 'partial', 'e2e_fixture',
         'e2e-modify-fixture-run-0001', 'e2e-fixture', 2, now(), now()
  FROM t
  WHERE NOT EXISTS (
    SELECT 1 FROM discovery_runs d WHERE d.target_id = t.id AND d.requested_by = 'e2e-fixture'
  )
  RETURNING id, project_id, target_id
),
run AS (
  SELECT id, project_id, target_id FROM r
  UNION ALL
  SELECT d.id, t.project_id, t.id FROM discovery_runs d JOIN t ON d.target_id = t.id
  WHERE d.requested_by = 'e2e-fixture'
)
INSERT INTO inventory_items (
  project_id, target_id, account_ref, region, stack, terraform_address, resource_type, identifier, name,
  source_status, deployment_status, ownership_status, attributes, observed_run_id, observed_at, source_revision
)
SELECT run.project_id, run.target_id, 'e2e-modify-account', 'mock-region', 'e2e-network',
       v.terraform_address, v.resource_type, v.identifier, v.name,
       'ok', 'not_verified', 'managed', v.attributes, run.id, now(),
       'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
FROM run
CROSS JOIN (VALUES
  ('aws_security_group.web', 'security_group', 'sg-e2e-modify-web', 'e2e-modify-web-sg',
   '{"used_by":"aws_instance.web,aws_instance.app","used_by_count":"2"}'::jsonb),
  ('aws_subnet.app',         'subnet',         'subnet-e2e-modify-app', 'e2e-modify-app-subnet', '{}'::jsonb)
) AS v(terraform_address, resource_type, identifier, name, attributes)
WHERE NOT EXISTS (
  SELECT 1 FROM inventory_items i WHERE i.target_id = run.target_id AND i.identifier = v.identifier
);

-- T-D04: kept volumes already have these rows with '{}'::jsonb. WHERE NOT EXISTS skips the INSERT, so rewrite attributes.
UPDATE inventory_items i
SET attributes = '{"used_by":"aws_instance.web,aws_instance.app","used_by_count":"2"}'::jsonb
FROM targets t
JOIN projects p ON p.id = t.project_id
WHERE i.target_id = t.id
  AND t.key = 'unified-uat'
  AND (
    (p.slug = 'proj-demo' AND i.identifier = 'sg-e2e-managed')
    OR (p.slug = 'proj-modify' AND i.identifier = 'sg-e2e-modify-web')
  );
