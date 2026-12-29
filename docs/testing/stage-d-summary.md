# Stage D testing summary (D.11)

Date: 29 Dec 2026. Branch `stage-d/d11-summary`, fast-forwarded to `int/project` 557fc13. Scope: Stage D tasks D.1 to D.12 in [02d](../../.claude/tasks/02d-stage-d-aws-discovery-inventory.md). Earlier D.11 check (commit 6f13122, on `agent/dev-02/d11-summary`) is already in `int/project`; this summary replaces its table with a per-ID, per-source record.

## Rules used

- **verified**: a `PASSED` line for that test ID is in a log listed under Sources, and the log's commit is an ancestor of `int/project`.
- **reported only**: no `PASSED` line was seen for it, or the only record is a phase file, status file or commit message, or the log has no commit and the result is a failure or unconfirmed.
- No run exists at the current head for any backend test. Every backend pass is from commit 0520e98, and `api/app` has changed since (see Head drift). Treat backend "verified" as "verified at 0520e98" until a head run exists.
- Browser results are from commit d5312ce. The specs for T-D10-01 and T-D10-03 changed after that commit.

## Sources

| ID | Path | Result | Commit |
|---|---|---|---|
| S1 | `D:/github-bhupendralabs-slack/terraform-ui/work/qa-02/pg-full-verbose-0520e98.log` | PostgreSQL pytest `-v`: 531 passed, 13 skipped, 0 failed, exit 0 | 0520e98 (from file name; the log records no commit) |
| S2 | `D:/github-bhupendralabs-slack/terraform-ui/work/qa-02/pg-stage-d-filtered-0520e98.log` | Stage D subset: 299 passed, 0 failed. Cross-check only | 0520e98 (file name) |
| S3 | `D:/github-bhupendralabs-slack/terraform-ui/.claude/worktrees/tl-d10-base/work/pw-desktop-d5312ce.log` | Playwright desktop, 45 tests: 41 passed, 4 failed (all T-C8/T-C9, Stage C) | d5312ce (file name) |
| S4 | `D:/github-bhupendralabs-slack/terraform-ui/.claude/worktrees/tl-d10-base/work/pw-mobile-acceptance-d5312ce.log` | Playwright mobile-acceptance, 16 tests: 12 passed, 4 failed (T-C8/T-C9) | d5312ce (file name) |
| S5 | `D:/github-bhupendralabs-slack/terraform-ui/.claude/worktrees/tl-d10-base/work/pw-t-d10-03.log` | Single run of T-D10-03: 1 passed. No commit recorded; supporting only | none |
| S6 | `D:/github-bhupendralabs-slack/terraform-ui/.claude/worktrees/tl-d10-base/work/pw-targeted.log` | 3 run, 3 failed, including `flows.spec.ts:59` C4-5 (D7-1). Timeout. No commit recorded | none |

## Per-task and per-test results

### D.1 Configuration

| Item | Test | File | Last recorded result | Source | Status |
|---|---|---|---|---|---|
| D1-1 | `test_D1_1_*` | `api/tests/db/test_connection_detail_rules.py`, `api/tests/unit/test_discovery_config.py` | PASSED (all cases) | S1 | verified |
| D1-2 | `test_D1_2_*` | same two files | PASSED (all cases) | S1 | verified |
| D1-3 | `test_D1_3_*` | `api/tests/unit/test_discovery_config.py` | PASSED (all cases) | S1 | verified |
| SEC-D1-1 to 6 | none found: `git grep` for `SEC-T0`/`SEC-D1` in `api/tests` and `web/e2e` returned nothing | none | none | none | reported only |

### D.2 AWS read-only discovery

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D2-01 | `api/tests/unit/test_aws_discovery.py` | PASSED | S1 | verified | file unchanged |
| T-D2-02 | same | PASSED (3 functions) | S1 | verified | file unchanged |
| T-D2-03 | same | PASSED (ec2, iam pagination) | S1 | verified | file unchanged |
| T-D2-04 | same | PASSED | S1 | verified | file unchanged |
| T-D2-05 | same | PASSED (2 functions) | S1 | verified | file unchanged |
| T-D2-06 | same (not in the old 02d table) | PASSED | S1 | verified | file unchanged |
| T-D2-07 | same (not in the old 02d table) | PASSED (2 functions) | S1 | verified | file unchanged |
| T-D2-08 | same (not in the old 02d table) | PASSED (2 functions) | S1 | verified | file unchanged |

### D.3 Terraform source discovery

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D3-01 | `api/tests/unit/test_terraform_discovery.py` (lowercase `test_t_d3_*`) | PASSED | S1 | verified | file unchanged |
| T-D3-02 | same | PASSED (2 functions) | S1 | verified | file unchanged |
| T-D3-03 | same | PASSED | S1 | verified | file unchanged |
| T-D3-04 | same | PASSED | S1 | verified | file unchanged |
| T-D3-05 | same | PASSED (3 functions) | S1 | verified | file unchanged |
| T-D3P-01 to 10 | `api/tests/db/test_inventory_source_persistence.py` | PASSED (all 10) | S1 | verified | file unchanged |

### D.4 Reconciliation

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D4-01 | `api/tests/unit/test_reconcile.py` | PASSED | S1 | verified | file changed after 0520e98 |
| T-D4-02 | same | PASSED | S1 | verified | file changed after 0520e98 |
| T-D4-02a | same (not in the old 02d table) | PASSED | S1 | verified | file changed after 0520e98 |
| T-D4-03 | same | PASSED | S1 | verified | file changed after 0520e98 |
| T-D4-04 | same | PASSED (2 functions) | S1 | verified | file changed after 0520e98 |
| T-D4-05 | same | PASSED (2 functions) | S1 | verified | file changed after 0520e98 |
| T-D4-06 | same | PASSED | S1 | verified | file changed after 0520e98 |

### D.5 Inventory and discovery API

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D5-01 | `api/tests/db/test_inventory_api.py` | PASSED | S1 | verified | file changed after 0520e98 |
| T-D5-02 | same | PASSED | S1 | verified | file changed after 0520e98 |
| T-D5-03 | same | PASSED (viewer, auditor, approver cases; admin allowed in a separate test) | S1 | verified | file changed after 0520e98 |

### D.6 Dynamic form selectors

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D6-01 | `api/tests/db/test_inventory_selectors.py` | PASSED (both functions, all kinds) | S1 | verified | file changed after 0520e98 |
| T-D6-02 | same | PASSED | S1 | verified | file changed after 0520e98 |
| T-D6-03 | same | PASSED | S1 | verified | file changed after 0520e98 |

### D.7 Existing-resource selection for modify

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D7-01 | `api/tests/db/test_inventory_modify.py`, `api/tests/db/test_inventory_modify_api.py` | PASSED | S1 | verified | modify.py changed; modify_api.py unchanged |
| T-D7-02 | same two files | PASSED | S1 | verified | same |
| T-D7-03 | same two files | PASSED | S1 | verified | same |
| T-D7-04 | same two files | PASSED | S1 | verified | same |
| T-D7-05 | same two files | PASSED (HTTP and DB) | S1 | verified | same |
| T-D7-06 | same two files | PASSED | S1 | verified | same |
| T-D7-07 | `api/tests/db/test_inventory_modify_api.py` | PASSED | S1 | verified | file unchanged |
| D7-1 browser (C4-5, `web/e2e/flows.spec.ts:59`) | `web/e2e/flows.spec.ts` | FAILED (timeout 60 s) | S6 | reported only (failure, no commit, no later pass) | n/a |

### D.8 Background sync and live updates

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D8-01 | `api/tests/db/test_inventory_sync.py` | PASSED (3 functions) | S1 | verified | file changed after 0520e98 |
| T-D8-02 | same | PASSED (3 functions) | S1 | verified | file changed after 0520e98 |

### D.9 MCP tools

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D9-01 | `api/tests/db/test_mcp_inventory.py` | PASSED | S1 | verified | file unchanged |
| T-D9-02 | same | PASSED | S1 | verified | file unchanged |
| T-D9-03 | same | PASSED | S1 | verified | file unchanged |

### D.10 Web

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D10-01 | `web/e2e/acceptance/t-d10-01-inventory.spec.ts` (2 tests) | PASSED on desktop (ok 13, 14) and mobile-acceptance (ok 13, 14) | S3, S4 | verified at d5312ce | spec changed after d5312ce |
| T-D10-02 | `web/e2e/acceptance/t-d10-02-live-refresh.spec.ts` | PASSED on desktop (ok 15, 7.0 s) and mobile-acceptance (ok 15) | S3, S4 | verified at d5312ce | spec unchanged |
| T-D10-03 | `web/e2e/acceptance/t-d10-03-selectors.spec.ts` | PASSED on desktop (ok 16), mobile-acceptance (ok 16); single run in S5 (no commit) | S3, S4 | verified at d5312ce | spec changed after d5312ce |

### D.11 Testing summary

This document. No test IDs.

### D.12 Terraform import eligibility

| Test | File | Last recorded result | Source | Status | Head drift |
|---|---|---|---|---|---|
| T-D12-01 | `api/tests/db/test_import_eligibility.py` | PASSED | S1 | verified | file changed after 0520e98 |
| T-D12-02 | same | PASSED (2 functions) | S1 | verified | file changed after 0520e98 |
| T-D12-03 | same | PASSED (4 functions) | S1 | verified | file changed after 0520e98 |
| T-D12-04 | same | PASSED (3 functions) | S1 | verified | file changed after 0520e98 |
| T-D12-05 | same | PASSED | S1 | verified | file changed after 0520e98 |
| D12-3 | none (moved to Stage E; no import requests exist) | none | none | none | n/a |

### Extra tests with no T-ID (for coverage)

| Task | Test | File | Result | Source | Status |
|---|---|---|---|---|---|
| D.5 | `test_D5_migration_0004_round_trip_and_no_drift` | `api/tests/db/test_inventory_migration.py` | PASSED | S1 | verified |
| D.7 | `test_D7_migration_0004c_round_trip` | `api/tests/db/test_inventory_modify.py` | PASSED | S1 | verified |
| D.7 | `test_D1_cursor_*` (3 cases) | `api/tests/db/test_mcp_modify.py` | PASSED | S1 | verified |
| D.6 | `test_D6_*` over MCP (4 cases) | `api/tests/db/test_mcp_modify_rules.py` | PASSED | S1 | verified |
| D.8 | `test_D8_migration_0004a_round_trip` | `api/tests/db/test_inventory_event_migration.py` | PASSED | S1 | verified |

## Totals

- Stage D tasks (D.1 to D.12): 10 verified (D.2 to D.10, D.12). D.1 is partly verified: D1-1 to D1-3 are verified; SEC-D1-1 to 6 are reported only (no tests in the tree). D.11 is this summary.
- Test IDs (T-D2-01 to T-D12-05): 56 listed. 56 verified (each has a PASSED line in S1 or S3/S4). 0 reported only.
- Reported only, other: SEC-D1-1 to 6 (no test), D7-1 browser C4-5 (failed in S6, no later pass), D12-3 (moved to Stage E, no test).
- Every backend "verified" row is at commit 0520e98 and is not re-run at int/project head.

## Head drift (int/project 557fc13)

- `api/app` modules changed after 0520e98: `auth/rbac.py`, `db/schema.py`, `domain/agent_source.py`, `domain/inventory_verification.py`, `domain/leases.py`, `domain/secret_check.py`, `mcp_server.py`, `routers/events_api.py`, `routers/inventory_api.py`, `routers/platform_api.py`, `routers/projects_api.py`, `services/inventory.py`, `services/request_queue.py`, `services/workspace.py`, `store/postgres_requests.py`.
- D test files changed after 0520e98: `test_reconcile.py`, `test_inventory_api.py`, `test_inventory_selectors.py`, `test_inventory_modify.py`, `test_inventory_sync.py`, `test_import_eligibility.py`.
- Web specs changed after d5312ce: `t-d10-01-inventory.spec.ts`, `t-d10-03-selectors.spec.ts`.

## Web gates (worktree `web/`, 29 Dec 2026)

| Command | Exit | Result |
|---|---|---|
| `npm ci` | 0 | node_modules was missing; installed. Peer-dependency warnings only |
| `npm test` | 0 | 21 files passed, 191 tests passed |
| `npm run lint` | 0 | eslint, no output |
| `npx tsc --noEmit` | 2 | `app/layout.tsx(13,50): error TS2304: Cannot find name 'LayoutProps'` |

Diagnostic for tsc: `LayoutProps` is a global type that Next.js generates into `.next/types`. A fresh worktree has no `.next`. `npx next typegen` (exit 0) followed by `npx tsc --noEmit` returns exit 0. The tsc gate therefore needs typegen first. No stack was started.

## Gaps

1. No backend run exists at the int/project head. All 56 IDs are verified at 0520e98 only, and api/app plus six D test files changed after it.
2. T-D10-01 and T-D10-03 specs changed after the d5312ce desktop run. They need a re-run.
3. The browser check D7-1 (`flows.spec.ts:59`, C4-5) failed by timeout in S6. No commit is recorded and no later pass exists.
4. The 02d phase file's D.11 table still lists T-D10-01 and T-D10-03 as "unverified" and cites `lead/d10-recut`. S3 shows them passing. This file was not edited here; the owner's review is required under the working order in CLAUDE.md.
5. SEC-D1-1 to 6 have no tests in the tree.
6. Stage C T-C8 and T-C9 failed in S3 and S4 (4 failures each). These are outside Stage D but Stage D acceptance waits for Stage C.
7. The tsc gate needs `npx next typegen` before `npx tsc --noEmit` on a fresh worktree.
