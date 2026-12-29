# Stabilization S5: identity-dependent runs for T-C8 and T-C9 (prepared, not run)

Status: prepared only. Nothing in this note has been executed. Run it only after the Stabilization Team Lead releases
the sbe-e2e stack (web 127.0.0.1:13000, API 127.0.0.1:18000).

## Rules for these runs

- One identity per run. The API is recreated with `identity <name>` before each spec group, and the spec group runs
  only after that command has returned healthy.
- Each spec checks the identity first (`expectIdentity` in `web/e2e/acceptance/support.ts`). A wrong identity fails
  on the first assertion, before any page check.
- The identity argument is the short name, not the login: `requester` = `e2e-requester`, `auditor` = `e2e-auditor`,
  `admin` = `e2e-admin` (`IDENTITIES` in `api/tests/e2e/stack.py`).
- No authentication bypass and no role switch in application code. The identity comes from `E2E_DEV_USER` in the
  test compose override (`docker-compose.e2e.yml`).
- Run the Python driver from `api/`. A new worktree has no `api/.venv`; if it is missing, set `E2E_PYTHON` to a
  Python 3 executable and use `"$E2E_PYTHON" -m tests.e2e.stack ...` in place of the `.venv` command.
- The Playwright base URL must be the sbe-e2e web port, `E2E_BASE_URL=http://127.0.0.1:13000`. The default in
  `web/playwright.config.ts` is 3000 (the laptop stack), which must not be used here.

## Command list (in this order)

Prerequisite (only when the Lead releases the stack and it is not yet up):

```
cd api && .venv/Scripts/python -m tests.e2e.stack up --identity admin
```

Run 1, T-C8 with identity `requester` (spec: `web/e2e/acceptance/t-c8-audit-forbidden.spec.ts`):

```
cd api && .venv/Scripts/python -m tests.e2e.stack identity requester
cd web && E2E_BASE_URL=http://127.0.0.1:13000 npx playwright test e2e/acceptance/t-c8-audit-forbidden.spec.ts --project=mobile-acceptance
```

Run 2, T-C9 with identity `auditor` (spec: `web/e2e/acceptance/t-c9-audit-auditor.spec.ts`). Start only after Run 1 has finished:

```
cd api && .venv/Scripts/python -m tests.e2e.stack identity auditor
cd web && E2E_BASE_URL=http://127.0.0.1:13000 npx playwright test e2e/acceptance/t-c9-audit-auditor.spec.ts --project=mobile-acceptance
```

After Run 2, restore the admin identity for the specs that expect it (T-C10 and the other admin specs):

```
cd api && .venv/Scripts/python -m tests.e2e.stack identity admin
```

Stop the stack only when the Lead says so (`down` keeps the volumes; no `-v`):

```
cd api && .venv/Scripts/python -m tests.e2e.stack down
```

## Open points for the Stabilization Team Lead

- The runs above use `mobile-acceptance` (390 px viewport). The `desktop` project (1280 px) also matches the acceptance
  files, so a desktop repeat of Run 1 and Run 2 would need the same identity steps in the same order. Whether to run it
  is the Lead's decision.
- The T-C9 specs read the audit log that the T-C8 run leaves behind. Do not run T-C8 and T-C9 in parallel.
- No result is recorded here. Record the exact Playwright output for each run in the stabilization report.
