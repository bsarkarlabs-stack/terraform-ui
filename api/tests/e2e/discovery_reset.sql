-- TEST-ONLY (T-D10-02). Removes the discovery runs of the client-sandbox target of proj-demo that nothing references,
-- so the target starts with no run, as the spec expects. Runs of other targets, and any run that an inventory item or a
-- modify request still references, are kept. The owner role runs this (discovery_runs is not append-only). No AWS call.
\set ON_ERROR_STOP on

DELETE FROM discovery_runs d
USING targets t, projects p
WHERE d.target_id = t.id
  AND t.project_id = p.id
  AND p.slug = 'proj-demo'
  AND t.key = 'client-sandbox'
  AND NOT EXISTS (SELECT 1 FROM inventory_items i WHERE i.observed_run_id = d.id)
  AND NOT EXISTS (SELECT 1 FROM request_inventory_refs r WHERE r.observed_run_id = d.id);