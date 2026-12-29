# QA re-verification: Stage D (phase 02d) on the closure head

Verifier: qa-tester (independent). Date: 29 Dec 2026.
Commit verified: `9b5cd6f8214e8e0a4dff307d6239377a6d906fae` (`tl/d10-base-merge` points at the same commit; descends from 191ccf6).
Scope: DEF-1 fix (adcd006, merged 5967b42), Stage D acceptance items in `02d-stage-d-aws-discovery-inventory.md`, D.10 browser items, D.11, D.12. No application code changed. No merge, no push.

## Verdict: NOT ACCEPTED

Blocking items:
1. **DEF-R1 (medium), DEF-1 only partly fixed.** The five 400 refusal texts now match the API exactly. The 404 (`not_found`) and 409 (`no_observed_run`) texts are still replaced by web copy. D.7 says each refusal returns the fixed message from `MODIFY_REFERENCE_MESSAGES` and the frontend shows it; D.10-3 says the refusal copy matches the API's fixed messages.
2. **T-D10-01, T-D10-02, T-D10-03 not run on this head.** Browser specs exist on this head, but I did not run them (browser stack and ports 3000, 8000, 13000, 18000 are outside this assignment). Per-page states (D.10-1, D.10-2) are therefore unverified too.

## DEF-1 check (web/lib/change-payload.ts vs api/app/services/inventory.py)

Method: a Node script extracted `MODIFY_REFERENCE_MESSAGES` from the API file and `MODIFY_REFUSAL_TEXTS` from the web file and compared them as exact strings.

| API code | HTTP (requests_api.py:178) | Web handling | Result |
|---|---|---|---|
| not_modify | 400 | in MODIFY_REFUSAL_TEXTS, shown verbatim | exact match |
| type_mismatch | 400 | in set, verbatim | exact match |
| not_managed | 400 | in set, verbatim (contains "Import workflow") | exact match |
| not_verified | 400 | in set, verbatim | exact match |
| already_referenced | 400 | in set, verbatim | exact match |
| not_found | 404 | ITEM_NOT_AVAILABLE (generic copy) | NOT verbatim |
| no_observed_run | 409 | ITEM_REFUSED (generic copy); a 409 carries no detail to the web | NOT verbatim |

Evidence: `web/lib/change-payload.ts` `itemRefusalMessage` returns `ITEM_NOT_AVAILABLE` for `not_found` and `ITEM_REFUSED` for `conflict`. `web/lib/api/client.ts` `failureFor` returns no `detail` for 404 or 409. The DEF-1 commit message says "404 and 409 copy is unchanged", and the unit test `keeps the 404 and 409 copy unchanged` asserts that. That is a deliberate choice, but it is not what D.7 and D.10-3 require. The generic 409 copy also omits the API's instruction to run discovery again, so a user with a deployed item that has no observed run is not told the fix.

Reproduction for DEF-R1:
1. Create a modify request in the New change form with an inventory item whose `deployment_status` is `deployed` and `observed_run_id` is NULL (or an item from another project).
2. Submit.
3. Expected: the form shows the API text, "the inventory item has no observed discovery run; run discovery again before referencing it" (409) or "the inventory item was not found for this request's target" (404).
4. Actual: the form shows "This resource cannot be used for this change..." (409) or "This resource is not available to you for this change..." (404).

Note: the 404 text is the same for every foreign, other-target and unknown item, so showing it leaks nothing. The Lead should decide whether to show it verbatim, and record the decision in D.7 or D.10-3.

## Stage D acceptance IDs

Counts are from the verbose run of the full API suite (below). "Passed" means each test was seen as PASSED in the log.

| ID | Status | Evidence |
|---|---|---|
| D1-1, D1-2 | PASS | `tests/db/test_connection_detail_rules.py` (D1_1, D1_2 cases, all PASSED); `tests/unit/test_discovery_config.py` (56 PASSED) |
| D1-3 (SBE_DISCOVERY_MINUTES) | NOT VERIFIED | not mapped to a test ID by me |
| SEC-D1-* | NOT VERIFIED | not in this verdict's scope |
| D2 T-D2-01..08 | PASS | `tests/unit/test_aws_discovery.py` (54 PASSED, 0 failed) |
| D3 T-D3-01..05 | PASS | `tests/unit/test_terraform_discovery.py` (13 PASSED): t_d3_01 to t_d3_05 including symlink and traversal cases |
| D3P T-D3P-01..10 | PASS | `tests/db/test_inventory_source_persistence.py` (10 PASSED) |
| D4 T-D4-01..06 (+02a) | PASS | `tests/unit/test_reconcile.py` (31 PASSED) |
| D5 T-D5-01..03 | PASS | `tests/db/test_inventory_api.py` (7 PASSED): cross-project 404, idempotent start, viewer 403 |
| D6 T-D6-01..03 | PASS | `tests/db/test_inventory_selectors.py` (9 PASSED) |
| D7 T-D7-01..07 | PASS | `tests/db/test_inventory_modify.py` (28), `tests/db/test_inventory_modify_api.py` (16); T-D7-06 409 with no 500 confirmed; T-D7-07 pending plus queued manual job confirmed; `test_D7_migration_0004c_round_trip` PASSED |
| D8 T-D8-01, 02 | PASS | `tests/db/test_inventory_sync.py` (6 PASSED), including the SSE `inventory.updated` frame |
| D9 T-D9-01..03 | PASS | `tests/db/test_mcp_inventory.py` (6 PASSED) |
| D10 T-D10-01 | NOT RUN | spec `web/e2e/acceptance/t-d10-01-inventory.spec.ts` exists; not executed on this head |
| D10 T-D10-02 | NOT RUN | spec `web/e2e/acceptance/t-d10-02-live-refresh.spec.ts`; the phase file records a pass on d5312ce only, not on this head |
| D10 T-D10-03 | NOT RUN | spec `web/e2e/acceptance/t-d10-03-selectors.spec.ts` exists; not executed on this head |
| D10-1, D10-2, D10-3 (static) | NOT VERIFIED (run) | static read of `web/lib/selector-fields.ts` `modifyChoices`: managed, source ok, deployed gives a direct choice; managed Git-defined with stack and address gives a config-only choice for not_deployed, unknown or not_verified; unmanaged and pending are never listed. This matches S4 option D. Browser states are unverified. |
| D12 T-D12-01..05 | PASS | `tests/db/test_import_eligibility.py` (22 PASSED): unmanaged eligible; managed or Git-defined locked; ambiguous identity unknown; foreign item 404; endpoint makes no AWS call (T-D12-05) |
| DEF-1 | PARTIAL | 5 of 7 API texts verbatim; see DEF-R1 |
| Migrations 0004, 0004a, 0004c | PASS | `test_D5_migration_0004_round_trip_and_no_drift`, `test_D8_migration_0004a_round_trip`, `test_D7_migration_0004c_round_trip` PASSED |

## Exact counts

- Full API suite, PostgreSQL 16, own Compose project `qa-sd-reverify`, command `docker compose -p qa-sd-reverify -f docker-compose.yml -f docker-compose.test.yml run --rm tests` (with `pytest -v -rs`): **531 passed, 13 skipped, 1 warning, 0 failed, exit 0** (205.09 s).
- The 13 skips are environment skips, none in Stage D DB tests: 3 in `tests/contract/test_web_api_contract.py` ("web/ is not mounted here"), 10 in `tests/e2e/` ("acceptance stack not running: set SBE_E2E=1").
- Stage D files (passed / failed / skipped): aws_discovery 54/0/0; discovery_config 56/0/0; reconcile 31/0/0; terraform_discovery 13/0/0; inventory_api 7/0/0; inventory_modify 28/0/0; inventory_modify_api 16/0/0; inventory_selectors 9/0/0; inventory_source_persistence 10/0/0; inventory_sync 6/0/0; import_eligibility 22/0/0; mcp_inventory 6/0/0; mcp_modify 3/0/0; mcp_modify_rules 4/0/0; inventory_migration 1/0/0; inventory_event_migration 1/0/0.
- Web unit suite (`npx vitest run`): **15 files, 136 passed, 0 failed**. DEF-1 files (`lib/change-payload.test.ts`, `lib/api/client-detail.test.ts`): 16 passed.
- Web type-check (`npx tsc --noEmit`): exit 0 after `npx next typegen`. Before typegen it failed with `Cannot find name 'LayoutProps'` in `app/layout.tsx` (a generated Next type, not a code defect).
- Web lint (`npx eslint` on the five DEF-1 files): exit 0.

## Not checked

- Browser specs T-D10-01, T-D10-02, T-D10-03 and the 390 px and axe checks for the inventory and new-change pages.
- Stage C acceptance (a dependency of Stage D; the phase file says Stage D acceptance waits for it).
- SEC-D1 items, `SBE_DISCOVERY_MINUTES` (D1-3), API ruff and mypy, and the secret scan.
- Live AWS, GitHub or Cursor paths (out of scope for the mock phase).

## Environment

- Other Compose projects were running on the host (`sbe-platform`, `sbe-e2e`, `sbe-tl-d7`, `sbe-d7`, `sbe-gap-dev02`). They were not used or changed. The test run used only project `qa-sd-reverify`, published no host ports, and used a test-only env file outside the repo.
- `web/node_modules` and `web/.next` were created in the worktree (both git-ignored).
