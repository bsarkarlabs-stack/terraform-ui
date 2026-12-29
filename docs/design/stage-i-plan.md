# Stage I plan: production readiness

Status: **DRAFT for owner review (29 Dec 2026).** This document locks no decision. Every open choice is marked **PENDING** and listed in section 9 "Owner decisions needed". Nothing here is built until the owner accepts the plan and the leader writes the phase file.

Base: commit `4a4f07b` (`tl/d10-base-merge`). Branch for this document: `docs/stage-i-plan`.

Related: [architecture section 17.13](../../SBE_AI_Terraform_Platform_Architecture.md) (roadmap, Stage I is a gate before G and H), [docs/decisions.md](../decisions.md), [status.md](../../status.md) (items D1, D13 to D16), [database design](database.md), [secrets design](secrets-and-credentials.md) (section 12, Stage I items), [phase 02h](../../.claude/tasks/02h-architecture-gap-tasks.md), [phase 08 later items](../../.claude/tasks/08-later.md).

Note on IDs: task IDs in this plan are `SI-n`, test IDs are `T-SI-nn`, and owner decision IDs are `OD-nn`. They are local to this plan. They do not replace the owner input IDs `I-1` to `I-4` or the secrets items `O-1` to `O-7`.

---

## 1. Purpose and gate

Stage I is the release-hardening stage. It makes the platform fit for production use, which means multi-process operation, managed PostgreSQL, separated database roles, TLS and encryption at rest, a real secret store, audit retention and access rules, and a full security review.

Gate rule (owner, 28 Dec 2026, and architecture 17.13): **Stage I blocks Stages G and H.** No real AWS, GitHub Actions deployment or real GitHub push may run until Stage I is accepted. Stage I runs alongside B to H, so parts of it can start early. The gate itself opens only when all Stage I acceptance tests pass and the owner signs off (SI-12).

Small security items are also done inside every earlier stage (architecture 17.13). Stage I closes what is left.

## 2. Inputs already fixed by the owner

These are recorded decisions or owner statements. This plan builds on them and does not change them.

| # | Input | Source | Status |
|---|---|---|---|
| F-1 | The API runs with one worker (`--workers 1` in `api/Dockerfile`). Multi-process concurrency is a **mandatory Stage I item** before any production or multi-instance use. Stage I may not close without it. | decisions.md, "Single API process and the multi-process limitation" (29 Dec 2026); status.md D16 | Fixed |
| F-2 | Managed PostgreSQL for future production. Local Docker PostgreSQL 16 for the pilot. | decisions.md, database design section 1 | Fixed for direction; placement is OD-01 |
| F-3 | Two database roles from local development onward: a migration (owner) role and an application role. The application role owns nothing and has no DDL. | database design rule 4; decisions.md (28 Dec 2026) | Fixed |
| F-4 | TLS and encryption at rest for production only. | database design section 1 | Fixed for direction; details are OD-07, OD-08 |
| F-5 | Audit: no automatic audit deletion during the pilot. Audit read access: project admins and auditors (pilot). | decisions.md, "Stage B decisions" | Pilot rule fixed; production rule is OD-05, OD-06 |
| F-6 | No Redis, Kafka, Celery or separate worker service unless a need is shown and the owner decides. | database design (header); decisions.md (28 Dec 2026, keep it simple) | Fixed |
| F-7 | `.terraform.lock.hcl` is required in each applicable Terraform root stack. Cursor must never modify or delete it. Provider upgrades are never automatic. | Owner decision of 29 Dec 2026, recorded in commit `81a2e9b` on the leader's branch. **That commit is not in base `4a4f07b`**; the leader confirms it when integrating. | Fixed; Stage I adds a release check (SI-9) |
| F-8 | Stage I adds AWS Secrets Manager with KMS (or the company vault) as the secret provider. Pilot uses Compose file secrets. | secrets design section 2 and 12 | **Proposed**, owner review pending (OD-09) |
| F-9 | Pinned Terraform version and committed provider lock file. `permissions: contents: read` by default in workflows. | `.claude/tasks/RULES.md` | Rule (fixed) |

## 3. Scope

In scope for Stage I:

1. Multi-process API concurrency (clone folder, claim, sweep, scheduled slots) with two-process tests.
2. Managed PostgreSQL for production, with migration, backup and restore runbook.
3. Separate migration and application roles in the managed database, with start-up checks.
4. TLS in transit and encryption at rest for database, backups and secret store.
5. Audit retention rules, audit access rules and audit export without secrets.
6. Secret reference store: the `aws_secrets_manager` provider (stubbed in tests), write-only value entry, rotation and disconnect flow (secrets design SEC-I1 to SEC-I4).
7. Full secret-leak scan (SEC-I5) and security review of credential paths (SEC-I6).
8. Web and container hardening: CSP and security headers (status D13), pinned image digests (status D14).
9. Dependency and Terraform lock discipline: Python lock file (status D1), pinned Terraform version, lock-file check per root stack (F-7).
10. Live-update review: SSE hold rule for long transactions (decisions, routine decision 1), and the RLS decision.
11. Full-platform security review, token rotation, and a guardrail that no new service or queue is added.
12. Stage I gate: regression, QA acceptance, owner sign-off.

## 4. Out of scope

- Real AWS, real GitHub, real Cursor and real `terraform apply` calls. Stage I tests use stubs, fixtures and the local stack. Real checks wait for the owner's setup and are reported as **built, awaiting real test**.
- Stage G (GitHub source connection, plan and apply workflows, approval) and Stage H (pilots). Stage I only removes blockers for them.
- Cursor background worker (phase 08, L-1), drift detection (L-4), destroy workflow (L-5), EKS stacks (L-6), client onboarding (L-7).
- Company SSO implementation (Stage J, SEC-J1). Whether SSO is needed before production is OD-18.
- Import workflow (Stage H-IMP).
- Any Redis, Kafka, Celery, message queue, search service or second AI provider. See SI-11.3.
- Changes to `docs/decisions.md`, `status.md` or phase files. The leader makes those changes after owner review.

## 5. Sequencing and dependencies

| Task | Earliest start | Depends on | Notes |
|---|---|---|---|
| SI-1 Multi-process concurrency | After Stage E claim and lease code is stable | Stage B.4, B.6; Stage D.8 (scheduled slots); Stage F.10 (advisory lock pattern) | Touches the claim and sweep paths that Stage E uses. Needs OD-03 and OD-20. |
| SI-2 Managed PostgreSQL | After OD-01 and OD-02 | SI-3, SI-4 | Needs the owner's hosting choice. |
| SI-3 Roles | With SI-2 | SI-6 (role secrets) | Can be tested on local PostgreSQL first. |
| SI-4 TLS and encryption | With SI-2 | OD-07, OD-08 | |
| SI-5 Audit retention and access | Now for the design; production rule after OD-05, OD-06 | Stage B audit tables | Design only until OD-05 and OD-06 are answered. |
| SI-6 Secret store | After secrets design is accepted (OD-09, OD-10) | Stage D secret broker (SEC-D1-x) | No provider is writable in the browser before SI-6.2 is accepted. |
| SI-7 Leak scan | Last code task before the gate | SI-5, SI-6 | Scans all surfaces that exist at that time. |
| SI-8 Web and container hardening | Any time after Stage C | None | Small, can run in parallel. |
| SI-9 Locks and versions | Any time | OD-14, OD-15 | Lock-file check needs Stage F validator (F.7). |
| SI-10 Live-update review | After Stage E load is measured | OD-13 | Review only unless measured load requires a change. |
| SI-11 Security review and guardrail | Last | All tasks above | Final review before the gate. |
| SI-12 Gate | Last | All | Owner sign-off. |

Parallelism: SI-8 and SI-9 may run while Stages E and F are in progress, because they do not touch the claim path. SI-1 must not run in parallel with a change to the claim or sweep code.

## 6. Tasks

Each task lists its subtasks, the acceptance tests it must pass (section 7), and its owner decisions (section 9). Developers implement one task at a time, in their own worktree, under the rules in `.claude/tasks/ORCHESTRATION.md`.

### SI-1 Multi-process API concurrency (mandatory, status D16)

Problem: the API runs `--workers 1`. The in-process lock, the sweep loop and the clone folder logic assume one process. With two processes, one process can remove a clone while another claims the same request. The store compare-and-set and lease fencing protect state, but not the clone folder.

- [ ] SI-1.1 Inventory every process-local assumption: the in-process lock, the sweep loop, clone folder removal and claim, and the scheduled discovery slot. Record each in the phase file with its file and test.
- [ ] SI-1.2 Serialize clone removal and claim for each request. Provisional choice: a PostgreSQL advisory lock keyed by request ID, in the same transaction as the claim, matching the pattern in F.10-3. The alternative is store-owned fencing for the clone folder. Choice: OD-03. No new lock service.
- [ ] SI-1.3 Make the sweep and recovery loop safe with several processes: each expired lease is recovered once, using row locks (`FOR UPDATE SKIP LOCKED`, already in the design) and the same transaction rules.
- [ ] SI-1.4 Scheduled discovery slots: one run per slot even with several processes, using a unique slot key or an advisory lock (test D8-3).
- [ ] SI-1.5 Worker count: make the number of API workers a setting. Default and maximum: OD-04. The Dockerfile default changes only after the owner decides.
- [ ] SI-1.6 Two-process test harness on PostgreSQL 16, run in the Compose `tests` service. No published ports beyond the test override.

Tests: T-SI-01 to T-SI-04.

### SI-2 Managed PostgreSQL for production

- [ ] SI-2.1 Choose the provider and placement (OD-01). The architecture roadmap places managed PostgreSQL in Stage J; the leader's Stage I brief lists it here. The owner decides which applies.
- [ ] SI-2.2 Provisioning method for the database. The platform does not run `terraform apply` against it in Stage I. Method and owner: OD-02.
- [ ] SI-2.3 Connection settings come from a secret reference (SI-6), not from `.env`.
- [ ] SI-2.4 Migration check on the managed database, through the migration role only: `upgrade head`, `downgrade base`, `upgrade head` (database rule 5).
- [ ] SI-2.5 Backup and point-in-time restore drill into a separate instance. Recovery targets: OD-12.
- [ ] SI-2.6 Runbook: create and rotate the two role passwords, restore, and check the restored audit rows.

Tests: T-SI-05, T-SI-06.

### SI-3 Separate migration and application roles in production

- [ ] SI-3.1 `sbe_owner` is used only by the migrate job. `sbe_app` is used by the API and the recovery loop. The owner credential is not mounted into the API container.
- [ ] SI-3.2 On the managed database, `sbe_app` has no DDL, no DELETE on any table, no table ownership, no `CREATEROLE`, `CREATEDB` or superuser. Public schema privileges are revoked from `PUBLIC`.
- [ ] SI-3.3 Role creation script for the managed database, run once by the owner. Passwords come from the secret store, not from the repository.
- [ ] SI-3.4 Start-up check (proposed): the API refuses to start if its database role has DDL or owner rights. This is a fail-closed check, in the same style as the local-only identity check.

Tests: T-SI-07.

### SI-4 TLS and encryption at rest

- [ ] SI-4.1 Database connections outside local development use TLS with certificate verification (`verify-full`) and a CA bundle. A plain or wrong-CA connection is refused.
- [ ] SI-4.2 TLS for API and web endpoints. The termination point and certificate source are OD-07. Until then, the local stack stays on 127.0.0.1 without TLS, and this is recorded as a limitation.
- [ ] SI-4.3 Encryption at rest for database storage and backups with a KMS key. Key owner and rotation period: OD-08.
- [ ] SI-4.4 Audit exports, backups and the secret store (SI-6) use encryption at rest. No plaintext copy is written to the repository or to a workspace.
- [ ] SI-4.5 Verification record: the encryption and TLS settings are checked and recorded as flags and status only, with no account IDs, ARNs or hostnames in the repository.

Tests: T-SI-08, T-SI-09.

### SI-5 Audit retention and access

Pilot rules already fixed: no automatic deletion, read by project admins and auditors. The production rules are open.

- [ ] SI-5.1 Retention period and archive rule for production: OD-05. Until then, nothing is deleted.
- [ ] SI-5.2 Keep the append-only triggers and grants (database rule 2). If an archive is approved, rows are copied to the archive first, and the copy is verified before any owner-approved job removes them. The job is a separate, audited, owner-approved action.
- [ ] SI-5.3 Read access: project admins and auditors (pilot). Production role mapping: OD-06. Viewers and requesters get 403.
- [ ] SI-5.4 Reading the audit log is itself recorded as an audit event (proposed, not yet decided).
- [ ] SI-5.5 Audit export contains no secret values, tokens or raw state (checked by SI-7).

Tests: T-SI-10, T-SI-11.

### SI-6 Secret reference store and the production secret provider (secrets design SEC-I1 to SEC-I4)

- [ ] SI-6.1 `aws_secrets_manager` provider, with a KMS key scoped to the secret, behind the existing `SecretProvider` interface. Tests use a stub; no real AWS call. Provider choice: OD-09. Access and read role: OD-10.
- [ ] SI-6.2 Write-only value entry endpoint (SEC-I2). Body size limit. Success returns the new fingerprint only. The value is never echoed or logged. The browser enables this only after the owner approves a writable provider.
- [ ] SI-6.3 Rotation runbook and reminders. Access-key fallback rules (OD-10).
- [ ] SI-6.4 Disconnect flow, tested end to end (SEC-I4).
- [ ] SI-6.5 Two-person rule for replacing or revoking production credentials (OD-10).

Tests: T-SI-12, T-SI-13.

### SI-7 Secret-leak scan (secrets design SEC-I5)

- [ ] SI-7.1 A repeatable scan, run locally, of: application logs, a database dump, API responses, audit events, workspace files and built images. It looks for secret patterns and for sentinel values planted in each provider.
- [ ] SI-7.2 Scan staged files before every commit (existing `git grep --cached` rule). The scan is part of the gate, not a CI deploy step.
- [ ] SI-7.3 Any hit is a blocker. Findings are fixed in the owning task, not waived.

Tests: T-SI-14.

### SI-8 Web and container hardening (status D13, D14)

- [ ] SI-8.1 Content Security Policy and security headers (frame-ancestors, referrer policy) in the Next.js configuration. Policy details: OD-16.
- [ ] SI-8.2 Base images pinned by digest, with the registry check recorded. Registry and tag policy: OD-16.
- [ ] SI-8.3 Containers run as a non-root user, with a read-only root filesystem where the image allows it (proposed).

Tests: T-SI-15, T-SI-16.

### SI-9 Dependency and Terraform lock discipline (status D1, owner rule F-7)

- [ ] SI-9.1 Python lock file (status D1). Tool: OD-14. The lock file is used by the image build. The current exact pins stay until then.
- [ ] SI-9.2 Terraform version pinned in the platform image and in the validator. Version value: OD-15.
- [ ] SI-9.3 Lock-file check per applicable root stack: each root stack has a `.terraform.lock.hcl`. The check reads presence only. A Cursor-produced diff that adds, changes or deletes a lock file is rejected by the Stage F validator (F.7-3). Provider upgrades are a manual, owner-approved change.
- [ ] SI-9.4 Provider version pin for production (the 5.100.0 pin is provisional, decisions.md O-2). Confirm or change: OD-15.

Tests: T-SI-17, T-SI-18.

### SI-10 Live-update review and RLS decision

- [ ] SI-10.1 Review the SSE hold rule (a newly visible event is held while an older transaction is still open) against the real transaction lengths seen in Stages D and F. Set a maximum hold time: OD-13.
- [ ] SI-10.2 Replace the one-second polling with LISTEN/NOTIFY only if measured load needs it. The event contract does not change in either case.
- [ ] SI-10.3 Row-Level Security decision (architecture 17.13). Current design: application checks and composite foreign keys only. Decision: OD-11. This plan does not lock it.

Tests: T-SI-19.

### SI-11 Security review, token rotation and the no-new-service guardrail

- [ ] SI-11.1 `/security-review` of the whole platform, and an independent review by the infrastructure-platform-architect. Every high or critical finding is fixed or accepted in writing by the owner.
- [ ] SI-11.2 Token rotation procedure for `SBE_MCP_TOKEN` and agent session credentials. The old credential is refused on the next call.
- [ ] SI-11.3 Guardrail check: the list of Compose services and the Python and npm dependency lists contain no Redis, Kafka, Celery, message queue, search service or second AI provider. Any addition needs a new owner decision (OD-17).
- [ ] SI-11.4 Session credentials never appear in model-visible content (decisions.md, owner decision 3). Re-check after all Stage I changes.

Tests: T-SI-20, T-SI-21, T-SI-22.

### SI-12 Stage I gate and sign-off

- [ ] SI-12.1 Full regression on PostgreSQL, run in the Stage I Compose project: `ruff check`, `ruff format --check`, `mypy` (API); `npm run lint`, `npx tsc --noEmit`, `npm test`, `npm run build` (web); browser tests. Exact results recorded in the phase file.
- [ ] SI-12.2 QA-tester independent acceptance of every T-SI test. The QA tester reports; it does not change code.
- [ ] SI-12.3 Owner sign-off. The leader writes the gate decision in `docs/decisions.md`. Only then may Stages G and H start real work.

Tests: T-SI-23.

## 7. Acceptance tests

A test passes only when it runs against the stated real component (PostgreSQL 16 for database tests, the real browser for UI tests). Where a test needs a provider or account the owner has not yet set up, it is reported as **built, awaiting real test**, never as passed.

| ID | Test | Task |
|---|---|---|
| T-SI-01 | Ten concurrent claims on one request, from two API processes: exactly one winner and one lease | SI-1.2 |
| T-SI-02 | Clone removal by one process never removes a folder claimed by another process | SI-1.2 |
| T-SI-03 | An expired lease is recovered once with two processes; no duplicate events or audit rows | SI-1.3 |
| T-SI-04 | A scheduled discovery slot creates exactly one run with two processes (extends D8-3) | SI-1.4 |
| T-SI-05 | On the managed database (or its local stand-in in the test stack): `upgrade head`, `downgrade base`, `upgrade head` through the migration role | SI-2.4 |
| T-SI-06 | Restore drill into a separate instance: row counts and audit row checks match the source; measured against the targets in OD-12 | SI-2.5 |
| T-SI-07 | `sbe_app` cannot run DDL, DELETE or role creation; the API refuses to start with an owner or DDL-capable role | SI-3 |
| T-SI-08 | A plain or wrong-CA database connection is refused outside local development | SI-4.1 |
| T-SI-09 | Storage and backup encryption flags are set on the managed database; recorded as status only | SI-4.3, SI-4.5 |
| T-SI-10 | `UPDATE` and `DELETE` on audit rows are refused for every role; the row count does not drop (extends T-B1-x) | SI-5.2 |
| T-SI-11 | Audit read: viewer and requester get 403; admin and auditor get 200 | SI-5.3 |
| T-SI-12 | Write-only endpoint: an oversized body is refused with a structured error; success returns the fingerprint only, with no echo | SI-6.2 |
| T-SI-13 | Sentinel in the `aws_secrets_manager` stub never appears in API responses, logs, database rows, audit events or errors (extends SEC-T01); a revoked reference is refused on the next call (SEC-T02) | SI-6.1, SI-6.4 |
| T-SI-14 | Sentinel and secret-pattern scan of logs, database dump, API responses, audit events, workspace files and built images: zero hits | SI-7 |
| T-SI-15 | The security-header policy is present on every web response; the browser run shows no policy violation on the main pages | SI-8.1 |
| T-SI-16 | Every image reference is pinned by digest; a tag-only reference fails the check | SI-8.2 |
| T-SI-17 | Each applicable root stack has a `.terraform.lock.hcl`; a Cursor diff that adds, changes or deletes it is rejected | SI-9.3 |
| T-SI-18 | A clean build from the Python lock file installs the same versions every time | SI-9.1 |
| T-SI-19 | Events held during a long open transaction are delivered in id order after commit; the maximum hold time is enforced | SI-10.1 |
| T-SI-20 | The guardrail check finds no Redis, Kafka, Celery, queue, search service or second AI provider | SI-11.3 |
| T-SI-21 | After token rotation, the old `SBE_MCP_TOKEN` and the old agent session credential are refused on the next call | SI-11.2 |
| T-SI-22 | `/security-review` and the architect review report no open high or critical finding | SI-11.1 |
| T-SI-23 | Full regression on PostgreSQL passes; QA acceptance and owner sign-off are recorded | SI-12 |

## 8. Quality gates and rules

Every Stage I task follows `.claude/tasks/ORCHESTRATION.md` (definition of done) and `.claude/tasks/RULES.md`. In particular:

- No code, secret value, account ID, ARN or real hostname in this document or in committed examples. Use placeholders such as `<managed-db-host>`.
- No authentication bypass or debug login in application code. Browser test identities come from the test compose override only.
- No real AWS, GitHub or Cursor call in any test. Stubs and fixtures only.
- `ruff`, `mypy`, web lint, `tsc` and tests pass for every touched file.
- Secret scan on staged files before every commit.
- `/code-review` per milestone; `/security-review` before the gate (RULES).
- The leader updates `status.md` and `docs/decisions.md`. Developers do not edit them.

## 9. Owner decisions needed

All items are **PENDING**. None is locked by this plan. "Recommendation" is the Tech Lead's suggestion for the owner to accept or change.

| ID | Question | Recommendation | Status | Blocks |
|---|---|---|---|---|
| OD-01 | Managed PostgreSQL: which provider, and is it a Stage I item or a Stage J item (architecture 17.13 says J)? | Decide with OD-02; the leader's Stage I brief puts it in Stage I | PENDING | SI-2, SI-3, SI-4 |
| OD-02 | Where do the API, web and database run in production (status D15), and how are they provisioned? | Decide before SI-2 starts | PENDING | SI-2, SI-4, SI-6 |
| OD-03 | Multi-process mechanism: per-request advisory lock, or store-owned fencing for the clone folder | Per-request advisory lock, in the claim transaction (same pattern as F.10-3) | PENDING | SI-1.2 |
| OD-04 | Production API worker count (default and maximum), and whether the Dockerfile default changes from 1 | Start with 1 worker per container and scale by container count, after SI-1 tests pass | PENDING | SI-1.5 |
| OD-05 | Audit retention period for production, archive rule, and whether any row may be removed | Keep everything until a period is set; archive before any removal | PENDING | SI-5.1, SI-5.2 |
| OD-06 | Audit access in production: keep project admins and auditors; is "auditor" a project role or a company group from SSO | Keep the pilot roles; map SSO groups in Stage J | PENDING | SI-5.3 |
| OD-07 | TLS termination point and certificate source (company CA, cloud load balancer, or a proxy in the stack) | Terminate at the platform's ingress outside the app; no new service in the stack | PENDING | SI-4.2 |
| OD-08 | KMS key owner, rotation period, and the company or client TLS and encryption requirements (database design section 10 item 3) | Key owned by the platform's account or the company; annual rotation as a starting point | PENDING | SI-4.3, SI-4.4 |
| OD-09 | Enterprise secret store (O-3): AWS Secrets Manager, or the company vault. Must be decided before Stage I starts | AWS Secrets Manager with KMS if the platform runs in AWS; otherwise the company vault | PENDING | SI-6.1 |
| OD-10 | Secret policies: expected account ID storage (O-1), access-key fallback (O-2), read role with external ID (O-4), GitHub App connection (O-5), two-person rule for production (O-6), pilot value entry (O-7) | Accept the recommendations in the secrets design, section 11 | PENDING | SI-6.1, SI-6.3, SI-6.5 |
| OD-11 | Row-Level Security: yes or no for production (architecture 17.13 "RLS decision") | No RLS; keep application checks and composite foreign keys (current design) unless a need is shown | PENDING | SI-10.3 |
| OD-12 | Backup recovery targets (RPO and RTO) for production | To be set by the owner from the business need | PENDING | SI-2.5, T-SI-06 |
| OD-13 | SSE maximum hold time for a long open transaction; heartbeat timeout (120 s) and lease TTL (15 min) acceptable for production (database design section 10 item 1) | Keep 120 s and 15 min; hold time set after SI-10.1 measurement | PENDING | SI-10.1, T-SI-19 |
| OD-14 | Python lock file tool: pip-tools or uv (status D1) | No recommendation until the owner chooses; either works with the current pins | PENDING | SI-9.1 |
| OD-15 | Terraform version to pin, and the production provider version (the 5.100.0 pin is provisional, decisions.md O-2) | Keep the current pin until the owner confirms | PENDING | SI-9.2, SI-9.4 |
| OD-16 | Content Security Policy details, and image registry and tag policy (status D13, D14) | Tech Lead drafts the policy in SI-8; owner reviews | PENDING | SI-8.1, SI-8.2 |
| OD-17 | Confirm no Redis, Kafka, queue or second AI provider in Stage I; define the evidence needed to reconsider | No addition; reconsider only with measured need and a new owner entry | PENDING | SI-11.3 |
| OD-18 | Company SSO (Stage J, auth.md option A): required before any production use, or after | Production use waits for SSO only if the company requires it (owner) | PENDING | SI-5.3, SI-11 |
| OD-19 | Session and agent credentials: rotation period for the shared `SBE_MCP_TOKEN` and the agent session lifetime (12 h in the Stage E decision) | Keep 12 h; rotation on a fixed schedule set by the owner | PENDING | SI-11.2 |
| OD-20 | May SI-1 start before Stage E closes, given that it touches the claim and sweep paths? | No parallel change to claim or sweep code while Stage E is open | PENDING | SI-1 (start) |

## 10. Known limitations of this plan

- Managed PostgreSQL, the hosting location and the secret store are not chosen. Several acceptance tests (T-SI-06, T-SI-09, T-SI-13 real provider) can only be run after OD-01, OD-02 and OD-09. Until then they are **built, awaiting real test**.
- The lock-file rule (F-7) is taken from commit `81a2e9b`, which is not in base `4a4f07b`. The leader must confirm it is present in the integrated branch before the phase file cites it.
- The Stage I phase file does not exist yet. The proposed name is `.claude/tasks/02i-stage-i-production.md`, to be written by the leader after owner review.
- Task estimates are not given here. Effort depends on OD-01, OD-02 and OD-09.

## 11. Change control

- This document changes only through a new revision reviewed by the owner.
- When the owner decides an OD item, the leader records it in `docs/decisions.md` (new entry, not an edit of an old one), and then updates this table to "DECIDED, see decisions.md".
- Stage I closes only when T-SI-01 to T-SI-23 pass or are reported as built, awaiting real test, with the owner's written acceptance.
