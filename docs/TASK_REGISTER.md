# Central task register

Owner and only writer: Laptop 1 (Aarav). Laptop 2 reads this file and never edits it; its own progress goes to
[LAPTOP_2_HANDOVER.md](handoff/LAPTOP_2_HANDOVER.md). Work definitions stay in [TASKS.md](../TASKS.md), acceptance
cases in [TEST_PLAN.md](../.claude/tasks/TEST_PLAN.md), deferred tests in [TESTING_BACKLOG.md](TESTING_BACKLOG.md).

Product baseline for both laptops: `98e85f10560b23d0792b31a95289e1e641b4e86c`. It is a work-in-progress baseline and
is not accepted. No full regression has been run on it.

## Rules

- **Status:** `Ready`, `Active`, `Waiting` (dependency named), `Built` (writer finished, QA open), `Accepted`.
- **QA status:** `Open`, `Targeted PASS` (some cases checked on a working tree), `FAIL`, `PASS` (every case of the task,
  independently, on a committed revision). Only `PASS` allows `Accepted`. A skip, xfail or fixme is not a pass.
- **Effort** is agent working time for writing plus focused tests, excluding waiting, defect rounds and full suites.
  S = 3-5 min, M = 8-15 min, L = 20-35 min. These are planning figures from measured fixes and test runs in this
  project, not commitments. Measured suites: full API 8 min, full desktop browser about 8 min.
- One writer per path. A path that is not listed for a task is not authorized for it.

## Laptop 1 · branch `main`

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| C02 | C | 1 | P1 | C01, B06 | Neha / QA Ritu | `web/app/page.tsx`, `web/app/requests/**`, `web/app/api/events/**`, dashboard components, `web/lib/api/requests.ts`, live-event and diff helpers | Active | Targeted PASS (T-C4, C5, C7, C14, C15) | M | - |
| E04 (E.20) | E | 1 | P1 | E03, B05 | Tanvi / QA Aman's role | `api/app/routers/platform_api.py`, agent status and session web files, their tests | Active | Open | M | - |
| F04 (E.17, F.10) | F | 1 | P1 | F01 | Kabir / QA Zoya's role | `request_queue.py`, `mcp_server.py`, `workspace_feedback.py`, `validation.py`, `validation_api.py`, retry and feedback domain files | Active | Open | L | - |
| F05 (F.4) | F | 1 | P1 | F03, F04 files released | Karan / QA Zoya's role | `requests_db.py`, `local_promotion.py`, new conflict-check service, tests | Waiting: F04 files | Targeted PASS (F.11) | M | - |
| F06 (F.12) | F | 1 | P1 | F05, C02, F04 | Neha / QA Ritu | validation events, startup recovery, log excerpt, `web/lib/validation-*`, `ValidationProgress.tsx`, migration 0011 | Waiting: F04, F05, C02 | Open | L | - |
| D04 | D | 1 | P1 | D02, D03, C02 | Neha or Ananya / QA Ritu | `web/app/inventory/**`, `inventory_api.py`, `services/inventory.py` | Waiting: C02 | Open | M | - |
| E02 | E | 1 | P1 | E01, D04 | Priya / QA Zoya's role | MCP context and request flow files, after F04 releases them | Waiting: D04, F04 files | Targeted PASS (T-C15) | M | - |
| E03 | E | 1 | P1 | E02 | Kabir / QA Zoya's role | `workspace.py`, `workspace_binding.py`, tests | Waiting: E02 | Open | S | - |
| F02 (T-F13-01, 03, T-F7-04) | F | 1 | P1 | - | Omkar / QA Ritu | `test_validation_real_validator.py` and the three named tests | Active | FAIL 14:40 | M | - |
| C01, D01-D03, E01, F01, F03 | C-F | 1 | P1 | as in TASKS.md | QA lanes | read-only checks; fixes go to the listed writer | Built | Targeted PASS in part | M | - |
| C03, C04 | C | 1 | P1 | C02 | Sana, Meera's role / Ritu, Naina | visibility pages and tests; evidence | Waiting: C02 | Targeted PASS (T-C8, C9, C10) | M | - |
| D05 | D | 1 | P1 | D04, C04 | Meera's role / Naina | evidence only | Waiting: D04, C04 | Open | S | - |
| R, A, B verdicts | R-B | 1 | P2 | - | QA lanes | evidence only | Built | Targeted PASS in part | M | - |
| G01 | G | 1 | P1 | F05, I03 (Laptop 2) | Dev / QA Zoya's role | new `api/app/stage_g/**`, `api/tests/unit/test_stage_g_*` | Waiting: F05, I03 | Open | L | - |
| G02 | G | 1 | P1 | G01 | Kabir / QA Zoya's role | `api/app/stage_g/**` approval and policy, migrations 0012-0019 | Waiting: G01 | Open | L | - |
| G03 | G | 1 | P1 | G02 | Dev / QA Zoya's role | `api/app/stage_g/**` simulated apply, `request.completed` | Waiting: G02 | Open | L | - |
| G04 | G | 1 | P1 | G03, F06 | Isha / QA Ritu | `web/app/deployments/**`, plan and approval components | Waiting: G03, F06 | Open | L | - |
| H01, H02, H03 | H | 1 | P2 | G04, D05 | Ananya, Aditya, Dev / Ritu, QA | pilot services and tests, existing fixtures only | Waiting: G04, D05 | Open | L each | - |
| J01 | J | 1 | P2 | H01-H03 | Kabir / QA Zoya's role | `api/app/services/background_runs.py`, its tests | Waiting: H | Open | M | - |
| T-SI-19 (part of I02) | I | 1 | P2 | B06 | Rohan / QA Aman's role | `api/app/routers/events_api.py` | Ready | Open | S | - |
| INT-1 | - | 1 | P1 | first Laptop 2 handover | Aarav, Kavya, QA | integration on `main`, conflicts, migration order | Waiting: Laptop 2 | Open | M per handover | - |
| Z01-Z04 | Z | 1 | P1 | all accepted, PERF-01 | Aarav, Meera's role, Vikram, Naina | release evidence | Waiting: all | Open | L | - |

## Laptop 2 · branch `parallel-development`

Exact files, requirements and tests: [LAPTOP_2_DEVELOPMENT_PLAN.md](LAPTOP_2_DEVELOPMENT_PLAN.md).

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| L2-SETUP | - | 2 | P1 | branch pushed | Reliability | local files only | Waiting: branch push | Open | M plus downloads | - |
| K01 | K | 2 | P1 | C01, B02 (built) | Frontend, Backend / QA, Browser | K file set | Ready after setup | Open | M | - |
| I01 | I | 2 | P1 | R03 (built) | Reliability, Frontend / QA | I-runtime file set | Ready after setup | Open | L | - |
| I03 | I | 2 | P1, unblocks G01 | B02 (built) | Backend / QA | I-secrets file set | Ready after setup | Open | L | - |
| K02 | K | 2 | P1 | K01, D01 (built) | Frontend, Backend / QA, Browser | K file set | Waiting: K01 | Open | L | - |
| I02 | I | 2 | P1 | B02, B06 (built) | Database / QA | I-database file set, migrations 0020-0029 | Ready after I03 | Open | L | - |
| K03 | K | 2 | P2 | K02, I03 | Backend / QA | K file set | Waiting: K02, I03 | Open | L | - |
| K04 | K | 2 | P2 | K03 | Backend / QA | K file set | Waiting: K03 | Open | M | - |
| K05 | K | 2 | P2 | K04 | Frontend / QA, Browser | K file set | Waiting: K04 | Open | L | - |
| PERF-01 | Z | 2 | P2 | L2-SETUP | Reliability / QA | `tests/performance/**` | Waiting: K02 | Open | M | - |
| I04-PREP | I | 2 | P2 | I01, I02, I03 | Senior Developer / QA | `api/app/guardrails.py`, `docs/reviews/stage-i-local-review.md` | Waiting: I01-I03 | Open | M | - |
| J02 | J | 2 | P3 | K05, I02, H01-H03 (Laptop 1) | Backend, Database / QA | J file set | Waiting: Laptop 1 release note | Open | L | - |

I04 is signed only on Laptop 1, after F02 is accepted. T-SI-22 and T-SI-23 need genuine independent sign-off and are
never recorded by the team that built the work.

## Dependency order

```
Laptop 1:  C02 -> D04 -> E02 -> E03 ┐
           E04, F04 -> F05 -> F06 --┴-> C/D/E/F verdicts -> G01 -> G02 -> G03 -> G04 -> H -> J01 -> Z
Laptop 2:  setup -> K01 -> K02 ------------> K03 -> K04 -> K05 -> J02 (after H)
                 -> I03 (handed over first, G01 needs it) -> I02
                 -> I01 -> I04-PREP;  PERF-01 in any free lane
```
