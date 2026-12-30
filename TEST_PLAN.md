# Independent test plan

Timing of each test follows D-030 and `docs/TESTING_BACKLOG.md`. Later timing never removes a case.

Match each ID to a discovered suite and concrete assertion on the current revision. Cases below define behavior, independent of old filenames. Verify collection and actual execution. A targeted test is necessary during repairs. Run the full suite again before publication and on a fresh checkout after publication.

| Mode | Meaning | Evidence required |
|---|---|---|
| LOCAL | Actual application, isolated database, browser, offline CLI or local Git | Command, revision, environment identity, counts, exit code and checked behavior. |
| SIM | Actual application talking to controlled synthetic adapters | Fixture version, call ledger, expected outcome, denial behavior and zero unintended external calls. |
| LIVE | Authorized real service | Outside this assignment. Keep untested integrations marked pending. |

Use [local setup](../../docs/runbooks/LOCAL_TESTS.md) and [fixture rules](../../docs/runbooks/DUMMY_INTEGRATIONS.md). Keep a test ledger for each new candidate. Uncollected tests, xfail, skip, empty suites, timeouts and unsupported tools cannot count as a pass. Real and dummy cases may coexist in a single local release verdict. An unavailable external account is never a failure of an otherwise proven simulated path.

## R · Recover and verify the baseline

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-R01 | Naina | Compare the actual SHA with 3a7e01f and tree evidence. Record divergence, untracked work and inaccessible history without touching it. |
| T-R02 | Naina | List candidate paths and disposition per file. Verify no wholesale restore, destructive cleanup, history-only merge or automatic resurrection of old policy. |
| T-R03 | Aman | Run the isolated readiness probes. Record actual versions, resolved and unresolved pins, service list, mode evidence and an explicit Docker health result. |
| T-R04 | Naina | Capture collected counts, failures, import errors, unexpected skips, expected failures and unknown tools with revision. No suppressed cases. |
| T-R05 | Meera | Run the named selectors or identify their renamed equivalents. Distinguish reproduced, resolved, missing and blocked. Every open failure has a writer. |
| T-R06 | Naina | Record definition and invocation states separately, one timer or honest fallback, initial scope check and actual resource budget. |

## A · Dashboard and forms

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-A01 | Ritu | Exercise loading, empty, denied, unavailable, demo and error states. Inspect mock badges and prove no fake live success button. |
| T-A02 | Ritu | Verify each reviewed field and conditional section. Submit synthetic valid and invalid inputs. Confirm a secret value cannot be echoed or submitted. |
| T-A03 | Ritu | Render the desktop layout (1280 px), navigate without a mouse and change targets mid-edit. Confirm focus and reset behavior without hidden stale selections. Mobile/390 px is optional and out of scope for this release (D-026). |

## B · Backend and database

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-B01 | Aman | Upgrade an isolated PostgreSQL 16 database to one head. Check ORM consistency and prove no blanket DELETE, DDL or mutable audit history. Inspect 0009 explicitly. |
| T-B02 | Aman | Try unauthenticated, unknown project, target-only and revoked membership cases. Verify 401, concealed 404, safe denials and refusal of local_test outside local. |
| T-B03 | Aman | Submit equivalent origins and duplicate scoped keys. Verify recorded origins, stable replay, 409 for changed input, and no other actor's data. |
| T-B04 | Aman | Race two independent PostgreSQL clients. Verify one winner, one 409, one open job and one active attempt. Inject a failure and prove transaction rollback. |
| T-B05 | Aman | Expire one lease, restart, reclaim, replay the stale worker and retry a failed job. Observe one expiry event, a new attempt and no duplicate side effects. |
| T-B06 | Aman | Disconnect during writes, reconnect with Last-Event-ID and verify no missing, foreign or duplicated UI events. Check revocation and keep-alive comments. |
| T-B07 | Aman | Start a fresh project with one-shot migrations. Restart owned API and web containers and verify pending work and history survive. Preserve unrelated services. |

## C · Web and API integration

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-C01 | Aman | Compare every supported field. Verify a valid request, invalid JSON, invalid schema, authorized missing resource and concealed project denial with a documented contract. |
| T-C02 | Ritu | Use both origins and a simulated MCP client. Observe updates without refresh, exact state history, no duplicate events and no cross-project data. |
| T-C03 | Ritu | Run S-1 to S-5 cases. Preserve distinct unknown, forbidden, empty, failed and reconnect states under the correct identities. |
| T-C04 | Naina | A fresh browser and database run covers S-1 to S-5 and S-7. Aarav signs only verified scope and records remaining genuine tests. |

## D · Inventory and identity

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-D01 | Aman | Run two projects, two targets and multiple regions. Deny cross-scope, missing role, stale, throttled and partial responses. Assert zero real AWS traffic or state reads. |
| T-D02 | Zoya | Accept verified source with unknown deployment and no resource ID. Deny invalid revision, inactive connection, tag-only match or stale address. AWS-only stays import-only. |
| T-D03 | Ritu | Change VPC, subnet, AZ, image and account. Reject overlap, wrong architecture, wrong VPC or group. Verify stale selections clear and registry callers still work. |
| T-D04 | Ritu | Drive inventory refresh and provider failures during navigation. Verify stale data labels, import-only treatment, shared security-group impact and no cross-project bleed. |
| T-D05 | Naina | Verify T-D10-01/02/03 equivalents, desktop and access coverage with correct fixtures. Record D local decision separately from external discovery. Mobile is optional (D-026). |

## E · Private Cursor integration

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-E01 | Zoya | Compare the exact reviewed tool set. Deny unscoped, expired and stale calls. Verify no secret, unrestricted shell, raw state, arbitrary write or apply capability. |
| T-E02 | Zoya | Simulate both origins on real API and DB. Verify sanitized schema, target, active repo, revision and stack. Confirm TTL and allowed progress events including the 200-character limit. |
| T-E03 | Zoya | Submit controlled fixture changes. Verify clone-derived files, no commit on submit, no client edits, no symlink escape and no late submission after reassignment. |
| T-E04 | Aman | Kill a simulated worker and restart the API. Verify recovery, new epoch, one accepted diff and explicit unavailable external results. Investigate E.22 and E23-1 separately. |

## F · Independent validation

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-F01 | Zoya | Reject off-root, symlink, binary, oversized, workflow and unexpected script fixtures. Verify the init invocation count stays zero on rejection. |
| T-F02 | Zoya | Prove no egress, secrets or host socket. Reject a missing mirror entry, checksum mismatch, unapproved module and resource limit breach. Record real tool availability. |
| T-F03 | Zoya | Compare clean base to candidate and new findings. Verify unchanged bytes, local caches only, ordered phases and explicit tool errors. Preserve distinct simulated and actual results. |
| T-F04 | Zoya | Compare both consumers. Verify stable schema, safe messages, retry limits and terminal exhaustion. No platform-generated HCL fixes. |
| T-F05 | Zoya | Use an isolated bare fixture. Race requests and interrupt after commit. Verify exactly one request commit per accepted revision, no stale promotion and no remote push. |
| T-F06 | Ritu | Observe failed, corrected, retried and resumed requests through SSE. Record a simulated end-to-end outcome and keep genuine F5-3 separate. |

## I · Hardening and live gate

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-I01 | Zoya | Start isolated images with restricted identities. Verify actual UID, permissions, health, response headers and dependency reproducibility without disabling security checks. |
| T-I02 | Aman | Use the actual runtime role for two tenants. Exercise foreign keys, denied access, grant revocation, audit changes and pool reuse. Record justified RLS controls or compensating tests. |
| T-I03 | Zoya | Run synthetic secret canaries through errors, events, previews and exports. Verify benign tokenizer and numeric lifetime cases remain valid while similar real-value patterns are blocked. |
| T-I04 | Zoya | Inspect browser to runner boundaries, mounts and deny paths. Verify no real integration fallback. Record local security outcome and open genuine release controls separately. |

## G · Plan and apply workflow

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-G01 | Zoya | Use a local source and fake protected workflow. Distinguish workflow ref and exact source SHA. Reject mismatched branch, tenant, account, role or backend before simulated init. |
| T-G02 | Zoya | Reject requester self-approval, wrong approver, replaced artifact, stale commit, wrong backend, expiry and replay. Require new simulated plan and approval on change. |
| T-G03 | Zoya | Queue two operations on one state. Observe one active run, duplicate callback rejection, no blind retry on partial failure and verified sanitized summaries. |
| T-G04 | Ritu | Verify create, change, replace, destroy counts, approval identity, run links, target, stale reason and simulated banner. No raw saved plan or secret data in responses. |

## H · Pilot scenarios

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-H01 | Ritu | Exercise CIDR, AZ and route-table checks. Assert expected one addition and no collateral replacement, cluster attachment or client reuse of the test plan. |
| T-H02 | Zoya | Check verified image architecture, subnet, IAM, security groups, encrypted disks, dependency metadata and unique synthetic backend. Reject incompatible combinations. |
| T-H03 | Zoya | Show every affected resource and require a separate simulated approval. Reject broad ingress by default. An import maps one existing object and creates no duplicate. |

## J · Enterprise and background modes

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-J01 | Zoya | Simulate cancellation and restart during work. Verify no duplicate result, manual mode remains available and real unattended execution stays disabled. |
| T-J02 | Aman | Use a fake IdP and local TLS policy cases. Revoke the second tenant, verify isolation, reference invalidation and preservation of audit history. No borrowed SBE values. |

## K · Self-service configuration

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-K01 | Ritu | Create and reopen a local onboarding draft. Verify unauthorized edits, version conflict, required inputs and a safe cancel path. |
| T-K02 | Ritu | Test missing environment pairs, duplicate keys, mismatched target and a cyclic dependency. Only validated available pairs can be selected. |
| T-K03 | Aman | Test Git, AWS, workflow and MCP references. Reject raw credentials and foreign references. Surface unavailable status and audited retry without external calls. |
| T-K04 | Zoya | Switch tenants with the same display name. Prove configuration cannot cross tenants, each routing preview is scoped and fixtures cannot activate a live target. |
| T-K05 | Ritu | Exercise stale save, lost connection, permission removal and reconnect. Verify complete local path and record unresolved historical OWN definitions. |

## Z · Release, publish and verify

| Case | Verifier | Setup, action and expected result |
|---|---|---|
| T-Z01 | Meera | Verify changed files, no unexpected work, one migration head, no unresolved required local gaps, complete case coverage and a clean candidate excluding private evidence. |
| T-Z02 | Naina | Require complete collection, zero required failures or unexecuted local cases, fresh builds, restart tests, accessibility and tenant isolation. Repair failures and repeat on the final revision. |
| T-Z03 | Naina | Check remote identity, symbolic HEAD, branch protections and fast-forward ancestry. Verify remote SHA. If unavailable, test a local bare push separately and report remote pending. |
| T-Z04 | Meera | Rerun full local regression on the fetched SHA with new isolation. Verify publication and test verdict separately. For rehearsal report LOCAL ONLY. A failed post-push check reopens repair and retest. |

## C/D stabilization crosswalk

These old references identify intent, not proof that an old test still exists. Verify the current equivalent.

| Legacy item | Required behavior | Current cases |
|---|---|---|
| S-1 / T-C10 | Loading, empty, error and unknown-project handling | T-A01, T-C03 |
| S-2 / T-C17 | Protected deep links and appropriate missing-resource behavior | T-B02, T-C03 |
| S-3 / T-C4 and T-C5 | Claimed request and submitted revision visible on the connected UI | T-C02, T-E03 |
| S-4 / T-C7 | Outage, reconnect, replay and target isolation | T-B06, T-C02 |
| S-5 / T-C8 and T-C9 | Correct requester and auditor identities | T-B02, T-C03 |
| S-6 / T-D10-01 through 03 | Inventory, refresh and supported selectors | T-D01, T-D03, T-D04 |
| S-7 | Independent evidence including desktop accessibility. Mobile is optional and out of scope for this release (D-026) | T-A03, T-C04, T-D05 |
| S-8 | Aarav records distinct C and D decisions after Meera's independent checks | T-C04, T-D05 |

S-4 here is the historical replay test. The decision S4 in the master is the configuration-only modify rule. Verify that separately with T-D02.

## Mandatory final checks

- API static analysis and type checking, complete test collection and all local unit and integration cases, PostgreSQL 16 migrations, runtime-role denials, concurrency, restart and replay.
- Web dependency resolution, lint, types, unit tests, production build and Playwright `--project=desktop` against a fresh stack at 1280 px. Collect and run every applicable desktop test. Check keyboard, wrong project, unauthorized identities, target switches and reconnect. Mobile Playwright (`--project=mobile`, `--project=mobile-acceptance`, `@mobile`) is optional and out of scope for this release (D-026).
- Both request origins. S4, three forms, new root proposal, import, mock approvals, simulated application, partial failure, offboarding and two-tenant denial. Confirm zero cloud traffic and no embedded client secrets.
- Review the offline runner and its failure behavior, enforce real check-only validation on trusted controlled fixtures when the stage requires it. Test gating when prerequisites are unavailable. Preserve a separate real Cursor acceptance hold.
- Check the staged file list, executable modes where required, secrets, package lock integrity, container boundaries, migration head, startup and health. Reproduce the exact candidate in a fresh local clone before any remote write.
- Repeat after publication against the actual fetched commit. Repair forward and rerun on change. Preserve the first failure. A rehearsal cannot satisfy remote verification.
