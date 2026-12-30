# Team 1 board · Stages A-D

Lead: Isha Kapoor. 2026-12-30, HEAD 66f539c plus uncommitted work. Static review of TASKS.md, TRACEABILITY.md,
EVIDENCE.md, XFAIL_REGISTER.md and code. No row is verified: none has a pass on a committed revision.

## Open per task

| Task | Missing or unverified | Next writer (verifier) | Exclusive paths |
|---|---|---|---|
| A01 | No browser evidence for loading, empty, denied, unavailable, demo, error states | Neha (Ritu) | web/app/page.tsx, web/app/{inventory,catalog/page.tsx,settings,projects,audit,agents}, web/components/ApiStates.tsx |
| A02 | SG form, subnet submit and review built, no browser run; EC2 compatibility checks missing | Ananya (Ritu) | web/components/{ResourceRequestForm,SubnetForm,SecurityGroupForm,ReviewSummary,use-reviewed-submit}, web/app/catalog/{[type],subnet,security-group} |
| A03 | No evidence. Static: several SubnetForm and SecurityGroupForm errors lack aria-describedby; group name has no maxLength 63; target change and focus need a browser run | Isha, after Ananya releases the forms (Ritu) | same form files, web/e2e/a03 (new) |
| B01 | Migration 0010 unverified; full suite not run; one earlier unexplained exit 1; membership DELETE grant (GAP-12) | Aman verifies; fixes Arjun | api/migrations/, api/app/db/schema.py, api/app/domain/request_state.py |
| B02 | GAP-20 rewrite awaits Zoya; 403 vs 404 xfail (obsolete); users.status update path undecided | Sana (Aman) | api/app/auth/, tests/unit/test_stage_ab_a_portal.py (B02 case), tests/db/test_m6_users_update_column_grant.py |
| B03 | Generic-path SG/subnet rule bypass fix (release blocking) still being verified | Rohan, running (Zoya) | api/app/services/{requests_db,resource_rules}.py, api/app/routers/requests_api.py |
| B04 | T-SI-01 two-process claim race xfail | Arjun (Aman) | api/app/services/request_queue.py (check Team 2 E03 first), tests/unit/test_stage_i_concurrency.py |
| B05 | T-SI-02/03 xfail; rmtree case must pass in the Linux container; GAP-33 | Arjun for Team 1 (Aman); Tanvi owns recovery | same as B04, tests/unit/test_workspace_cleanup.py |
| B06 | T-SI-19 late-commit order xfail; GAP-32; no event type for the new lifecycle transitions, so pages do not refresh on them | Rohan (Aman); event types need Arjun's schema.py | api/app/routers/events_api.py, web/lib/live-events.ts |
| B07 | Non-root boot, make-mock-source and validator service changed; fresh start and restart unproven | Nikhil, running (Aman) | docker-compose.yml, scripts/, api/Dockerfile |
| C01 | New states done in web (below). Open: subnet/SG refusals from the generic forms arrive as text detail and show no reason; contract test checks web to API only and skips inline `& {summary}` bodies; invalid JSON/schema/concealed cases (GAP-23) unrecorded; `vpc_name` xfail obsolete | Rohan (API field errors), then Isha (web) (Aman) | api/app/services/resource_rules.py; web/lib/api/, web/app/requests/new |
| C02 | 10 e2e opt-in cases never run; 3 flows skips (no seeded VPC); request page refresh on diff_submitted is fixme (E8-2) | Neha (Ritu) | web/components/LiveUpdates.tsx, web/app/api/events, web/e2e/acceptance, web/e2e/flows.spec.ts |
| C03 | S-1 to S-5, direct URLs, requester/auditor identities unverified | Sana (Ritu) | web/proxy.ts, web/lib/project-session.ts, web/app/{error,not-found}.tsx |
| C04 | No acceptance run, no S-8 decision | Meera (Naina) | docs/EVIDENCE.md entry |
| D01 | Inventory test fixes unverified; real discovery stays out of scope (simulated) | Aman verifies; fixes Aditya | api/app/discovery/, api/app/services/inventory*.py, api/app/routers/inventory_api.py |
| D02 | No controlled import path; two E.22 xfails ask for a Terraform generator and must be rewritten (diff eligibility check) | Aditya (Zoya) | as D01, tests/unit/test_stage_e_b_import_config.py |
| D03 | network_facts, subnets and resource_rules still import registry/mock_data (GAP-27); selectors unverified in browser | Ananya (Ritu) | api/app/registry/, api/app/routers/subnets.py |
| D04 | Visibility labels, errors, impact preview unverified; T-SI-04 xfail | Neha (Ritu), API part with Aditya | web/app/inventory, web/lib/inventory-view.ts |
| D05 | No independent D evidence | Meera (Naina) | docs/EVIDENCE.md entry |

## Writer change in this revision (C01/C02, unverified)

Web knows CodeCommitted, Planning, AwaitingApproval, Applying, Verifying: types, labels, tones, list filter, main
progress path, NeedsCorrection next steps. CodeReady and NeedsCorrection now display as "Code ready" and "Needs
correction"; e2e expectations updated, not run.

## Proposed dispatch (Aarav)

1. Aman: verify B01, D01 (running). Zoya: B02, B03.
2. Arjun: B04/B05 concurrency. Sana: C03 and B02 xfails. Aditya: D02.
3. After Rohan returns: B06 and C01 field errors. After B07: Ritu runs A01-A03, C02, C03 in the browser.
4. Neha is also F06 (Team 2): C02 first until F05 returns. F06 takes web/app/requests/[id]/page.tsx, released now.
5. Cross-team: services/lifecycle_store.py is not imported by any app module (Team 2 wiring).
