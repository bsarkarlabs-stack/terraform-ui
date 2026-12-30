# Requirement traceability

Columns: requirement, master clause, writer, verifier, implementation, test case, status, evidence, gaps.
"review" means code exists and is unverified (static review only). Evidence stays "-" until a verifier records it.
Only docs/EVIDENCE.md entries with a revision may be cited. Regenerate or edit rows as states change.

| Requirement | Master | Writer | Verifier | Implementation | Case | Status | Evidence | Gaps |
|---|---|---|---|---|---|---|---|---|
| R01 Inventory local branch, remotes by approved identity, HEAD, tree, worktrees, dirty files and reported checkpoints | 18 | Aarav | Naina | - | T-R01 | not started | - | GAP-01 GAP-02 GAP-29 |
| R02 Review 009b7ce decisions and tasks, 956d5d0 conflicts and 128141d coverage from local Git objects if present | 18 | Kavya | Naina | - | T-R02 | not started | - | GAP-02 GAP-03 GAP-04 GAP-06 GAP-11 |
| R03 Verify Windows prerequisites, local Docker Desktop, Node, Python, locks, executable bits and Compose topology | 18 | Nikhil | Aman | - | T-R03 | not started | - | GAP-06 GAP-13 GAP-14 GAP-15 GAP-16 GAP-26 GAP-29 |
| R04 Collect API, web, Playwright and security cases and establish a pre-fix baseline | 18 | Meera | Naina | - | T-R04 | not started | - | GAP-01 GAP-04 GAP-16 GAP-24 GAP-27 |
| R05 Reproduce reported unit, event and stale branch failures and map each to a current task | 18 | Kavya | Meera | - | T-R05 | not started | - | GAP-17 GAP-18 GAP-19 GAP-24 |
| R06 Verify agents and skill resolution, assign one writer per path and establish the 20-minute alignment check | 18 | Aarav | Naina | - | T-R06 | not started | - | GAP-06 GAP-11 GAP-31 |
| A01 Review dashboard, project navigation, inventory, catalog, settings, requests, code and plan screens | 4 | Neha | Ritu | web/app/ | T-A01 | review | - | - |
| A02 Restore complete EC2, subnet and security-group form paths and typed review screen | 4 | Ananya | Ritu | web/components/ResourceRequestForm.tsx | T-A02 | failed verification | FAIL working- ritu-saxena: browser findings, web fixes not re-verified | - |
| A03 Verify desktop layout, keyboard navigation and target changes in all critical forms. Mobile optional, out of scope this release (D-026) | 4 | Isha | Ritu | web/ | T-A03 | failed verification | FAIL working- ritu-saxena: browser findings, web fixes not re-verified | - |
| B01 Review the full Alembic graph, restricted runtime grants and fresh installation | 17.1-17.12 | Arjun | Aman | api/app/ | T-B01 | provisional pass | PASS working- aman-singh: trigger fix, verified before the freeze; rerun on df700b45 due | GAP-07 GAP-12 |
| B02 Enforce local-only identity, project and target roles and default-deny behavior | 17.1-17.12 | Sana | Aman | api/app/ | T-B02 | review | - | GAP-20 |
| B03 Unify portal and Cursor requests, provenance, normalization and idempotent writes | 17.1-17.12 | Rohan | Aman | api/app/ | T-B03 | review | - | - |
| B04 Enforce atomic claim, job, attempt, lease, audit, state version and monotonic epoch | 17.1-17.12 | Arjun | Aman | api/app/ | T-B04 | review | - | GAP-33 |
| B05 Implement heartbeat, expiry, release, failure and safe recovery on startup and intervals | 17.1-17.12 | Tanvi | Aman | api/app/ | T-B05 | review | - | GAP-33 |
| B06 Unify the replay cursor and enforce target-specific live events and immutable history | 17.1-17.12 | Rohan | Aman | api/app/ | T-B06 | review | - | GAP-20 GAP-32 |
| B07 Make Compose boot and restart reliable across db, migrate, api and web | 17.1-17.12 | Nikhil | Aman | docker-compose.yml | T-B07 | incorrect: mock source script missing | - | GAP-07 GAP-13 GAP-29 |
| C01 Reconcile web fields with FastAPI OpenAPI, request detail and malformed-input policy | 10.2, 17.8 | Isha | Aman | web/, api/app/routers/ | T-C01 | review | - | GAP-19 GAP-23 |
| C02 Wire dashboard creation, modification, claim, diff status and reconnect to the real local API | 10.2, 17.8 | Neha | Ritu | web/, api/app/routers/ | T-C02 | review | - | - |
| C03 Verify protected pages, route errors, requester and auditor visibility including direct URLs | 10.2, 17.8 | Sana | Ritu | web/, api/app/routers/ | T-C03 | review | - | GAP-20 |
| C04 Produce C acceptance evidence and record a reasoned S-8 local decision | 10.2, 17.8 | Meera | Naina | - | T-C04 | no evidence | - | GAP-07 |
| D01 Implement read-only discovery interface with controlled paginated AWS responses and isolated Git metadata | 7.1, 17.15 | Aditya | Aman | api/app/discovery/ | T-D01 | review | - | GAP-36 |
| D02 Implement S4 classification for configuration-only modify, managed change and controlled import | 7.1, 17.15 | Aditya | Zoya | api/app/routers/requests_api.py | T-D02 | partial: no import | - | GAP-34 |
| D03 Bind selectors to target data and migrate mock-registry consumers before retirement | 7.1, 17.15 | Ananya | Ritu | api/app/routers/subnets.py | T-D03 | incorrect: mock data | - | GAP-04 GAP-27 |
| D04 Refresh inventory safely with visible provenance, errors and change-impact previews | 7.1, 17.15 | Neha | Ritu | api/app/routers/inventory_api.py | T-D04 | review | - | - |
| D05 Close S-6, S-7 and the D portion of S-8 with independent evidence | 7.1, 17.15 | Meera | Naina | - | T-D05 | no evidence | - | GAP-07 |
| E01 Reconcile MCP registration, allowed tools, authorization and session credential transport | 6, 17.5 | Priya | Zoya | api/app/mcp_server.py | T-E01 | partial: session transport | - | GAP-08 GAP-17 |
| E02 Prove dashboard-to-Cursor and Cursor-to-dashboard request and context flow | 6, 17.5 | Priya | Zoya | api/app/mcp_server.py | T-E02 | review | - | - |
| E03 Bind disposable workspace to the verified base, session and diff reference | 6, 17.5 | Kabir | Zoya | api/app/services/workspace.py | T-E03 | incorrect: stack not bound | - | GAP-18 GAP-25 GAP-26 |
| E04 Cover simulated agent loss, heartbeat and manual versus reserved background behavior | 6, 17.5 | Tanvi | Aman | api/app/services/request_queue.py | T-E04 | review | - | GAP-08 GAP-33 |
| F01 Check changed paths, type, size, stacks, roots, dependencies and forbidden content before init | 17.14 | Karan | Zoya | api/app/domain/iac_static_checks.py | T-F01 | provisional pass | PASS working- zoya-mirza: tree changed during testing | GAP-05 GAP-22 GAP-25 |
| F02 Build isolated validator with offline provider mirror, approved local modules and immutable lock inputs | 17.14 | Omkar | Zoya | validator/ | T-F02 | failed verification | FAIL working- zoya-mirza: no worker wall limit | GAP-09 GAP-22 GAP-28 |
| F03 Run check-only formatting, pinned TFLint, Trivy and backend-disabled offline init and validate | 17.14 | Karan | Zoya | - | T-F03 | failed verification | FAIL working- zoya-mirza: false passed | GAP-05 GAP-09 GAP-16 GAP-22 |
| F04 Unify T-F10-01 response shape and bounded correction feedback to Cursor | 17.14 | Kabir | Zoya | api/app/domain/validation_feedback.py | T-F04 | partial: not wired | - | GAP-09 |
| F05 Implement local Git promotion, base verification, advisory locking and recovery | 17.14 | Karan | Zoya | api/app/domain/branch_naming.py | T-F05 | failed verification | FAIL working- zoya-mirza: stale result promotes | GAP-09 GAP-18 |
| F06 Integrate progress, validation report, corrected submission and local branch panel | 17.14 | Neha | Ritu | web/components/ValidationProgress.tsx | T-F06 | partial: not wired | - | GAP-09 |
| I01 Review image digests, dependency locks, non-root execution, headers and CSP | 11, 17.10 | Omkar | Zoya | docker-compose.yml | T-I01 | incorrect: root users | - | GAP-13 GAP-14 GAP-28 |
| I02 Reconcile RLS decision, role grants, audit immutability and target scope | 11, 17.10 | Arjun | Aman | api/migrations/ | T-I02 | partial: RLS undecided | - | GAP-12 |
| I03 Enforce references, rotation, redaction and test-only identity isolation | 11, 17.10 | Sana | Zoya | web/app/secrets/ | T-I03 | partial | - | GAP-21 |
| I04 Review the whole platform for local security readiness and outstanding live prerequisites | 11, 17.10 | Vikram | Zoya | - | T-I04 | missing | - | GAP-10 GAP-24 GAP-35 |
| G01 Build the offline source promotion, dispatch and run-correlation contract | 8 | Dev | Zoya | - | T-G01 | missing | - | GAP-05 |
| G02 Implement saved-plan metadata, independent policy and approval binding with test-only identities | 8 | Kabir | Zoya | - | T-G02 | missing | - | GAP-35 |
| G03 Implement serialized simulated apply, callback verification, partial failure handling and audit | 8 | Dev | Zoya | - | T-G03 | missing | - | - |
| G04 Complete code, plan, rejection, retry and run review UI | 8 | Isha | Ritu | - | T-G04 | missing | - | GAP-10 |
| H01 Pilot a private subnet in a synthetic Unified UAT network | 13 | Ananya | Ritu | - | T-H01 | missing | - | GAP-05 |
| H02 Pilot a dedicated EC2 stack against a synthetic existing VPC | 13 | Aditya | Zoya | - | T-H02 | missing | - | GAP-36 |
| H03 Pilot a shared security-group change and a separate import mapping | 13 | Dev | Zoya | - | T-H03 | missing | - | GAP-10 GAP-34 |
| J01 Complete test-only background executor with bounded retries, limits and cancellation | 6.3, 17.13 | Kabir | Zoya | api/app/services/background_executor.py | T-J01 | missing: seam only | - | - |
| J02 Exercise second-client provisioning, fake OIDC, managed DB policy and offboarding | 6.3, 17.13 | Sana | Aman | - | T-J02 | missing | - | GAP-10 GAP-24 |
| K01 Revalidate reported K-1 and K-2 screens and draft persistence | 5 | Sana | Ritu | web/app/onboarding/ | T-K01 | partial: no drafts | - | - |
| K02 Implement target, branch, backend and stack mapping forms | 5 | Ananya | Ritu | web/components/TargetForms.tsx | T-K02 | review | - | GAP-36 |
| K03 Implement scoped connection references and simulated connection tests | 5 | Sana | Aman | api/app/routers/project_admin_api.py | T-K03 | partial: no test route | - | - |
| K04 Implement project activation, role checks and verified mapping preview | 5 | Aditya | Zoya | - | T-K04 | missing | - | - |
| K05 Complete onboarding edit, rollback of unsaved input, disconnect and recovery UX | 5 | Isha | Ritu | - | T-K05 | missing | - | GAP-10 |
| Z01 Reconcile every stage and gap against one integrated release candidate | 18 | Kavya | Meera | - | T-Z01 | not started | - | GAP-11 GAP-30 |
| Z02 Run the entire final local suite including real PostgreSQL, browser, isolated runner and synthetic integrations | 18 | Meera | Naina | - | T-Z02 | not started | - | GAP-01 GAP-16 GAP-37 |
| Z03 Publish the exact verified platform candidate to the approved remote default branch | 18 | Aarav | Naina | - | T-Z03 | not started | - | GAP-30 GAP-35 GAP-37 |
| Z04 Test a fresh checkout of the published revision and issue the final evidence report | 18 | Vikram | Meera | - | T-Z04 | not started | - | GAP-37 |
| N01 Session credential transport and per-call session verification (E23-1) | 6.1, 17.5 | Priya | Zoya | api/app/mcp_server.py | T-N01: token not a tool argument; stale session denied | open | - | GAP-08 |
| N02 Benign fixture source script for the local stack | 17.3 | Nikhil | Aman | scripts/ | T-N02: fresh stack gets a readable fixture source | open | - | GAP-26 |
| N03 Optional read-only registry MCP (HashiCorp), off by default | 6.2, 15 | Kabir | Zoya | - | T-N03: core runs without it; registry toolset only, fixtures, no network in tests | accepted | PASS 7baa3dd zoya-mirza: 44 passed 3 xfailed on git archive | - |
| N04 GitHub and Bitbucket source adapters, tested on local Git | 2, 7.2 | Kabir | Aman | - | T-N04: both adapters against local bare repos; no real remote | accepted | PASS 9d6be53 aman-singh: local repositories only | - |
