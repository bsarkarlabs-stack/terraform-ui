# R04 pre-fix test baseline (T-R04)

- Task: R04, collect API, web, Playwright and security cases and establish a pre-fix baseline (TASKS.md, TEST_PLAN.md T-R04).
- Writer: Meera Shah, QA Lead (Laptop 1). Verifier per the assignment index: Naina Kapoor (pending).
- HEAD SHA: `96ad9b3814bd8abca1f810ede5971c3b0cf4c51e` (branch `dev`, subject "docs: mark R01 VERIFIED on a0931c4 after independent QA").
- Date: 2026-12-31, 16:48 IST at collection.
- Dependency: R03 (Aman) in progress. Its Docker health result is not recorded here.
- Method: counts were taken from the committed HEAD tree only (`git grep`, `git ls-tree`, `git show <SHA>:path`). Uncommitted working-tree changes (about 86 modified or untracked entries) were ignored.

## Status of this document

- **No test was run.** No pytest, vitest, Playwright, lint, Docker, container or browser command was executed for these counts.
- Every number below is a count from grep at HEAD. It is not a collected count and not a pass count. Parametrized pytest cases, `it.each` expansions and Playwright projects will change the collected totals.
- No pass counts are claimed. R04 is **not** VERIFIED.
- Output of the next run must be recorded against the same SHA with command, exit code, collected count, pass, fail, skip (with reason), xfail and fixme.

## 1. Case counts by type (grep at HEAD)

### 1.1 API (pytest, `api/tests`)

| Folder | Files with `def test_` | `def test_` declarations | Notes |
|---|---|---|---|
| `api/tests/unit` | 130 | 1187 | 132 `.py` files in folder |
| `api/tests/db` | 84 | 487 | Skips unless `TEST_OWNER_DATABASE_URL` and `TEST_APP_DATABASE_URL` are set (`db/conftest.py`) |
| `api/tests/contract` | 10 | 61 | 3 tests use `skipif(not WEB.is_dir())`, so they need `web/` mounted |
| `api/tests/e2e` | 5 | 10 | Skipped unless `SBE_E2E=1` (`e2e/conftest.py`); needs the acceptance stack |
| `api/tests/security` | 5 | 22 | Dedicated M-series security cases (`__init__.py` has no test) |
| **Total** | **234** | **1767** | 235 `test_*.py` files in total. No top-level test files |

Other pytest markers at HEAD (grep line counts):
- `pytest.mark.xfail`: 69 lines. Strict xfail is used, so an unexpected pass is a failure. Largest files: `unit/test_stage_g_apply.py` (9), `unit/test_stage_g_approval.py` (7), `unit/test_stage_g_import.py` (6), `unit/test_stage_g_security.py` (5).
- `pytest.mark.skip(`: 10 unconditional. `pytest.skip(`: 5 calls (conditional, in code). `pytest.mark.skipif`: 15. Module-level `pytestmark` skip is also used in several db and security files.
- `pytest.mark.cursor_real`: 7 (deselected by default through `addopts = -m 'not cursor_real'` in `api/pyproject.toml`).
- `pytest.mark.simulated`: 15.

### 1.2 Web (vitest, `web/`)

| Area | Test files | `it(` / `test(` call sites |
|---|---|---|
| `web/app` | 20 | 118 |
| `web/components` | 17 | 112 |
| `web/lib` | 41 | 433 |
| `web/` root (`acceptance-support`, `proxy`, `next.config`) | 3 | 29 |
| **Total** | **81** | **692** (195 `describe(`) |

- `it.only`, `test.only`, `it.skip`, `it.todo`, `describe.skip`: 0 at HEAD.
- Runner: `web/package.json` script `"test": "vitest run"`, config `web/vitest.config.ts`. Lint: `eslint`. Types: `npx tsc --noEmit` (LOCAL_TESTS).

### 1.3 Playwright (`web/e2e`, config `web/playwright.config.ts`)

| Group | Spec files | `test(` declarations | `test.fixme(` declarations | `test.skip(` conditional |
|---|---|---|---|---|
| `e2e/acceptance` | 17 | 55 | 3 | 1 |
| `e2e/stages` (E, F, G, H, I, J, K) | 20 | 29 | 66 | 0 |
| `e2e/flows.spec.ts` | 1 | 6 | 0 | 2 |
| `e2e/pages.spec.ts` | 1 | 4 | 0 | 0 |
| **Total** | **39** | **94** | **69** | **3** |

- `test.describe(`: 21. `test.only`: 0.
- 13 further `test.fixme` tokens are inside comment lines and are not declarations. Only the 69 real declarations are counted.
- Projects (config): `desktop` (1280 px, excludes `e2e/stages` and `@mobile`) is mandatory for current release (D-026). `stages` runs only `e2e/stages`. `mobile` and `mobile-acceptance` are optional and out of scope (D-026).
- Desktop project scope at HEAD: 65 `test(` declarations (acceptance 55, flows 6, pages 4), 3 `fixme`, 3 conditional skip. The number actually run also depends on the `@mobile` grep, which was not counted.
- `fixme` cases and conditional skips are not passes. The fixme titles name the missing feature (for example "needs busy on GET /agents").

### 1.4 Security-classified cases (name-based classification, heuristic)

Rule used: file name matches `secur|redact|isol|csp|rbac|tenant|auth|no-echo|no_echo|headers|forbidden|route-guard|other-project|client-isolation`. Files named for the AWS security-group resource (`security-group`, `SecurityGroup`) were removed, so that they are not counted as security controls. This rule is a heuristic and is not a reviewed list. Naina or Zoya should confirm it.

| Layer | Files | Declarations (grep) | Notes |
|---|---|---|---|
| API dedicated `api/tests/security/` | 5 | 22 | M1, M2, M3, M4, M7 |
| API other security-named files | 14 | 78 | `db/test_auth_rbac.py`, `db/test_k04_activation_tenant_isolation.py`, `db/test_stage_c_security.py`, `db/test_target_rbac.py`, `db/test_target_sse_authz.py`, `unit/test_agent_session_auth.py`, `unit/test_security_m3_m6_account_id_routes.py`, `unit/test_security_m3_m6_runtime_grants.py`, `unit/test_stage_g_security.py`, `unit/test_stage_i_security.py`, `unit/test_stage_j_client_isolation.py`, `unit/test_stage_k_05_onboarding_security.py`, `unit/test_workspace_git_isolation.py` and `unit/test_security_group_rules.py` (name-matched; 2 declarations; AWS security-group rule logic, not a control) |
| Vitest | 1 | 28 | `web/lib/csp.test.ts` |
| Playwright | 7 | 12 plain, 1 fixme | `e2e/acceptance/t-c17-route-guard.spec.ts`, `t-c2-other-project.spec.ts`, `t-c8-audit-forbidden.spec.ts`, `e2e/stages/g/tenant-isolation.spec.ts` (fixme), `e2e/stages/i/secrets-no-echo.spec.ts`, `e2e/stages/i/security-headers.spec.ts`, `e2e/stages/k/stage-k-security.spec.ts` |

API security total under this rule: 19 files, 100 declarations, of which 2 belong to the name-matched `test_security_group_rules.py`.

## 2. Pre-fix baseline statements

- Expected failures in the baseline: strict xfail in pytest (69 lines) and Playwright fixme (69 declarations). Both are reported as xfail or fixme, not as pass.
- Environment-gated groups that will skip if the environment is missing: `api/tests/db` (487 declarations), `api/tests/e2e` (10), `api/tests/contract` web-mount checks (3). A run without the Compose `tests` service or the acceptance stack must not be recorded as a full pass.
- The pre-fix baseline is not a verdict on any task. A failure found here is a baseline item for R05 (Kavya, reproduction) and the owning writer.
- Full collection (`pytest --collect-only`, `playwright test --list`) is still to be done in the windows below. The grep counts above are not a substitute.

## 3. Commands by window (for PM scheduling after R03)

Use an isolated copy of HEAD, not the dirty working tree (D-037). Create it with `git archive 96ad9b3814bd8abca1f810ede5971c3b0cf4c51e` into an empty folder outside the repository. Create any `.venv` and `node_modules` inside that copy only. Do not run in the shared working tree.

Use compose project name `sbe-aarav-meera` for Meera's runs (LOCAL_TESTS rule). Do not run containers from another project's name. `stop` only that project afterwards.

### Window W1: host, no containers (after R03 Node, Python and locks are verified)

1. `git archive 96ad9b3814bd8abca1f810ede5971c3b0cf4c51e | tar -x -C <empty-dir>` then record `git rev-parse HEAD` of the source repository.
2. API collection only (no run): `cd <candidate>/api` then `python -m pytest --collect-only -q -p no:cacheprovider` (venv with `requirements-dev.txt`). Record collected count and any collection error.
3. Web: `cd <candidate>/web` then `npm ci`, `npm test` (vitest run), `npm run lint`, `npx tsc --noEmit`. Record counts and exit codes.
4. Playwright collection only (no browser launch): `npx playwright test --project=desktop --list` and `npx playwright test --project=stages --list`. Optional: `--project=mobile --list`, `--project=mobile-acceptance --list` (out of scope, D-026).
5. Contract web-mount tests need `web/` present. Run the API contract folder from the candidate root so `WEB.is_dir()` is true, or record the 3 skips.

### Window W2: Docker API on PostgreSQL 16 (after R03 Docker health PASS)

6. From the candidate root: `docker compose -p sbe-aarav-meera --profile test run --rm --build tests`. Record exit code, the `-ra` summary (pass, fail, skip with reasons, xfail, xpass), and collected count.
7. Check that the `db` group ran and did not skip. Any skip must be listed with its reason.
8. Stop the project: `docker compose -p sbe-aarav-meera down` (no `-v`).

### Window W3: acceptance stack and desktop browser (after W2 has finished, no image build during the browser run)

9. Free ports 13000 and 18000 must be unused. The candidate folder must be the one the API mounts (`check_api_mounts` refuses otherwise).
10. Start the stack from the candidate `api/` with its venv: `.venv/Scripts/python -m tests.e2e.stack up --identity admin` (Compose project `sbe-e2e`, override `docker-compose.e2e.yml`).
11. API e2e: `cd <candidate>/api` then `SBE_E2E=1 .venv/Scripts/python -m pytest tests/e2e -ra`.
12. Mandatory desktop browser: `cd <candidate>/web` then `E2E_BASE_URL=http://127.0.0.1:13000 npx playwright test --project=desktop`. Channel is `msedge` (installed Microsoft Edge needed).
13. Stage browser: `cd <candidate>/web` then `E2E_BASE_URL=http://127.0.0.1:13000 npx playwright test --project=stages`. Expect fixme and skip to be reported as not run.
14. Stop the stack: `.venv/Scripts/python -m tests.e2e.stack down` (keeps volumes, no `-v`).

### Window W4: security subset (after W2 and W3, reuses the same candidate)

15. API security selectors (run in the Compose test service, same pattern as the LOCAL_TESTS targeted command): `tests/security`, `tests/db/test_auth_rbac.py`, `tests/db/test_k04_activation_tenant_isolation.py`, `tests/db/test_stage_c_security.py`, `tests/db/test_target_rbac.py`, `tests/db/test_target_sse_authz.py`, and the `tests/unit/test_*security*` and `test_stage_*_security.py` files listed in section 1.4.
16. Vitest: `cd <candidate>/web` then `npx vitest run lib/csp.test.ts`.
17. Playwright security: `cd <candidate>/web` then `npx playwright test e2e/stages/i/security-headers.spec.ts e2e/stages/i/secrets-no-echo.spec.ts e2e/stages/k/stage-k-security.spec.ts e2e/stages/g/tenant-isolation.spec.ts --project=stages` and `npx playwright test e2e/acceptance/t-c17-route-guard.spec.ts e2e/acceptance/t-c2-other-project.spec.ts e2e/acceptance/t-c8-audit-forbidden.spec.ts --project=desktop`.

Stop after each window and record: command, SHA, exit code, counts, skips and xfail with reasons. Do not re-run an unchanged passing window for a later task (D-037).

## 4. Still pending (genuine checks not done)

- R03 Docker health and version result (Aman) is required before W2.
- W1 to W4 have not been run. No pass counts exist.
- Independent verification of this document by Naina Kapoor (T-R04 verifier) is pending.
- R04 is not VERIFIED. Its mark depends on the verifier and on the W1 to W4 results recorded against the same SHA.

Commit of this file: see the git log for `docs/R04_BASELINE.md`. Not pushed.
