# Project task register

**Who does what now, on which laptop and in which files: [docs/TASK_REGISTER.md](docs/TASK_REGISTER.md).** Laptop 2 has K01-K05, J02, most of I01-I03, the I04 preparation and the performance scripts, in three waves, with its own team instead of the writer and verifier named below. Everything else is on Laptop 1, including the I04 sign-off.

**57 scoped tasks · 57 test IDs · 22 named agents**  
Start at R01. The rows below assign responsibility. [Status](status.md) and evidence determine which tasks are actually running or complete. Every ticket starts UNVERIFIED. Do not reimplement a working feature.
Dependency column (D-042): every entry is classified **technical** (code, tests or data depend on it) or **sequencing** (order only). An unclassified entry is technical until checked. Classification and evidence: `docs/CHECKPOINT.md` section 9.

| Work group | Cases | Exit rule |
|---|---:|---|
| [R · Recover and verify the baseline](.claude/tasks/00-reconcile.md) | 6 | Preserve all existing work. No upstream modification during recovery. |
| [A · Dashboard and forms](.claude/tasks/02-portal-form.md) | 3 | Genuine browser rendering against the current UI is required. Mark fixture data. |
| [B · Backend and database](.claude/tasks/02b-stage-b-backend.md) | 7 | Require real PostgreSQL 16, role separation, recovery and replay tests. |
| [C · Web and API integration](.claude/tasks/02c-stage-c-frontend-integration.md) | 4 | Verify the real local UI and API. Retain S-8 evidence separately by stage. |
| [D · Inventory and identity](.claude/tasks/02d-stage-d-aws-discovery-inventory.md) | 5 | Fixtures can prove local behavior. Real discovery requires I and authorized external access. |
| [E · Private Cursor integration](.claude/tasks/02e-stage-e-cursor-integration.md) | 4 | Manual Cursor acceptance requires a genuine IDE run. Keep that evidence pending when simulated. |
| [F · Independent validation](.claude/tasks/02f-stage-f-validation-and-local-branch.md) | 6 | E simulation opens independent F.1–F.4 only. Develop remaining local doubles independently. Real F5-3 requires genuine E and the real isolated runner. |
| [I · Hardening and live gate](.claude/tasks/02i-release-hardening.md) | 4 | I runs continuously. Verified operational controls are required for live release. Local evidence alone cannot open real deployments. |
| [G · Plan and apply workflow](.claude/tasks/02g-protected-workflows.md) | 4 | Real G needs D, genuine E and F, I, S2, Q-D, approved routing and independent deployment policy. This run uses doubles. |
| [H · Pilot scenarios](.claude/tasks/02h-pilots.md) | 3 | Real pilots need G and first-change authority. No actual AWS operation in this assignment. |
| [J · Enterprise and background modes](.claude/tasks/02j-enterprise.md) | 2 | Live J follows H, external authority and verified integrations. Preserve the manual option. |
| [K · Self-service configuration](.claude/tasks/02k-onboarding.md) | 5 | Parallel after dependencies below. Legacy OWN meanings require evidence. Real connectors inherit their gates. |
| [Z · Release, publish and verify](.claude/tasks/99-release.md) | 4 | No force push, no client repository. A bare-repository rehearsal proves only local publication mechanics. |

## Execution rules

1. Read the assigned stage sheet and matching test ID. Check local dependencies. A dash means no earlier task. A row with missing genuine evidence may unblock only compatible dummy work via the validated interface. No simulated prerequisite opens a live gate.
2. Reserve one writer per path. Record the exact base, scope, dependencies, anticipated risk and verifier. Use the names in [the roster](TEAMS.md). The PM dispatches work and owns integration. QA issues an independent verdict. Naina verifies process claims.
3. Record failing evidence first. Repair the smallest relevant area, rerun the focused regression and pass the result to the verifier. Keep implementation and verification separate. For a documentation or management row the checker audits the evidence.
4. Mark the stage sheet, append the run record and update the active summary. Release the file reservation. Immediately select another ready task. If an unknown requirement is discovered, create a numbered follow-up, link it to a test and keep the original history.
5. Before Z02 review all outstanding local work. Rerun the complete suite on the candidate that will actually be pushed. Z03 and Z04 always distinguish remote publication from local rehearsal.

## Assignment index

| ID | Writer | Verifier | Needs | Work | Case |
|---|---|---|---|---|---|
| R01 | Aarav | Naina | - | Inventory local branch, remotes by approved identity, HEAD, tree, worktrees, dirty files and reported checkpoints | T-R01 |
| R02 | Kavya | Naina | R01 | Review 009b7ce decisions and tasks, 956d5d0 conflicts and 128141d coverage from local Git objects if present | T-R02 |
| R03 | Nikhil | Aman | R01 | Verify Windows prerequisites, local Docker Desktop, Node, Python, locks, executable bits and Compose topology | T-R03 |
| R04 | Meera | Naina | R03 | Collect API, web, Playwright and security cases and establish a pre-fix baseline | T-R04 |
| R05 | Kavya | Meera | R02,R04 | Reproduce reported unit, event and stale branch failures and map each to a current task | T-R05 |
| R06 | Aarav | Naina | R01 | Verify agents and skill resolution, assign one writer per path and establish the 20-minute alignment check | T-R06 |
| A01 | Neha | Ritu | R03 | Review dashboard, project navigation, inventory, catalog, settings, requests, code and plan screens | T-A01 |
| A02 | Ananya | Ritu | A01 | Restore complete EC2, subnet and security-group form paths and typed review screen | T-A02 |
| A03 | Isha | Ritu | A02 | Verify desktop layout, keyboard navigation and target changes in all critical forms. Mobile is optional and out of scope for this release (D-026) | T-A03 |
| B01 | Arjun | Aman | R03,A01 | Review the full Alembic graph, restricted runtime grants and fresh installation | T-B01 |
| B02 | Sana | Aman | B01 | Enforce local-only identity, project and target roles and default-deny behavior | T-B02 |
| B03 | Rohan | Aman | B02 | Unify portal and Cursor requests, provenance, normalization and idempotent writes | T-B03 |
| B04 | Arjun | Aman | B03 | Enforce atomic claim, job, attempt, lease, audit, state version and monotonic epoch | T-B04 |
| B05 | Tanvi | Aman | B04 | Implement heartbeat, expiry, release, failure and safe recovery on startup and intervals | T-B05 |
| B06 | Rohan | Aman | B03 | Unify the replay cursor and enforce target-specific live events and immutable history | T-B06 |
| B07 | Nikhil | Aman | B01,B05,B06 | Make Compose boot and restart reliable across db, migrate, api and web | T-B07 |
| C01 | Isha | Aman | B03,A02 | Reconcile web fields with FastAPI OpenAPI, request detail and malformed-input policy | T-C01 |
| C02 | Neha | Ritu | C01,B06 | Wire dashboard creation, modification, claim, diff status and reconnect to the real local API | T-C02 |
| C03 | Sana | Ritu | C02,B02 | Verify protected pages, route errors, requester and auditor visibility including direct URLs | T-C03 |
| C04 | Meera | Naina | C03,A03,B07,R05 | Produce C acceptance evidence and record a reasoned S-8 local decision | T-C04 |
| D01 | Aditya | Aman | C01,B02 | Implement read-only discovery interface with controlled paginated AWS responses and isolated Git metadata | T-D01 |
| D02 | Aditya | Zoya | D01 | Implement S4 classification for configuration-only modify, managed change and controlled import | T-D02 |
| D03 | Ananya | Ritu | D01,A02 | Bind selectors to target data and migrate mock-registry consumers before retirement | T-D03 |
| D04 | Neha | Ritu | D02,D03,C02 | Refresh inventory safely with visible provenance, errors and change-impact previews | T-D04 |
| D05 | Meera | Naina | D04,C04 | Close S-6, S-7 and the D portion of S-8 with independent evidence | T-D05 |
| E01 | Priya | Zoya | D02,B05 | Reconcile MCP registration, allowed tools, authorization and session credential transport | T-E01 |
| E02 | Priya | Zoya | E01,D04 | Prove dashboard-to-Cursor and Cursor-to-dashboard request and context flow | T-E02 |
| E03 | Kabir | Zoya | E02 | Bind disposable workspace to the verified base, session and diff reference | T-E03 |
| E04 | Tanvi | Aman | E03,B05 | Cover simulated agent loss, heartbeat and manual versus reserved background behavior | T-E04 |
| F01 | Karan | Zoya | E04 | Check changed paths, type, size, stacks, roots, dependencies and forbidden content before init | T-F01 |
| F02 | Omkar | Zoya | E04 | Build isolated validator with offline provider mirror, approved local modules and immutable lock inputs | T-F02 |
| F03 | Karan | Zoya | F01,F02 | Run check-only formatting, pinned TFLint, Trivy and backend-disabled offline init and validate | T-F03 |
| F04 | Kabir | Zoya | F01 | Unify T-F10-01 response shape and bounded correction feedback to Cursor | T-F04 |
| F05 | Karan | Zoya | F03,F04 | Implement local Git promotion, base verification, advisory locking and recovery | T-F05 |
| F06 | Neha | Ritu | F05,C02 | Integrate progress, validation report, corrected submission and local branch panel | T-F06 |
| I01 | Omkar | Zoya | R03 | Review image digests, dependency locks, non-root execution, headers and CSP | T-I01 |
| I02 | Arjun | Aman | B02,B06 | Reconcile RLS decision, role grants, audit immutability and target scope | T-I02 |
| I03 | Sana | Zoya | B02 | Enforce references, rotation, redaction and test-only identity isolation | T-I03 |
| I04 | Vikram | Zoya | I01,I02,I03,F02 | Review the whole platform for local security readiness and outstanding live prerequisites | T-I04 |
| G01 | Dev | Zoya | F05,I03 | Build the offline source promotion, dispatch and run-correlation contract | T-G01 |
| G02 | Kabir | Zoya | G01 | Implement saved-plan metadata, independent policy and approval binding with test-only identities | T-G02 |
| G03 | Dev | Zoya | G02 | Implement serialized simulated apply, callback verification, partial failure handling and audit | T-G03 |
| G04 | Isha | Ritu | G03,F06 | Complete code, plan, rejection, retry and run review UI | T-G04 |
| H01 | Ananya | Ritu | G04,D05 | Pilot a private subnet in a synthetic Unified UAT network | T-H01 |
| H02 | Aditya | Zoya | G04,D05 | Pilot a dedicated EC2 stack against a synthetic existing VPC | T-H02 |
| H03 | Dev | Zoya | G04,D05 | Pilot a shared security-group change and a separate import mapping | T-H03 |
| J01 | Kabir | Zoya | H01,H02,H03 | Complete test-only background executor with bounded retries, limits and cancellation | T-J01 |
| J02 | Sana | Aman | H01,H02,H03,K05 | Exercise second-client provisioning, fake OIDC, managed DB policy and offboarding | T-J02 |
| K01 | Sana | Ritu | C01,B02 | Revalidate reported K-1 and K-2 screens and draft persistence | T-K01 |
| K02 | Ananya | Ritu | K01,D01 | Implement target, branch, backend and stack mapping forms | T-K02 |
| K03 | Sana | Aman | K02 | Implement scoped connection references and simulated connection tests | T-K03 |
| K04 | Aditya | Zoya | K03 | Implement project activation, role checks and verified mapping preview | T-K04 |
| K05 | Isha | Ritu | K04 | Complete onboarding edit, rollback of unsaved input, disconnect and recovery UX | T-K05 |
| Z01 | Kavya | Meera | R06,C04,D05,E04,F06,I04,G04,H01,H02,H03,J01,J02,K05 | Reconcile every stage and gap against one integrated release candidate | T-Z01 |
| Z02 | Meera | Naina | Z01 | Run the entire final local suite including real PostgreSQL, browser, isolated runner and synthetic integrations | T-Z02 |
| Z03 | Aarav | Naina | Z02 | Publish the exact verified platform candidate to the approved remote default branch | T-Z03 |
| Z04 | Vikram | Meera | Z03 | Test a fresh checkout of the published revision and issue the final evidence report | T-Z04 |

Use [test plan](.claude/tasks/TEST_PLAN.md), [gap review](docs/GAP_REVIEW.md), [local verification](docs/runbooks/LOCAL_TESTS.md) and [publication rules](docs/runbooks/RELEASE.md). Do not copy raw test output into this register.
