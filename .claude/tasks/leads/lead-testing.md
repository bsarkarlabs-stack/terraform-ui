# Lead brief: testing lead

Base: origin/main `87a29b8`, 29 Dec 2026. Role: `qa-tester` (reusable, independent) with the coordination duties below. Owner rule: testing is run later, when the owner says go, or in parallel with build work on the owner's word.

**The testing lead writes no features.** It owns the stack queue, the run order, the default run, the acceptance record for Stages C and D, and the DB-backed pytest runs. It reports to the coordinator (Senior Tech Lead).

## 1. Scope

- **Stack queue:** one `sbe-e2e` Docker stack at a time (`api/tests/e2e/stack.py`, `docker-compose.e2e.yml`, ports 13000 and 18000). The laptop stack (ports 3000 and 8000) is not used for runs.
- **Playwright run order** and tags: `web/e2e/acceptance/` (Stage C and D specs, on main), `web/e2e/stages/` (new; see the gap below), tags `@stage-efk` and `@stage-ghij`.
- **Default run:** CLAUDE.md commands plus the Playwright suite (section 3).
- **Acceptance record for Stage C and D:** section 4.
- **DB-backed pytest:** one PostgreSQL container at a time, through `docker-compose.test.yml` (`tests` service, `TEST_OWNER_DATABASE_URL`).
- **Acceptance IDs in scope:** Stage C, 18 (T-C1 to T-C18, `02c` C.10 and owner additions). Stage D, 49 distinct IDs named in `02d` D.11. Stabilization items S-1 to S-8 (TEAMS.md section 10).

**Gaps (say so, do not invent):**
- `web/e2e/stages/` does not exist on main or on any branch. `qa/playwright-stage-e-f-k` and `qa/playwright-stage-g-h-i-j` point at the main head with no commits.
- The request said `S2`. In TEAMS.md it is S-2 (T-C17 route guard). `decisions.md` item S2 is the automation repository name, which is not a test item. This brief uses S-2.
- TEAMS.md section 4 names `tests/db`. The DB tests are in `api/tests/db/`. The drift check is `api/tests/db/test_schema_matches_migrations.py` (on main at `87a29b8`).

## 2. Owned files and ownership conflicts

Owned:
- `web/e2e/stages/**` (new, written from the phase-file IDs, tagged)
- run logs under `work/test-runs/` (git-ignored)
- the queue log `work/test-runs/queue.md` (git-ignored)

Not owned (do not touch):
- `web/e2e/acceptance/**`: Stage C is stabilization-02. `web/e2e/**` is dev-08's fix. Coordinator agrees that `web/e2e/stages/` is a carve-out inside dev-08's area.
- `api/tests/e2e/stack.py` and the E2E seed files: stabilization-01 (TEAMS.md section 3). **Conflict:** TEAMS.md gives stabilization-01 "the run order" too. Proposed split: stabilization-01 keeps the stack files; the testing lead owns the queue and the run order. Coordinator to confirm.
- `docker-compose*.yml`, `web/playwright.config.ts`: coordinator approval per change.
- No feature code in any `app/`, `routers/`, `services/`, `components/` or `lib/` path.

## 3. Default run and Playwright order

Default run (only when the owner says go):
1. `cd web && npm test && npm run lint && npm run build`
2. `cd api && .venv/Scripts/python -m pytest tests` (default markers: `cursor_real` deselected). Record skipped tests by name.
3. Stack up: `python api/tests/e2e/stack.py up` (the mount check must pass). Then Playwright.

Playwright order, one worker (`playwright.config.ts` sets `workers: 1`):
1. `desktop` project, Stage C specs that need no identity.
2. T-C7 (live reconnect), alone in its own run (TEAMS S-4).
3. T-C8 and T-C9 (audit identities), each in its own run with `E2E_DEV_USER` set to `e2e-requester` or `e2e-auditor` (TEAMS S-5).
4. `mobile` and `mobile-acceptance` projects.
5. Stage D browser specs (T-D10-01 to 03, TEAMS S-6).
6. `@stage-efk`, then `@stage-ghij`. These specs do not exist yet; see section 1.
7. Stack down (`stack.py down`, volumes kept).

DB-backed pytest: `docker compose -f docker-compose.yml -f docker-compose.test.yml -p <unique> run --rm tests`, one project at a time, with the stack down. A DB test that skips for lack of `TEST_OWNER_DATABASE_URL` is not a pass. Record it as skipped.

## 4. Acceptance record: Stage C and D

Status below is as recorded in TEAMS.md section 10 and the phase files. No run is recorded for any row on the current head. Each row gets its run log when first run.

| IDs | What | Recorded status |
|---|---|---|
| T-C10 (S-1) | Loading, empty, error states | Verified 4/4 |
| T-C17 (S-2) | Route guard | Merged (`bb4e827`); run not recorded |
| T-C4, T-C5 (S-3) | Live claim, diff page | Merged; run not recorded |
| T-C7 (S-4) | Live reconnect, alone | Merged; isolated run pending |
| T-C8, T-C9 (S-5) | Audit identities | Commit `526f5dd`; the evidence run failed T-C8 and T-C9; identity run pending |
| T-C13 | Screenshots, assistant review | Pending |
| T-C1 to T-C3, T-C6, T-C11, T-C12, T-C14 to T-C16, T-C18 | Rest of Stage C | No status recorded: first run needed |
| T-D10-01 to 03 (S-6) | Inventory, live refresh, selectors | Merged (`4db3fe4`); run pending |
| T-D2 to T-D12 (49 IDs) | Stage D backend and web | The `02d` D.11 record (484 passed, 12 skipped) is on an older main (`1990caf`). Re-run on `87a29b8` |
| DEF-1 | Refusal copy (medium) | Open |
| The 10 skipped e2e tests | Stabilization | Not run (TEAMS section 5) |
| S-7 | Independent QA verdict on the release candidate | No PASS on the current head |
| S-8 | Owner acceptance of Stage C and D | Pending (owner) |

Stage C and Stage D are not accepted. The testing lead does not mark any row PASS. A row becomes PASS only with a saved log and the owner's confirmation for S-8.

## 5. Start conditions

- Owner says go for each run. The queue is empty (no stack running) before any run starts.
- The Stage C and D rows need a current head (`87a29b8` or later). A run on an older head is recorded as older.
- DB-backed runs: the `tests` service is defined (`docker-compose.test.yml`, on main). The branch `agent/senior/sbe-test-setup` is an ancestor of main, so nothing is missing.

## 6. Reporting

- Report to the coordinator only: run, head SHA, exact results, log path, rows that changed. Keep it short.
- The testing lead never merges, never pushes, never fixes a failing test. A failing test goes back to the owning developer or seat.
- Commit only test code (`web/e2e/stages/**`) on the testing lead's own branch. Never commit run logs or `work/`. Commit trailer: `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
