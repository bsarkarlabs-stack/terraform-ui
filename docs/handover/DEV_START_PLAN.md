# Development start plan (single source)

Written: 2026-12-29, about 21:10 IST, by the planning lead. Docs only.
Branch: `docs/dev-start-plan`, from `origin/main` 87a29b8.

Read this file first. It is meant to be enough to start development. Where a fact is not in the repo or in git, it says **UNVERIFIED**.

**Snapshot warning.** Branch tips moved while this file was written. `agent/dev-07/web-pages-fixes` moved twice. `agent/dev-12/db-user-fixtures` and `agent/dev-13/mcp-existence-leak` appeared. Before any merge, re-read each tip with `git rev-parse`. The SHAs below are the snapshot taken at about 21:05 IST.

Sources read: `docs/handover/PM_PLAN.md` and `CONSOLIDATED_BACKLOG_2026-12-29.md` (on remote branches `origin/docs/handover-pm-plan-29dec` and `origin/docs/handover-backlog-29dec`), `docs/handover/OWNER_GATES_REGISTER.md` (branch `docs/owner-gates-register`), `status.md`, `docs/decisions.md`, `.claude/tasks/RULES.md`, `ORCHESTRATION.md`, `TEAMS.md`, `02e`, `02f`, `02h`, `06`, `07`, `08`, `docs/design/stage-g-plan.md`, `stage-i-plan.md`, `stage-j-plan.md`, `docs/planning/02k` and branch `docs/stage-k-tasks`. `TASK_PLAN_PARALLEL.md` is **not present** in any ref (UNVERIFIED that it was ever written).

---

## 0. Rules that stay in force

- No push. No merge into `main`. No branch or worktree deletion. Owner decides these.
- Developers never merge or push. The Senior Tech Lead merges (TEAMS 8).
- One DB suite and one E2E stack at a time. E2E ports 13000 and 18000 only (`docker-compose.e2e.yml`). Dev ports on 127.0.0.1 only.
- No live AWS, GitHub or Cursor call. No `terraform apply`. No state, plan, `.env` or real `*.tfvars` in git.
- Shared files change only through the Tech Lead, or after a contract note (TEAMS 4). Migrations are TL-only.
- Coding attempts: 3 (decision 5). Validation retry limit: 5 (gate F10-2 default). Transient retries: up to 5 (decision 12).
- No model names in agent files or code paths.
- A stage is accepted only when its real tests pass. Until then: "built, awaiting real test".

---

## 1. Current state

### 1.1 Refs and migrations

| Item | Value | Note |
|---|---|---|
| `origin/main` | `87a29b8` | Merge of `agent/dev-02/schema-sync-fix` (2015e5e) |
| Local `main` | `5deb751` | Ancestor of origin/main, 25 commits behind. Fast-forward is gate HYG (TL, no push) |
| Alembic head on origin/main | `0006_stage_e_cursor` | Single head. Chain: 0001, 0002, 0003, 0004, 0004a, 0004b, 0004c, 0004d and 0004e (both from 0004c), 0004f, 0004g, 0004h, 0004i (merges 0004d and 0004h), 0005_stage_e_cursor, 0006_stage_e_cursor |
| Revision on branches only | `0007_grants_hardening` (down: 0006) | Same blob on dev-05, dev-07, dev-09 and dev-12 |
| Revision on a branch only | `0008_db_composite_fks` (down: 0007) | dev-11 only. Its chain is broken alone: 0007 is not in its tree |

### 1.2 Branch count (snapshot)

- 273 local branch heads.
- 237 are contained in origin/main (ancestor). Those are DONE.
- 36 are not contained:
  - 3 are patch-equivalent only (same patches on main). Treat as DONE by content: `agent/dev-02/d10-02-live`, `stage-f/f7-rebased`, `stage-k/k2-onboarding-wizard`.
  - 33 have unique commits. They are in sections 2.1 to 2.3.

### 1.3 Stage status (from git, not from status.md)

| Stage | Status | Evidence (on origin/main unless noted) |
|---|---|---|
| A | Done. Owner accepted | `cd00e4a`, `04fcbfd` |
| B | Done. Owner accepted for the local pilot | `245b7f1`, `8a6014b`. 630 passed on `4a4f07b` (status.md checkpoint, not re-run) |
| C | In closure. **Not accepted** | Stabilization fixes contained in main: `4db3fe4` (S-1 and S-6 frontend), `bb4e827` (S-2 route guard, S-4), `526f5dd` (S-5). No browser run on the head. QA-01 and S-8 open |
| D | Partial. **Not accepted** | D.1 to D.9, D.12 (`1990caf`), D.7 (`710a167`, `6b1e91f`), D.10 canonical (`269754d`), D.11 summary (`c2f6e2a`) on main. **M6 open:** subnet VPC list still from mock registry (`api/app/routers/subnets.py:37-46`, `web/lib/api/subnets.ts:28`). T-D10-01 to 03 not run on head |
| E | Code on main per branch containment. **Not accepted.** Real Cursor test not run | E.12 `179f13a`, E.13 `07898a4`, E.14 `229340e`, E.16 `89635f9`, E.17 `7badbb6`, E.19 `9129f1d`, E.20 `9c8a7d9`, E.21 `ffb053a`, E.2/E.3 `4114cc4` on main. Open: H3 (see 1.4), L5 (see 1.4), E.22 not started, E10 simulated run not done, E11 real run not done |
| F | Pure modules on main. Wiring not started | F.1 `a0df4be`, F.2 `c55620e`, F.6 `e92f258`, F.7 `71a8f42` (patch-equivalent), F.8 `caf65ec`, F.9 `4f5c684`, F.10 `68f0b83`, F.11 `656d99a`, F.12 model `214bf95`, F.13 design `4396b28`. Not wired: F.3, F.4, F.5, F.8 and F.9 wiring, F.10-1 path, F.12 events, F.13 validator |
| G | Design only | `docs/design/stage-g-plan.md` on main. No code |
| H | Not started | `.claude/tasks/07-pilots.md` (named M6 in the file) |
| I | Partial | SI-8.2 digest pins `29e9702` on main. H2 STS check `7374144` on main, not wired. H4 scan-before-store (`73d13b8`, `bac82fe`) on main. SI-1 not started. ASIA not in `api/app/domain/secret_check.py` |
| J | Plan only | `docs/design/stage-j-plan.md` on main. H5 resolver `4188d57` on main, not wired |
| K | K-1 on main (`6c70f71`). K-2 content on main (`edde27b` patch-equivalent). K-3 to K-5 planned only | Plan on branch `docs/stage-k-tasks` (`bc7de21`) |
| GAP | Mostly on main | GAP-1 routes (`POST /{slug}/targets`, `POST /{slug}/stacks`), GAP-4 (`0004e`), GAP-5 (`0004f`), GAP-6 (`0004g`, `0004h`; `DescribeInstanceTypes` and `DescribeKeyPairs` in the allowlist) on main. GAP-2 forms on main (per `bc7de21` section 1, not re-checked). GAP-3: `validate_role_ref` exists; insert-time check UNVERIFIED |

### 1.4 Gaps still open on origin/main (checked this session)

- The claim tool still returns `lease_token` to the model: `api/app/mcp_server.py:257`. This is H3 and decision 3.
- MCP project scope comes only from `SBE_MCP_PROJECTS` (`api/app/settings.py:36`). No projects-table check. This is L5.
- Subnet VPC list comes from the mock registry (`api/app/routers/subnets.py:37-46`). This is M6.
- `api/app/domain/secret_check.py` (diff and value scan) has no ASIA pattern. ASIA is only in `api/app/domain/env_config_validation.py:54`. This is architect M3.
- No `validation_failed` path in `api/app`. F.10-1 not wired.
- The security must-fix work (M1, M2, M3, M4, M5, M6, M7 BearerTokenGate and M8) is on branches only. Not on main.
- `status.md` on main is stale. It names local main `05d22e5` and lists D.7, D.10 and D.11 as "awaiting review". Use git.

---

## 2. Merge queue

Rules for every row:
- Merge with `--no-ff`. One trailer per merge commit.
- Run the test gate in the named window (section 6). Do not merge a DB row before its DB run.
- Re-check the tip before merging.

### 2.1 Code queue (merge in this order)

| # | Branch | Tip (snapshot) | Status vs origin/main | Needs before merge | Test gate |
|---|---|---|---|---|---|
| 1 | `agent/dev-05/mustfix-enrollment-grants` | `14dfb84` (earlier `5bb1bf8`) | On origin/main. **No rebase needed.** Adds migration 0007 | Merge with row 2, or take row 2 instead (it contains `14dfb84`). Check 0007 upgrade and downgrade | DB: `test_grants_hardening.py`, `test_stage_c_api.py`, `test_stage_e_enrollment.py`, `test_stage_k_project_admin.py`. Unit: `test_memory_store_submit.py` |
| 2 | `agent/dev-12/db-user-fixtures` (**new, not in brief**) | `3355e15` | Contains `14dfb84`. Moves DB test inserts on `users` to the owner role | After row 1, or as its replacement. Needed: `sbe_app` has no INSERT on `users` (dev-05 commit says other DB files still need this) | DB: `helpers.py`, `stage_b_support.py`, `test_auth_rbac.py`, `test_events.py` and the others it changes |
| 3 | `agent/dev-06/mustfix-visibility-mcp` | `709b934` (earlier `50ab791`) | On origin/main (merge `606d5bc`). **No rebase needed** | None | DB: `test_inventory_api.py`, `test_mcp_inventory.py`, `test_requests_api.py`, `test_stage_c_security.py`, `test_target_rbac.py`. Contract: `test_mcp_argument_refusal.py`, `test_mcp_scope_gate.py`. Unit: arg guard, account IDs |
| 4 | `agent/dev-10/stage-d-inventory-fixes` | `ef03a08` | **Behind origin/main** (base `f87dc45`). Merge origin/main first | Merge origin/main and resolve. D6 open: a connected project resolves to "not configured" (by design of this branch) | DB: `api/tests/db/test_inventory_stage_d_fixes.py` (6 tests, not run by author). Unit: `test_inventory_stage_d_fixes.py` (30 tests, host-only) |
| 5 | `agent/dev-11/db-composite-fks` | `acac23f` | On origin/main. Migration 0008 needs 0007 | After row 1 (or row 2). Run the 0008 pre-check on a real DB first (section 6.3) | Migration on PostgreSQL 16: upgrade, downgrade, upgrade. Role `sbe_app` must exist outside `APP_ENV=test`. No DB test file on this branch |
| 6 | `agent/dev-08/web-lib-contract-fixes` | `1cd817e` (earlier `f87dc45`) | **Behind origin/main.** Merge origin/main first | Changes `web/e2e/flows.spec.ts` and `web/e2e/acceptance/c1-3-c6-3-c8-3-error-state.spec.ts` | Web: `npm test`, `npm run lint`, `npx tsc --noEmit`, `npm run build`. E2E run deferred |
| 7 | `agent/dev-07/web-pages-fixes` | `3fb2b45` (brief said `4af7a17`; then `4e938d9`) | On origin/main. History includes rows 1, 3 and 6 through merges `3208323` and `a7a14de` (from `int/project-2`) | After row 6: commit `e8c4efa` adapts to the dev-08 lib contract. **Decision for TL:** `4e938d9` is a merge of dev-08 "for testing only". Merge as is, or re-cut a clean branch from `a921cd8` plus `e8c4efa` | Web gates as row 6. Same two e2e files as row 6 |
| 8 | `agent/dev-09/queue-race-fixes` | `70cf5c1` (brief said `346be63`, now superseded) | On origin/main. History includes rows 1 and 3 through merges `3208323` and `a7a14de` | After rows 1 and 3 (their code is in its history; DB tests cover it). B1 and B3 cross-process are **not** in it (section 5) | DB: `test_queue_race_fixes_db.py` (2 tests) and the changed DB files: `test_grants_hardening`, `test_inventory_api`, `test_mcp_inventory`, `test_requests_api`, `test_stage_c_api`, `test_stage_c_security`, `test_stage_e_enrollment`, `test_stage_k_project_admin`, `test_target_rbac` |
| 9 | Security test branches (M1 to M8): `sec-assist/m1-revoke-tests` `1dbe97e`; `agent/sec-assist/m2-catalog-tests` `1f3ca7f`; `m3-account-id-tests` `7f41bf0`; `m4-hidden-target-tests` `5ced050`; `m5-membership-delete-test` `f36a65c`; `m6-users-column-test` `76fb9fc`; `m8-credential-args-tests` `7c5bade` | (tips in branch list) | Each one commit, behind origin/main. **M7 is DONE:** `agent/sec-assist/m7-scope-gate-tests` (`f87dc45`) is on main | Rebase on origin/main after the code row: M1, M2, M5, M6 after row 1; M3, M4, M8 after row 3 | Named tests in each commit. DB ones in the DB window |
| 10 | `qa/playwright-stage-e-f-k` | `7753c72` | **Behind origin/main** (base `f87dc45`). Merge origin/main first | Spec files only. Outside the default run | Playwright (Testing window) |
| 11 | `qa/playwright-stage-g-h-i-j` | `4be0cf7` (brief said `303cb20`: an earlier SHA of the same first commit, not in the branch now) | Built on row 10 | After row 10. Same `web/playwright.config.ts` | Playwright (Testing window) |

Answer to the brief: dev-05 and dev-06 do not need rebasing. Both already sit on origin/main `87a29b8`. The brief's `5bb1bf8` and `50ab791` are their earlier SHAs.

### 2.2 Docs queue (owner confirms each before merge)

| # | Branch | Tip | Status | What it changes | Owner question |
|---|---|---|---|---|---|
| D1 | `docs/owner-gates-register` | `8559528` | Behind main | Adds `docs/handover/OWNER_GATES_REGISTER.md` | Confirm the gate defaults in section 4 |
| D2 | `docs/decision-conflicts` | `b5039d0` | Behind main | `docs/decisions.md`: Stage F migration and auditor cadence corrections | Confirm. Merge before D3 |
| D3 | `docs/drift-fixes-29dec` | `10c8994` | Behind main | Six files: status.md, decisions.md, PLAN_REVIEW.md, architecture, 02d, handover | Confirm. Conflicts with D2 and with status.md |
| D4 | `docs/stage-g-owner-decisions-p1-p12` | `7a9d909` | Behind main | `docs/design/stage-g-plan.md` only | Confirm P-1 to P-12 (register holds the TL defaults) |
| D5 | `docs/team-leads-efk` | `df36733` | On main | Adds `.claude/tasks/leads/lead-stage-e.md`, `-f`, `-k` | Confirm the team model (FSL, gate row FSL) |
| D6 | `docs/team-leads-ghij` | `69dc04a` | On main | Adds lead briefs for G, H, I, J and testing | Same as D5 |
| D7 | `docs/team-structure` | `cd0b9b4` | Behind main | `TEAMS.md`: Full-stack Lead proposal | **HOLD** until FSL is decided |
| D8 | `docs/stage-k-tasks` (**new, not in brief**) | `bc7de21` | Not on main, 1 commit | K-3 to K-5 tasks and owner questions OWN-1 to OWN-9 | Owner answers OWN-1 to OWN-9 first |
| D9 | `origin/docs/handover-pm-plan-29dec` `f086786` and `origin/docs/handover-backlog-29dec` `8f3691e` | remote only | Source files for this plan | `docs/handover/PM_PLAN.md`, `CONSOLIDATED_BACKLOG_2026-12-29.md` | Owner decides whether to bring them into main. Not in queue |

### 2.3 Hold: do not merge

| Branch | Tip | Why |
|---|---|---|
| `dev01/stage-d10-web` | `07fc2cb` | Superseded: 8 of 9 commits already on main by patch. TEAMS 8: must not merge (D7-1 risk) |
| `agent/dev-13/mcp-existence-leak` (**new, not in brief**) | `3208323` | Four unique commits. Overlaps rows 3, 7 and 8. TL decides whether it is needed |
| `agent/sec-assist/m7-scope-gate-tests-wt` (**not in brief**) | `8372f00` | One unique commit. Content UNVERIFIED. Read before deciding |
| `int/project-2` | `4bb32cc` | Scratch integration branch (16 ahead). Do not merge |
| `audit/merge-queue` | `4124dae` | Trial branch of "audit trial" commits. Disappeared when re-checked. Do not merge |
| `worktree-agent-a466346a21a38d40d` | `a4bfb54` | QA Stage C re-verification. Verdict NOT ACCEPTED. Keep |
| `worktree-agent-ad97710d1f64f1b80` | `e51a022` | QA Stage D re-verification. Verdict NOT ACCEPTED (DEF-R1 partial, D.10 browser not run). Keep |
| `worktree-agent-a23ec9ce0d1caa83a` | `35b392d` | QA completion of T-C13 visual review. Keep |

### 2.4 DONE (contained in origin/main, or patch-equivalent)

| Area | Branches (tip) |
|---|---|
| Stage C and D closure | `stab/dev-01/s5-margin` (`526f5dd`, S-5); `stab/dev-01/s1-s6-frontend` (`4db3fe4`); `stab/srd/s2-s4-live` (`bb4e827`); `stage-d/d10-web-rebased` (`47576fc`); `senior/d10-consolidate` (`269754d`, canonical D.10); `stage-d/d11-summary` (`c2f6e2a`); `senior/stage-c-evidence-run` (`a7c694e`) |
| Stage D fixes | `fix/d1-account-id-format` (`49522a9`); `fix/def-10-decided`, `fix/def-10-inventory-verification`, `fix/def-r1-refusal-copy`, `fix/def-07-styled-not-found`, `fix/def-02b-badge-all-tables`, `fix/c9-simulated-badge`, `fix/c13-low-visual-defects`, `fix/c13-medium-defects`; `senior-c/d7-refusal-copy` (`adcd006`); `developer-02/d11-d12-verify` (`e6b107a`) |
| Security (review items) | `fix/h4-scan-before-store` (`73d13b8`); `fix/h4-secret-files` (`bac82fe`); `fix/target-sse-authz` (`a2ffbc5`); `fix/stream-role-revocation` (`48ce042`); `fix/soft-404-request` (`55be2c3`); `security/h2-account-identity` (`5fb2017`); `security/h5-project-source` (`4188d57`); `sec-assist/m7` scope-gate tests (`f87dc45`) |
| Stage E | `stage-e/enrollment` (`179f13a`); `stage-e/path-mapping` (`07898a4`); `agent/dev-02/e14-source-sanitizer` (`229340e`); `agent/dev-02/e16-lease-fencing` (`89635f9`); `agent/dev-02/e17-feedback-contract` (`7badbb6`); `agent/dev-02/e19-scenario-fixtures` (`9129f1d`); `stage-e/execution-status-labels` (`9c8a7d9`); `agent/dev-01/stage-e21-hashicorp-mcp` (`ffb053a`); `agent/senior-a/stage-e-web` (`4114cc4`); `senior-b/e23-arg-guard` (`eba76d9`); `agent/senior-b/e23-session-core` (`f18da30`); `dev02/stage-e-schema-sync` (`376a529`); `lead/migration-chain-0006b` (`5023b93`); `stage-e/executor-markers` (`efebe66`); `stage-e/workspace-lifecycle` (`8fade52`); `stage-e/context-tools` (`a8ebf66`) |
| Stage F | `stage-f/f1-static-checks-base` (`a0df4be`); `agent/dev-02/stage-f8-lint-scan` (`caf65ec`); `agent/dev-02/stage-f9-env-config` (`4f5c684`); `agent/dev-02/f2-validator-env` (`854389b`); `stage-f/f2-rebased` (`c55620e`); `stage-f/f6-rebased` (`e92f258`); `agent/dev-02/f7-trusted-sources` (`69e579c`); `stage-f/f10-rebased` (`68f0b83`); `agent/dev-02/f10-retry-errors` (`c69fb82`); `stage-f/f11-rebased` (`656d99a`); `agent/dev-02/f11-branch-naming` (`b6211a0`); `agent/dev-01/f12-progress-ui` (`214bf95`); `docs/f13-validator-isolation` (`4396b28`); `stage-f/f7-rebased` (`71a8f42`, patch-equivalent) |
| Stage G and I, J design | `docs/stage-g-plan` (`18920d1`); `docs/stage-i-plan` (`eff8db4`); `docs/stage-j-plan` (`ba23ba5`); `docs/h1-state-metadata-adapter` (`c815ee7`); `stage-i/si82-digest-pins` (`29e9702`); `stage-i/h2-account-check` (`7374144`) |
| Stage K | `stage-k/k1-project-admin-audit` (`6c70f71`); `stage-k/k2-onboarding-wizard` (`edde27b`, patch-equivalent); `stage-k/onboarding-wizard` (`444a3a5`) |
| GAP | `agent/dev-02/gap-backend` (`47f2dc8`); `gap/backend-followup` (`f551fcc`); `gap/web-followup` (`acd1a16`); `agent/dev-01/gap-web` (`0974405`); `dev-01/gap-web-followup` (`d536ee8`) |
| Owner decisions and reviews | `lead/owner-decisions-round2` (`7d4b036`); `lead/owner-decisions-round3` (`49129f9`); `lead/session-handover-29dec` (`9f149c2`); `review/architect-review` (`f935408`); `review/enterprise-benchmark` (`243ab7a`); `review/consolidated-29dec` (`cc7b253`) |
| Integration | `int/project` (`7f598a3`) |

Also DONE by content: `agent/dev-02/d10-02-live` (`3038ee1`, patch-equivalent).

---

## 3. Work packages

### 3.1 Ownership rules and naming warnings

**Shared files (TL only, or contract note first).** `status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/*`, all `api/migrations/versions/*`, `api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`. Contract note first: `api/app/mcp_server.py`, `api/app/services/request_queue.py`, `api/app/services/workspace.py`, `web/lib/api/client.ts`.

**Files named in more than one package. Serialize these.**

| File | Packages |
|---|---|
| `api/app/mcp_server.py` | SEC-2, E-1, E-2, E-6, F-1, J-4 |
| `api/app/routers/project_admin_api.py` | SEC-2, K-3, J-7 |
| `api/app/services/requests_db.py` | SEC-2, STAB-6 |
| `api/app/store/postgres_requests.py` | SEC-4, SEC-5, I-6 |
| `web/e2e/flows.spec.ts`, `web/e2e/acceptance/c1-3-c6-3-c8-3-error-state.spec.ts` | dev-07, dev-08, T-1 |
| `web/playwright.config.ts` | qa rows 10 and 11 |

**Naming warnings.**
- **M1 to M8 are used twice.** Must-fix numbers (branch names, commit messages) differ from the architect review numbers (`docs/reviews/architect-review.md` section 4). Example: must-fix M1 is enrollment revoke. Architect M1 is restricted target listing. Architect M2 is the live event stream. Must-fix M2 is catalog identity. Must-fix M7 is the BearerTokenGate (dev-06), but `sec-assist/m7` tests the scope gate (on main). In this plan, "M" means the must-fix number. Architect items are written as "arch-M1" etc.
- **B-items** are the must-fix B IDs in commit messages: B1, B2, B3, B4, B6, B7, B8, B12, B13. The master list is **not in the repo (UNVERIFIED)**. dev-10 also uses R1, R5, R6, R7.
- **Migration numbers.** Section 4, rows F-MIG and P-13.

Task counts: Security 10, Stabilization 9, Stage E 8, Stage F 13, Stage G 13, Stage H 7, Stage I 13, Stage J 8, Stage K 4, Testing 7.

### 3.2 Security (SEC)

Lead: Senior Tech Lead (or a Stage E senior for SEC-4). One developer per row. Start after owner says go.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| SEC-1 | Merge must-fix set A: M1 enrollment revoke, M2 catalog identity, M5 membership delete grant, M6 users UPDATE revoke, B8 regression test. (Queue rows 1 or 2) | `api/app/services/agent_enrollment.py`, `api/app/routers/catalog.py`, `api/tests/db/test_grants_hardening.py`, `test_stage_c_api.py`, `test_stage_e_enrollment.py`, `test_stage_k_project_admin.py`, `api/tests/contract/test_api_catalog.py`, `api/tests/unit/test_memory_store_submit.py`. Migration 0007: TL only | DB window (section 6) | M1: revoke closes sessions and releases leases. M2: anonymous catalog call gets 401. M5: `sbe_app` can DELETE project_memberships. M6: `sbe_app` cannot UPDATE users except display_name and status. Alembic 0006 to 0007 to 0006 to 0007 passes |
| SEC-2 | Merge must-fix set B: M3 account-ID refusal in every string field, M4 hidden target answers as unknown (404), M7 BearerTokenGate (HTTP only), M8 credential-argument refusal. (Queue row 3) | `api/app/services/requests_db.py`, `api/app/routers/project_admin_api.py`, `api/app/routers/requests_api.py`, `api/app/routers/inventory_api.py`, `api/app/mcp_server.py` (contract note), `api/app/services/mcp_arg_guard.py`, `api/app/settings.py`, related tests | DB window for row 3 | M3 unit tests pass. M4 hidden and unknown targets give the same 404 and an audit row. M8: refused call logged without arguments. E23-01/02 stay strict xfail until E-1 |
| SEC-3 | Rebase and merge sec-assist test branches M1 to M8. Tests only | `api/tests/**` | SEC-1 and SEC-2 merged | Each named test passes on PostgreSQL (DB tests) or host (unit) |
| SEC-4 | B1: heartbeat and progress fencing in the store. The lease fence is missing from `touch_session` and `append_event` (dev-09 commit). Same work as E-4 | `api/app/store/postgres_requests.py`, `api/app/store/requests.py`, `api/app/services/request_queue.py` (contract note), `api/tests/db/` | Queue row 8. Coordinate with E-4 | A stale lease token cannot heartbeat or report progress. PostgreSQL test |
| SEC-5 | B8 check on the PostgreSQL submit path (dev-05 says this path is unchecked) | `api/app/store/postgres_requests.py`, `api/tests/db/` | DB window | After submit, lease is None. A claim after NeedsCorrection succeeds. Both on PostgreSQL |
| SEC-6 | L6: target grant cannot exceed the project role (decision 16 D3). Code at `api/app/auth/rbac.py:55-68` still returns the membership role | `api/app/auth/rbac.py`, `api/tests/db/test_target_rbac.py` | None. Decided by TL (gate L6). Owner confirms | A requester grant on a target of a viewer project cannot create a request. Test |
| SEC-7 | arch-M3: ASIA keys and generic assignment patterns (for example `password = x`). Apply to values and diff lines, not only keys. Reuse the ASIA pattern in `env_config_validation.py:54` | `api/app/domain/secret_check.py`, unit tests | None. Before Stage E starts (architect order, section 8 item 3). K-5 OWN-6 only decides whether T-K-12 is xfail | ASIA key and `password = x` are refused in values and diff lines. Unit tests |
| SEC-8 | arch-M2: live event stream reveals restricted-target activity | Verify first (read only): `api/app/routers/events_api.py`, `api/app/services/inventory.py`. Fix only if open | None | A viewer with no target membership gets no target-scoped event. Test |
| SEC-9 | arch-M1 check: restricted targets hidden in the target list. Code on main (`projects_api.py:107` uses `visible_target_ids`) | `api/tests/db/test_target_rbac.py` only, unless a gap is found | None | A test with a restricted target exists and passes. Add it if missing |
| SEC-10 | arch-H4 scan before store. Branch contained in main | Verify only | DB window | Re-run its tests in the DB window |

### 3.3 Stabilization (C and D closure)

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| STAB-1 | Browser run on one sbe-e2e stack: T-C1 to T-C17 (T-C7 alone), T-C10, T-C11/T-C12, T-C13 screenshots, T-D10-01 to 03. Test run only | None | Owner gives the window. No other stack on 13000 or 18000 | Each ID passes, or a defect with its first error line |
| STAB-2 | Fix STAB-1 failures in the owning files | `web/**` for failing specs. `api/app/**` only after a contract note | STAB-1 | The failed spec passes on the head. Regression test added |
| STAB-3 | M6: subnet form takes VPCs from discovered selectors, not the mock registry | `api/app/routers/subnets.py`, `web/lib/api/subnets.ts` | STAB-1 (shares the stack). Contract note | Form VPCs equal the selector endpoint. A mock-only VPC is not offered. T-D6-01 passes |
| STAB-4 | Merge queue row 4 (dev-10 Stage D inventory fixes) | Queue row 4 files | Merge origin/main first. DB window | DB and unit tests in row 4 pass. D6 stays open (section 5) |
| STAB-5 | arch-M11: source-declared items show "declared in source", not "managed" (decision 7) | `api/app/discovery/reconcile.py` (lines 197, 200), web label component | None. Decision 7 already says so | A declared item is not labelled as managed. Test |
| STAB-6 | arch-M5: create requests check selector values (AMI, subnet, role ARN) against inventory. Recommended, not a gate | `api/app/services/requests_db.py` | SEC-2 merged. Owner says yes (default: not required for acceptance) | Create with an unknown subnet is refused. Test |
| STAB-7 | QA verdicts: QA-01 (Stage C) and QA-02 (Stage D) on the release candidate | None (qa-tester, read only) | STAB-1 output and the Testing window | Written verdict per stage with test IDs and defects |
| STAB-8 | Update `status.md`: closure head SHA, D.7, D.10, D.11, `int/stabilization` wording | `status.md` (TL only) | Owner review | `status.md` matches git |
| STAB-9 | Owner acceptance S-8 of Stage C and D | `status.md` | STAB-7 | Owner records S-8 |

### 3.4 Stage E (Cursor and MCP)

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| E-1 | H3 and E23 option B: claim response has no lease token. Session credential comes from a trusted transport, never a tool argument (decision 3). **Design note first** (no design text in repo beyond decision 3) | `api/app/mcp_server.py` (contract note), `api/app/services/request_queue.py` (contract note), `api/app/services/mcp_arg_guard.py`, `api/app/auth/*` if needed, tests | SEC-2 merged. TL reviews the design note | T-E23-01 and T-E23-02 pass. Claim response has no token field. Credential absent from tool schema, audit rows and `work/_activity.log` |
| E-2 | L5: MCP principal checked against the projects table on every call (architecture 17.6) | `api/app/mcp_server.py`, `api/app/settings.py` | E-1 merged | Project in the env list but not in the table is refused and audited. Test |
| E-3 | E21-5 health check. Script on main is `scripts/check-hashicorp-mcp.sh`; the phase file names `scripts/check-terraform-mcp.sh`. Align the name. Tests T-E21-01 to 04 | `scripts/check-hashicorp-mcp.sh`, `api/tests/**` | None. **No image pull** (window only) | Text tests pass now. Script run only in the window |
| E-4 | Lease fencing for heartbeat and progress (E.16 family). Same task as SEC-4 | As SEC-4 | SEC-4 | As SEC-4 |
| E-5 | E.22 import configuration: Cursor writes import blocks; platform refuses ineligible items. Not started | New module under `api/app/services/`; MCP tool in `mcp_server.py` (contract note) | E-1 merged. Owner confirms scope (decision 7, Stage E part) | T-E22-01 and T-E22-02 pass |
| E-6 | E.24 (proposed): no secret in any tool output (SEC-E2); workspace scan finds no credential (SEC-E3) | `api/app/mcp_server.py` (contract), `api/app/services/workspace.py` (contract), tests | Owner review of the secrets design (proposed) | SEC-T01 on every tool response. Workspace scan finds nothing |
| E-7 | E10 simulated run: T-E1 to T-E21 on PostgreSQL. Fix failures in the owning files | Owning files of failing tests | Testing window (T-2). E-1 to E-6 | All simulated IDs pass. Status "built, awaiting real Cursor test" |
| E-8 | E11 real Cursor run: T-E-real-01 to 03 | None (owner runs) | Owner setup. I-3. E23-A. E-1 | Owner confirms in `status.md`. Stays pending until then |

### 3.5 Stage F (validation and local branch)

Stage F pure modules are on main. Wiring is the work. Migration name: section 4, F-MIG.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| F-1 | Wire F.1 static checks into submit: path, type, size, symlink, deny-list, and refuse any change to `.terraform.lock.hcl` | New package `api/app/services/validation/` (contract note); `api/app/services/workspace.py` (TL); tests | E-1 merged (`mcp_server.py`) | T-F1-01 to 07 |
| F-2 | F.2 isolated workspace: env allowlist, timeouts, no network | Validation package; tests | F-1 | T-F2-01 to 04 |
| F-3 | F.6 context from the request row only | Validation package; tests | F-1 | T-F6-01 to 03 |
| F-4 | F.7 trusted sources, locked versions, lock-file presence | Validation package; tests | F-3. F7-4 mirror needs F-11 | T-F7-01 to 03 (F7-4 later) |
| F-5 | F.8 linter and scanner, baseline compare | Validation package; tests | Tool versions (O-F13 inputs, **UNVERIFIED**) | T-F8-01 to 03 |
| F-6 | F.9 env variables checked without secret values | Validation package; tests | F-1 | T-F9-01 to 03 |
| F-7 | F.10 structured errors (F10-1), retry limit 5, minimum interval 30 s, advisory lock per stack (F10-3) | Validation package; store; tests | F10-2 (default 5) | T-F10-01 to 04 |
| F-8 | F.11 base verification. `LocalBareRepoPusher` used. `GitHubPusher` returns NotConfigured | Commit module; tests | None. Push stays inactive (P-15) | T-F11-01 to 05 |
| F-9 | F.3 and F.4: local branch `req/<code>` and same-stack conflict check | Commit module; tests | F-8 | T-F3-01 to 03, T-F4-01 to 02 |
| F-10 | F.12 events and restart recovery | `api/migrations/versions/` (TL: new revision, name per F-MIG); events code; tests | F-MIG decided. Queue rows 1 and 5 merged (chain) | T-F12-01 to 03 |
| F-11 | F.13 validator isolation: short-lived container or subprocess with the same limits | Validator runner; docker files | O-F13-1 to 10 (owner inputs, not in repo) | T-F13-01 to 04 |
| F-12 | F.5-1 simulated end to end, F.6 to F.12 included | Tests | F-1 to F-10. E-7 | Validated state and commit id over SSE (simulated) |
| F-13 | F.5-3 real run in Cursor | None (owner) | E-8 | Owner records it |

### 3.6 Stage G (approval, apply, import)

Stage gate (G plan 3.4): code waits for Stage E and F acceptance, and for the owner decisions in section 4. Only G-1 starts now. G-2 may start as soon as E and F are accepted.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| G-1 | G0-2: pipeline design doc | `docs/design/stage-g-pipeline.md` (new) | D4 confirmed. Owner review | Owner reviews. No code |
| G-2 | G1: change classifier and default-deny policy file | New api module; tests | E and F accepted. P-5 default (deny all) | T-G1-01 to 03 |
| G-3 | G2: approval model, write-once rows, plan hash binding, expiry | Migration (TL; name per P-13), api services, tests | P-3, P-4, P-7 defaults. Migration name | T-G2-01 to 04 |
| G-4 | G3: plan job and lock-file gate. Lives in the automation repository | Automation repo (not this repo) | P-1, P-2, P-9. S2. Owner | T-G3-01 to 04 |
| G-5 | G4: plan impact view (replacement highlight, redaction, live update) | `web/**`, api plan views | G-4 | T-G4-01 to 03 |
| G-6 | G5 and G6: import plan check; ownership only after state verification | api services; tests | D.12 on main. P-16 (adapter not built) | T-G-IMP-01, 02; T-G5-01, 02; T-G6-01, 02 |
| G-7 | G7: apply workflow, `main` only, saved plan only, re-check before apply | Automation repo | P-1. Owner. No AWS | T5-02 to 08 (simulated) |
| G-8 | G8: post-apply verification (subnet only) | api services | P-11 (default: subnet only) | T-G8-01 (simulated) |
| G-9 | G9 lock and failure handling; G10 audit rows | api services; tests | None | T-G9-01, T-G10-01 |
| G-10 | G11: replacement and destructive gate | api; tests | P-6 (decided) | T5-09, T-G11-01 |
| G-11 | G12: secrets and identity (SEC-G1 to G3) | Docs and config | P-12 (decided). **P-20 blocks** (default: not accepted) | T-SEC-G1 to G3 (simulated) |
| G-12 | G13: security and quality gates | Tests | G-1 to G-11 | S-03, S-04 |
| G-13 | G14: UAT pilot, one real subnet | None (owner and TL) | P-19, P-21, I-2, all G gates | Run link in `status.md` |

### 3.7 Stage H (integrated pilots)

Stage H needs Stages E, F and G accepted. Phase file: `07-pilots.md`.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| H-1 | SEC-H1: verify target account before any pilot plan (uses H2 wiring) | api services | I-13 (H2 wiring): OD-10 and D4 | Wrong account refused. Nothing runs. Test with stub |
| H-2 | T-6.1: EC2 root stack, remote state, IMDSv2 | New stack files; docs | E, F, G accepted. I-2 | T6-01 |
| H-3 | T-6.2: EC2 policy rules (IMDSv2, encryption, no public IP, tags) | Policy module (from G-2) | G-2 | T6-02 |
| H-4 | T-6.3: SG port change impact view (all attached resources) | `web/**`, api | G-5 | T6-03 |
| H-5 | T-6.4: shared-rule change needs owner approval | api | G-3 | T6-04 |
| H-6 | T-6.5: pilot scenarios 1 to 3 (owner runs) | None | H-1 to H-5. P-19 | T6-05 |
| H-7 | H-IMP-1 and H-IMP-2: import pilot on sanitized sample until I-3 is verified | api, web | D.12, E-5, F, G. I-3 | Owner approves the target account |

### 3.8 Stage I (production readiness)

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| I-1 | SI-8.1: CSP and security headers | Next config (`web/`) | OD-16 default (TL drafts) | Headers test passes in the window (spec on `qa/playwright-stage-g-h-i-j`) |
| I-2 | SI-8.2: digest pins. Contained in main (`29e9702`) | `scripts/check-image-digests.sh`; tests | None | Re-verify T-SI-16 on main |
| I-3 | SI-8.3: non-root containers | `api/Dockerfile`, `web/Dockerfile` | None | Container runs as non-root (check in window) |
| I-4 | SI-9.1: pip-tools lock | `api/requirements*.txt` (TL), Dockerfile | OD-14 default (pip-tools) | Image builds from the lock |
| I-5 | SI-9.3: lock-file presence check per root stack | Validation package (F-4) | F-4 | Test (ID UNVERIFIED) |
| I-6 | SI-1: multi-process safety. Advisory lock per request. Two-process test. Includes B3 cross-process | `api/app/store/*`, `request_queue.py`, inventory services, sweep, tests | OD-20: after Stage E claim and sweep code is merged. OD-03 default: advisory lock | Two-process test passes on PostgreSQL |
| I-7 | SI-5: audit export and retention design | Docs; audit code (design only first) | OD-05 default (keep all). OD-06 default (pilot roles) | Design reviewed by owner |
| I-8 | SI-6: secret provider behind `SecretProvider`, stub in tests | Secrets module (new); tests | OD-09, OD-10 (owner) | No real AWS call in tests |
| I-9 | SI-2, SI-3, SI-4: managed PostgreSQL, roles, TLS | Docs; DB scripts | OD-01, OD-02, OD-07, OD-08 (owner) | Owner-run drill only |
| I-10 | SI-7: leak scan | `scripts/` | I-7, I-8 | Scan clean |
| I-11 | SI-10: live-update hold review | api services; review note | OD-13 default (120 s and 15 min) | Review note written |
| I-12 | SI-11 and SI-12: security review and gate | Docs; QA | All above | Owner sign-off |
| I-13 | H2 wiring: STS `GetCallerIdentity` on the read role (code on main, not wired) | `api/app/integrations/aws_discovery.py`, `api/app/services/inventory.py` | OD-10 (O-1), D4 (O-4, AssumeRole with external ID) | Wrong account refused. Stub tests |

### 3.9 Stage J (multi-client, SSO)

Scope: `docs/design/stage-j-plan.md` (PROPOSED). No phase file. Real use waits for H and the I gate.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| J-1 | J.1: company OIDC for admin roles, fail closed | `api/app/auth/*` | Q2, Q3, M12. Default: no non-local use | Fail-closed test |
| J-2 | J.2: offboarding and member identity mapping | Project admin API; tests | Q3 (option B) | Test ID to be written |
| J-3 | J.3 and J.4: managed PostgreSQL TLS and encryption review | Docs; SI items | Q4 (= OD-01, OD-08) | Owner |
| J-4 | J.5: agent identity replaces the shared token | `api/app/mcp_server.py` (contract) | Q5. E-1 merged | Session tests |
| J-5 | J.6: background Cursor execution | None | Q6 (default: not scheduled) | Not scheduled |
| J-6 | J.7: client onboarding | None | Q7 (default: part of J, unscheduled) | Not scheduled |
| J-7 | H5 wiring: per-project source from the repository connection (`repo_ref`) | `api/app/services/inventory.py`; `api/app/routers/project_admin_api.py` (after SEC-2); schema (TL) | D6 decision (owner 14, not in register) | A connected project uses its own source. No `SBE_SOURCE_REPO` read for it. Test |
| J-8 | Answer Q1 to Q10 and confirm scope | Docs | Owner | Each question answered in writing |

### 3.10 Stage K (self-service onboarding)

Plan: `docs/stage-k-tasks` (`bc7de21`). Owner answers OWN-1 to OWN-9 first. Defaults are the plan's proposals.

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| K-3 | Target and stack API: M8 environment check on target create; read-only `GET /{slug}/stacks` | `api/app/routers/project_admin_api.py` (`add_target` only), `api/app/routers/projects_api.py` (new GET), `api/app/services/stack_admin.py` (new), `api/tests/db/test_stage_k3_targets_stacks.py` (new) | OWN-1 (default a), OWN-2 (default b). SEC-2 merged (same file). `int/stage-k` branch: UNVERIFIED if created | T-K-04 to T-K-06 on PostgreSQL |
| K-4 | Wizard forms and stale text | `web/app/onboarding/page.tsx`, `web/components/OnboardingSteps.tsx` (+ test), `web/lib/onboarding.ts` (+ test), `web/lib/api/targets.ts` | K-3 merged. OWN-4 (default a), OWN-5 (default: link only) | T-K-07 to T-K-09. `npm test`, lint, `tsc` |
| K-5 | Onboarding security tests (tests only) | `api/tests/db/test_stage_k5_onboarding_security.py` (new) | K-3, K-4. OWN-6 (default xfail), OWN-9 (default: admin-only). D1 is on main (`49522a9`) | T-K-10 to T-K-12. No product code changed |
| K-2R | Review of `stage-k/k2-onboarding-wizard` (content on main) | None | None | Review note |

### 3.11 Testing (parallel writing now, runs later)

Per the owner: write tests now, run them in the owner's window (section 6).

| ID | Task | Files it may touch | Waits on | Acceptance |
|---|---|---|---|---|
| T-1 | Playwright specs for stages E to K (queue rows 10 and 11) | `web/e2e/**`, `web/playwright.config.ts` | Rows 10 and 11 merged. Writing can run now | Specs type-check (`npx tsc --noEmit`) |
| T-2 | pytest DB suite on PostgreSQL, once per release candidate (Compose `tests` service, `docker-compose.test.yml`, `pytest -q`) | None | Owner window. DB queue rows merged | All pass. Results written to phase files |
| T-3 | Playwright on sbe-e2e (`docker-compose.e2e.yml`, 127.0.0.1:13000 and 18000) | None | Owner window. One stack | Results per ID |
| T-4 | Host-only unit tests and web gates per package, now | None | None | Pass before each merge |
| T-5 | Map M-phase test IDs in `TEST_PLAN.md` to stage IDs (PM plan 2.6 gap) | `.claude/tasks/TEST_PLAN.md` (TL) | None | Mapping table present |
| T-6 | Keep section 6 current: DB files per queue row | Docs | None | Matches the queue |
| T-7 | QA verdicts (same as STAB-7) | None | T-3 output | Verdicts written |

---

## 4. Owner decisions the development needs

Default = what we do if the owner says nothing. Defaults come from the gate register or from the Stage K plan. No new decisions are made here.

### 4.1 Gates that block a start

| Gate | Question | Blocks | Default if no answer | Status |
|---|---|---|---|---|
| RELOAD (DL-A) | Restart Claude Code so named senior and team-lead agents register | Team activation (E to K) | Stay in this session. Named teams do not start | OWNER-NEEDED |
| FSL (DL-B) | Full-stack Lead model, or one phase lead per phase | TEAMS, D7 | One phase lead per phase (TEAMS) | OWNER-NEEDED |
| S-8 (DL-A) | Owner acceptance of Stage C and D | STAB-9 | Open. Stage D closure blocked | OWNER-NEEDED |
| E-GATE (DL-A) | Stage E before Stage C acceptance? | Stage E start | Decision 19 governs: E may proceed | DECIDED-BY-TL (owner confirms) |
| E23 (DL-A) | Credential transport: A (client header) or B (trusted bridge) | E-1 | B | DECIDED-BY-TL |
| E23-A (DL-A) | Approve option A test | E-1 (option A only) | Not run. B proceeds | OWNER-NEEDED |
| E11 (DL-A) | Real Cursor setup and window | E-8, F-13 | Built, awaiting real test | OWNER-NEEDED |
| I-3 (DL-A) | Written data-sharing reconciliation | E-8, F real run, J-4 | Sanitized sample only | OWNER-NEEDED |
| F10-2 (DL-A) | Validation retry limit: 5 or 3 | F-7 | 5 | DECIDED-BY-TL |
| F-MIG (DL-A) | Stage F migration name | F-10 | **Register default 0007 is taken** by `0007_grants_hardening` (row 1). Working name `0009_stage_f_validation` (UNVERIFIED, TL to confirm) | DECIDED-BY-TL, default invalid |
| P-13 (DL-B) | Stage G migration name | G-3 | **Register default 0008 is taken** by `0008_db_composite_fks` (row 5). Working name `0010_stage_g_approval` (UNVERIFIED, TL to confirm) | DECIDED-BY-TL, default invalid |
| M4 (DL-A) | Account IDs in request configuration | SEC-2 | Refuse (decision 16 D1) | DECIDED-BY-TL |
| L6 (DL-A) | Target grant above project role | SEC-6 | Capped at project role | DECIDED-BY-TL |
| M12 (DL-C) | Identity provider | J-1 and any non-local use | No non-local use | OWNER-NEEDED |
| K-R (DL-A) | Admin-only project creation and member add | K-3 to K-5 | Admin-only. Creator becomes admin | OWNER-NEEDED |
| OWN-1 | Target environment rule (K plan) | K-3 | (a) target environment equals account environment | OWNER-NEEDED (`bc7de21`) |
| OWN-2 | Single global source while one client (K plan) | K-3 | (b) accept. H5 stays a hard gate before a second client | OWNER-NEEDED (`bc7de21`) |
| OWN-4 | Connect step: embed forms or link (K plan) | K-4 | (a) embed | OWNER-NEEDED (`bc7de21`) |
| OWN-5 | Navigation entry for onboarding (K plan) | K-4 | Link only | OWNER-NEEDED (`bc7de21`) |
| OWN-6 | ASIA check pulled forward? (K plan) | K-5 | (b) xfail until Stage I. SEC-7 still runs now | OWNER-NEEDED (`bc7de21`) |
| OWN-9 | Confirm admin-only creation rules (K plan) | K-5 | Keep current rules | OWNER-NEEDED (`bc7de21`) |
| P-2 | Automation repository name and owner | G-4, G-7 | `sbe-terraform-automation` under owner account | OWNER-NEEDED |
| P-3, P-4 | Who approves; approval expiry | G-3 | No self-approval. Project admin approves. Second admin for destroy or replace. 24 h | OWNER-NEEDED |
| P-5 | Stacks allowed to auto-apply in UAT | G-2 | Deny all | OWNER-NEEDED |
| P-8 | Plan file retention | G-3 | Counts and summary in portal. Plan file kept 90 days | OWNER-NEEDED |
| P-15 | GitHub push activation (commit identity Q-D) | F-8 (stays inactive), G-4 | Inactive. No push | OWNER-NEEDED |
| P-16 | Read role for state metadata | G-6 | Adapter not built | OWNER-NEEDED |
| P-19 | Sign-off for first AWS change | G-13, H-6 | No AWS change | OWNER-NEEDED |
| P-20 | Accept SEC-G1 to SEC-G3 | G-11 | Not accepted. G12 stays blocked | OWNER-NEEDED |
| P-21 | UAT alias and role names | G-8, G-13 | Not set. No AWS call | OWNER-NEEDED |
| P-22 | Any SBE or production target in Stage G | Stage G scope | None until M6 | OWNER-NEEDED |
| P-1, P-6, P-7, P-9 to P-12, P-14 | Plan role refs, replace rule, write-once rule, environment claim, affected dependents, post-apply check, GitHub App, Terraform pin | G-1 to G-4, G-8, G-11 | Register defaults (P-1 option a, P-6 none pre-approved, P-7 both, P-9 none, P-10 plan graph, P-11 subnet only, P-12 GitHub App, P-14 1.9.8) | DECIDED-BY-TL (owner confirms via D4) |
| OD-01, OD-02 | Managed PostgreSQL provider and stage; where production runs | I-9 | Stage J; local Docker. Not chosen | OWNER-NEEDED |
| OD-05 | Audit retention | I-7 | Keep everything. Nothing deleted | OWNER-NEEDED |
| OD-07, OD-08 | TLS termination; KMS key owner and rotation | I-9, J-3 | Platform ingress; platform-account key, annual rotation | OWNER-NEEDED |
| OD-09, OD-10 | Secret store; accept O-1 to O-7 and secret rules | I-8, I-13 | AWS Secrets Manager with KMS if on AWS. Recommendations apply to pilot only | OWNER-NEEDED |
| OD-12 | RPO and RTO | I-9 (drill) | No target. Drill records measured times only | OWNER-NEEDED |
| OD-18, OD-19 | SSO before production; token and session rotation | I-12, J-4 | Production waits for SSO. Token rotated every 90 days. Session 12 h | OWNER-NEEDED |
| Q1 to Q7 | Stage J scope, SSO scope, IdP, PostgreSQL, agent identity, background Cursor, client onboarding | J-1 to J-6, J-8 | J.1 to J.7 as proposed, unscheduled. Admin roles only. Option B for no IdP. Keep in J. Not scheduled. Part of J | OWNER-NEEDED |
| I-1, I-2 | Terraform source location; UAT account, region, VPCs (read only) | D, F real, G, H-2 | Local sample source only. No AWS call | OWNER-NEEDED |
| Q-C | First commit of the source repository | F real, G | No commit. Sample stays local | OWNER-NEEDED |
| AUDIT-CAD | Auditor cadence | Monitoring only | 4 minutes | DECIDED-BY-TL |

Count: 42 rows in 4.1, covering 61 gates. 45 gates are OWNER-NEEDED. 16 are DECIDED-BY-TL or DECIDED (owner confirms). Six OWN-x gates come from the Stage K plan, not from the register.

### 4.2 Not in the gate register (no gate ID)

| Item | Question | Blocks | Default if no answer |
|---|---|---|---|
| H1 (architect) | Identity source for "deployed" declared resources (decision 8 and 6). Declared resources never reach `deployed` (`inventory.py:229-236`) | Direct modify on declared resources | As written (decisions 6 and 8): no tags, no state read. Declared resources stay not_verified. Direct modify stays refused for them |
| D6 (decision 14) | `repo_ref` schema for repository connections | J-7, STAB-4 (row 4), K second client | Connected project resolves to "not configured" |
| Verified VPC seed | Add a seed for a VPC in `unified-uat` for non-AWS targets | Subnet acceptance tests (dev-08 skips) | No new seed. `vpc-mock-01` stays the seeded test VPC (decision 2). Backlog `DEV-08-VPC-SEED` |
| O-F13-1 to 10 | Limits and tool versions for the validator. Referenced by `.claude/agents/team-lead-stage-f.md`. Text not in repo | F-5, F-11 | Validator not built. Per-step time limit 120 s (02f) is the only value in repo. CPU and memory limits: UNVERIFIED |

---

## 5. Known open items with no owner yet

| Item | Detail | Proposed owner (PROPOSED, not decided) | Default |
|---|---|---|---|
| K-3, K-4, K-5 | Planned in `docs/stage-k-tasks` (`bc7de21`). No implementer assigned. TEAMS lists them as unassigned. Gate K-3..5 assigns "new developers stage-k-03 to 05" (register, TL decision) | TL assigns | Stage K team (`team-lead-stage-k`) |
| B1 (dev-09) | Heartbeat and progress fencing is not in `70cf5c1`. Needs store fence | Stage E team (E.16 family, stage-e-04) with Security review | SEC-4 / E-4 |
| B3 (dev-09) | Cross-process orphan removal needs a row lock in the store. Partial only | Stage I (SI-1, after Stage E) | I-6. Blocked by OD-20 |
| D6 (dev-10) | Schema stores no source reference on a repository connection. Connected projects resolve to "not configured" | Owner (decision 14) | As section 4.2 |
| Verified VPC seed | See section 4.2 | Owner | No seed |
| Stage F migration number | Working name `0009_stage_f_validation`. Register default 0007 is taken | TL | Working name until TL confirms |
| Stage G migration number | Working name `0010_stage_g_approval`. Register default 0008 is taken | TL | Working name until TL confirms |
| dev-07 test-only merge | `4e938d9` merges dev-08 "for testing only" into the branch | TL | Decide before queue row 7 |
| dev-12 and dev-13 | New branches not in any plan. Owner of each: UNVERIFIED | TL | Queue row 2 (dev-12). Hold (dev-13) |
| `audit/merge-queue` | Trial branch with "audit trial" commits. Disappeared when re-checked. Who made it: UNVERIFIED | TL | Ignore |
| Architect H1 | See section 4.2 | Owner | As section 4.2 |
| L5 | MCP scope from env list only. Architecture 17.6 requires projects-table check. No gate ID | Stage E team (E-2) | Fix as architecture says (no owner input needed) |
| Name collisions (M1 to M8) | Must-fix and architect numbers differ. See section 3.1 | TL (naming) | Use must-fix numbers for branches and tests |
| `status.md` on main | Stale (local main, D.7, D.10, D.11 status) | TL | STAB-8 |
| `docs/decisions.md` line 108 and line 143 | Still say Stage F = 0006 and E waits for C. Corrected only on D2 | Owner (confirm D2) | D2 |
| TEST_PLAN M-IDs vs stage IDs | No mapping table | TL | T-5 |
| E21-5 script name | `check-hashicorp-mcp.sh` on main; phase file says `check-terraform-mcp.sh` | TL | E-3 aligns |
| Named agent definitions | TEAMS lists 40 senior and 10 developer names. Named files such as `senior-developer-stage-e-01` do not exist on main. Generic `senior-developer-01` to `05` and `developer-01/02` do exist (UNVERIFIED for every named file) | Owner (RELOAD) and TL | Generic definitions until named ones exist |
| 10 skipped sbe-e2e tests, T-C13 screenshots | Open for Stage C | Testing window | Run in window |

---

## 6. Test runs deferred to the owner's timing

Rule: write tests now. Run them only in the owner's window. One DB suite and one E2E stack at a time.

### 6.1 Deferred runs

| # | Run | Scope | Window | Notes |
|---|---|---|---|---|
| T-2 | pytest DB suite on PostgreSQL 16 | `docker-compose.test.yml` `tests` service (`pytest -q`). Once per release candidate | Owner | Includes every DB file in 6.2 |
| T-3 | Playwright on sbe-e2e | `docker-compose.e2e.yml`. 127.0.0.1:13000 and 18000 | Owner | Includes qa rows 10 and 11, and STAB-1 IDs |
| STAB-1 | Browser run on the head | T-C1 to T-C17 (T-C7 alone), T-C10, T-C11/T-C12, T-C13 screenshots, T-D10-01 to 03 | Owner | One serial run |
| 10 skipped | sbe-e2e skipped tests | Stage C | Owner | Open (CONSOLIDATED_BACKLOG section 7) |
| E-7 | Simulated Stage E run, T-E1 to T-E21 | On PostgreSQL in the `tests` service | Owner | Once per RC |
| STAB-7, T-7 | QA verdicts QA-01, QA-02 | qa-tester | Owner | After STAB-1 |
| S-8 | Owner acceptance | Stage C and D | Owner | After QA verdicts |
| E-8, F-13, G-13, H-6 | Real runs (Cursor, AWS, GitHub) | Owner only, never a developer | Owner | Need P-19, E11, I-2, I-3 |

### 6.2 DB test files by queue row

| Row | Branch | DB test files | Count (from commit or file) |
|---|---|---|---|
| 1 | dev-05 | `test_grants_hardening.py`, `test_stage_c_api.py`, `test_stage_e_enrollment.py`, `test_stage_k_project_admin.py` | `test_grants_hardening.py`: 5 test functions |
| 2 | dev-12 | `helpers.py`, `stage_b_support.py`, `test_auth_rbac.py`, `test_events.py` and others it changes | UNVERIFIED |
| 3 | dev-06 | `test_inventory_api.py`, `test_mcp_inventory.py`, `test_requests_api.py`, `test_stage_c_security.py`, `test_target_rbac.py` | Parametrised per tool (commit) |
| 4 | dev-10 | `test_inventory_stage_d_fixes.py` | 6 test functions |
| 5 | dev-11 | None. Migration check only (6.3) | 0 |
| 8 | dev-09 | `test_queue_race_fixes_db.py` (2 test functions), plus `test_grants_hardening`, `test_inventory_api`, `test_mcp_inventory`, `test_requests_api`, `test_stage_c_api`, `test_stage_c_security`, `test_stage_e_enrollment`, `test_stage_k_project_admin`, `test_target_rbac` | 2 new; the rest changed |
| 9 | sec-assist M1, M2, M5, M6 | DB ones named in each commit | UNVERIFIED per file |

### 6.3 Migration chain 0006 to 0008, and the 0008 pre-check

**Chain test (on PostgreSQL 16, owner window):**
1. Start from a database at `0006_stage_e_cursor`.
2. `alembic upgrade head` (to 0007, then 0008 if row 5 is merged).
3. `alembic downgrade 0006_stage_e_cursor`.
4. `alembic upgrade head`.
5. `alembic heads` shows one head.

Outside `APP_ENV=test`, 0008 refuses to run unless role `sbe_app` exists. Compose creates it through `db/init/10-app-role.sh` (file exists on main).

**Pre-check on a real database, before 0008.** Run as the owner role. Every count must be 0. Each check finds child rows whose (child column, target or request column) pair has no matching parent row. Nulls are skipped, as in the migration (MATCH SIMPLE).

```sql
SELECT 'requests.stack' AS fk, count(*) FROM requests c
 WHERE c.stack_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM stacks p WHERE p.id = c.stack_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'request_inventory_refs.request', count(*) FROM request_inventory_refs c
 WHERE c.request_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM requests p WHERE p.id = c.request_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'request_inventory_refs.item', count(*) FROM request_inventory_refs c
 WHERE c.item_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM inventory_items p WHERE p.id = c.item_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'request_inventory_refs.run', count(*) FROM request_inventory_refs c
 WHERE c.observed_run_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM discovery_runs p WHERE p.id = c.observed_run_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'inventory_items.run', count(*) FROM inventory_items c
 WHERE c.observed_run_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM discovery_runs p WHERE p.id = c.observed_run_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'terraform_roots.run', count(*) FROM terraform_roots c
 WHERE c.observed_run_id IS NOT NULL AND c.target_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM discovery_runs p WHERE p.id = c.observed_run_id AND p.target_id = c.target_id)
UNION ALL
SELECT 'job_attempts.job', count(*) FROM job_attempts c
 WHERE c.job_id IS NOT NULL AND c.request_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM jobs p WHERE p.id = c.job_id AND p.request_id = c.request_id)
UNION ALL
SELECT 'leases.attempt', count(*) FROM leases c
 WHERE c.job_attempt_id IS NOT NULL AND c.request_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM job_attempts p WHERE p.id = c.job_attempt_id AND p.request_id = c.request_id)
UNION ALL
SELECT 'code_revisions.attempt', count(*) FROM code_revisions c
 WHERE c.job_attempt_id IS NOT NULL AND c.request_id IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM job_attempts p WHERE p.id = c.job_attempt_id AND p.request_id = c.request_id);
```

Notes:
- If a column named above does not exist in the real schema, the migration fails the same way. Check the schema first (UNVERIFIED for `terraform_roots` and `code_revisions` column names).
- The six new UNIQUE constraints are on `(id, target_id)` or `(id, request_id)`. `id` is the primary key, so they cannot fail on existing data.
- Downgrade drops the FKs and then the UNIQUEs. It changes no data.

---

## 7. Start order when the owner says go

### 7.1 Can start now (no gate, no merge needed)

- SEC-7 (ASIA and assignment patterns), SEC-6 (target role cap), SEC-8 and SEC-9 (read and verify first).
- STAB-5 (ownership label), STAB-8 (status.md, TL).
- E-3 (health-script name and text tests; no image pull).
- F-8 (base verification, pusher interface, inactive push) and F-9 (local branch and conflict check). Stage E deps F-1 needs (E.13, E.14, E.16, E.17) are on main.
- I-1 (CSP), I-2 (verify digest pins), I-3 (non-root containers), I-4 (pip-tools, TL approves the file change).
- G-1 (pipeline doc, after D4 is confirmed).
- T-1 (Playwright specs), T-4 (host-only unit tests), T-5 and T-6 (docs).
- Queue rows 1 to 3 and 9 (the merge itself waits for the DB window; the work of rebasing and reviewing can start now).

### 7.2 Waits for one decision

| Work | Decision |
|---|---|
| K-3 | OWN-1, OWN-2 (defaults apply) |
| K-4 | OWN-4, OWN-5 |
| K-5 | OWN-6, OWN-9 |
| F-7 | F10-2 (default 5) |
| F-10 | F-MIG (working name `0009`) |
| G-2 to G-13 | P-items in 4.1 (Stage G gate also needs E and F accepted) |
| E-8, F-13 | E11, I-3 |
| E-5 | Scope confirm (decision 7) |
| I-6 | OD-03 (default advisory lock), OD-20 (after Stage E claim code merges) |
| I-7 | OD-05, OD-06 (defaults) |
| I-8 | OD-09, OD-10 |
| I-9 | OD-01, OD-02, OD-07, OD-08 |
| I-13 | OD-10 (O-1), D4 (O-4) |
| J-1 to J-6 | Q1 to Q7 |
| J-7 | D6 (decision 14) |
| F-11 | O-F13 inputs |
| H-1 to H-7 | E, F, G accepted. P-19, P-21, I-2 |

### 7.3 Waits for a merge

| Work | Waits for |
|---|---|
| SEC-1 | Queue row 1 or 2 (and DB window) |
| SEC-2 | Queue row 3 (and DB window) |
| SEC-3 | SEC-1 and SEC-2 |
| SEC-4 and E-4 | Queue row 8 |
| E-1 | SEC-2 (`mcp_server.py`, arg guard) |
| E-2 | E-1 |
| E-5, E-6 | E-1 |
| F-1 | E-1 |
| F-2 to F-6 | F-1 |
| F-12 | F-1 to F-10, E-7 |
| K-3 | SEC-2 (same file) |
| STAB-3 | STAB-1 (shared stack) |
| STAB-4 | Queue row 4 (merge origin/main first) |
| STAB-6 | SEC-2 |
| Queue row 5 (dev-11) | Queue row 1 (migration chain) |
| Queue row 7 (dev-07) | Queue row 6 (dev-08) |
| Queue row 9 M1, M2, M5, M6 | Queue row 1. M3, M4, M8: queue row 3 |
| Queue row 11 | Queue row 10 |
| J-4 | E-1 |
| J-7 | SEC-2 |
| I-6 | E claim and sweep code merged (OD-20) |
| G-2 | E and F accepted (G plan 3.4) |
| H-1 to H-7 | E, F, G accepted |

---

## 8. Owner gates and this plan: consistency notes

- Gate register rows that point at old branches are not changed here. Examples: P-13 default 0008; F-MIG default 0007; "E-GATE" line 143 (fixed on D2).
- The gate register's counts are correct: 38 DECIDED-BY-TL, 1 READY-FOR-TL (HYG), 45 OWNER-NEEDED, 84 in total (counted this session from the table rows).
- HYG (fast-forward local main to origin/main) is READY-FOR-TL. It is not done in this plan.
