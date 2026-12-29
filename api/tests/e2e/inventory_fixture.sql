-- TEST-ONLY (T-D10-01, T-D10-03). Adds one fixture discovery run and its inventory items for proj-demo / unified-uat.
-- No AWS call is made: the e2e stack has no AWS account. The run is marked partial with error_code e2e_fixture, so it
-- is never a succeeded run and the Stage D pending panel stays visible. Every value is a fixture name, not a real one.
-- DEF-10: the stored statuses are honest for a partial run. No deployment is verified, so deployed and not_deployed are
-- stored as not_verified. A managed status with no stack linkage is stored as not_verified. Only the Git-defined VPC
-- (stack e2e-network) keeps managed, as its verified identity. The read paths apply the same gate again.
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
       v.source_status, v.deployment_status, v.ownership_status, '{}'::jsonb, run.id, now()
FROM run
CROSS JOIN (VALUES
  (NULL, 'aws_subnet.app',                  'subnet',           'subnet-e2e-app',        'e2e-app-subnet',     'ok',      'not_verified', 'not_verified'),
  (NULL, NULL,                              'vpc',              'vpc-e2e-shared',        'e2e-shared-vpc',     'ok',      'not_verified', 'unmanaged'),
  (NULL, NULL,                              'subnet',           'subnet-e2e-unverified', 'e2e-unverified',     'partial', 'not_verified', 'not_verified'),
  (NULL, 'aws_security_group.web',          'security_group',   'sg-e2e-web',            'e2e-web-sg',         'ok',      'not_verified', 'not_verified'),
  (NULL, NULL,                              'ami',              'ami-0e2e0001',          'e2e-base-ami',       'ok',      'not_verified', 'unmanaged'),
  (NULL, 'aws_iam_instance_profile.app',    'instance_profile', 'e2e-app-profile',       'e2e-app-profile',    'ok',      'not_verified', 'not_verified'),
  (NULL, 'aws_route_table.private',         'route_table',      'rtb-e2e-private',       'e2e-private-rt',     'ok',      'not_verified', 'not_verified'),
  ('e2e-network', 'aws_vpc.mock', 'vpc', 'vpc-mock-01', 'e2e-mock-vpc', 'ok', 'not_verified', 'managed')
) AS v(stack, terraform_address, resource_type, identifier, name, source_status, deployment_status, ownership_status)
WHERE NOT EXISTS (
  SELECT 1 FROM inventory_items i WHERE i.target_id = run.target_id AND i.identifier = v.identifier
);
