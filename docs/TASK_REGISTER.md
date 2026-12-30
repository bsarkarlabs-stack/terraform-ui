# Central task register

Owner and only writer: Laptop 1 (Aarav). Laptop 2 reads this file and never edits it; its own progress goes to
[LAPTOP_2_HANDOVER.md](handoff/LAPTOP_2_HANDOVER.md). Work definitions stay in [TASKS.md](../TASKS.md), acceptance
cases in [TEST_PLAN.md](../.claude/tasks/TEST_PLAN.md), deferred tests in [TESTING_BACKLOG.md](TESTING_BACKLOG.md).

Product baseline for both laptops: `98e85f10560b23d0792b31a95289e1e641b4e86c`. It is a work-in-progress baseline and
is not accepted. No full regression has been run on it.

16:28: the user approved Laptop 2 setup and Wave 1. Push only `parallel-development`. Do not push `dev`, `staging`, `uat` or `main`.

## Rules

- **Status:** `Ready`, `Active`, `Waiting` (dependency named), `Built` (writer finished, QA open), `Accepted`.
- **QA status:** `Open`, `Targeted PASS` (some cases checked on a working tree), `FAIL`, `PASS` (every case of the task,
  independently, on a committed revision). Only `PASS` allows `Accepted`. A skip, xfail or fixme is not a pass.
- **Effort** is agent working time for writing plus focused tests, excluding waiting, defect rounds and full suites.
  S = 3-5 min, M = 8-15 min, L = 20-35 min. These are planning figures from measured fixes and test runs in this
  project, not commitments. Measured suites: full API 8 min, full desktop browser about 8 min.
- One writer per path. A path that is not listed for a task is not authorized for it.

- Laptop 2 gets a task only after the check in [DEPENDENCY_ANALYSIS.md](DEPENDENCY_ANALYSIS.md) (D-034). Contracts are listed there.
- `Accepted` is set on `dev` by Laptop 1 only. Promotion `dev` -> `staging` -> `uat` -> `main`: [RELEASE.md](runbooks/RELEASE.md).

## Laptop 1 · branch `dev`

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| FLAG-1 | - | 1 | P1 | - | Aarav / QA Ritu | `feature_flags.py`, `features_api.py`, `routers/extensions.py` and `db/extensions.py` (both go to Laptop 2 after PASS), `config.py`, `main.py`, `web/lib/features.ts` | Built | PASS Ritu on `f6f41ba` (26 + 3). Not C-F acceptance | S | f6f41ba |
| C02 | C | 1 | P1 | C01, B06 | Neha / QA Isha (web review), Ritu (browser) | `web/app/page.tsx`, `web/app/requests/**`, `web/app/api/events/**`, `LiveUpdates`, `RequestSubnav`, `StateBadge`, `DiffView`, `NewChangeForm`, `web/lib/api/requests.ts`, `request-view`, `live-events`, `diff`, `change-payload`, `change-reference` | Host gaps PASS 16:01 (Isha); 83 vitest confirmed 16:02; browser cases 5 and 6 wait for the `proj-modify` seed and a rebuilt stack | Host PASS. Not accepted | M | - |
| C02 harness | C | 1 | P1 | - | Priya / QA Ritu | `api/tests/e2e/simulated_agent.py`, e2e inventory fixture, seed loader only if needed | Built 15:24: `proj-modify` and `fail` in the fixture and agent; live seed and browser NOT RUN. Kavya 16:04: `simulatedAgent` sends no stdin, so `fail` exits 1. Isha helper task aborted 16:05; `support.ts` unchanged; not restarted | Writer run 21 + 140. Not independent | S | - |
| E04 (E.20) | E | 1 | P1 | E03, B05 | Tanvi / QA Aman's role | `platform_api.py`, `web/components/agent-*`, `web/lib/agent-*`, `web/app/agents/page.tsx`, `web/app/integrations/session-table.tsx`, `AgentStatusLabel` in `web/lib/api/types.ts`, `test_agent_session_list.py`, T-E20 browser spec, `store/postgres_requests.py`, `test_request_store.py`, tests | Built 15:22: Aman API/DB PASS reported 16:02, 20 tests; raw pytest output not in the transcript; browser after rebuild | API/DB reported PASS. Not accepted | M | - |
| F04 (E.17, F.10) | F | 1 | P1 | F01 | Kabir / QA Zoya's role | `request_queue.py`, `mcp_server.py`, `workspace_feedback.py`, `validation.py`, retry and feedback domain files. `validation_api.py` is with Arjun for the feedback schema only. 16:13: `workspace.py` added for the CRLF patch fix only; Kabir is the one writer. E03 stays closed until E02 | Kabir 16:25 writer: early check leaves a base `provider-block` to the full run; E.19 3 passed; focused 31 passed. Zoya independent QA assigned. Files not released | Writer run. Not independent |
| F05 (F.4) | F | 1 | P1 | F03, F04 files released | Karan / QA Zoya's role | `requests_db.py`, `local_promotion.py`, new conflict-check service, tests | Waiting: F04 files | Targeted PASS (F.11) | M | - |
| F06 (F.12) | F | 1 | P1 | F05, C02, F04 | Neha / QA Ritu | validation events, startup recovery, log excerpt, `web/lib/validation-*`, `ValidationProgress.tsx`, migration 0011 | Waiting: F04, F05, C02 | Open | L | - |
| D04 | D | 1 | P1 | D02, D03, C02 | Ananya / QA Ritu | `web/app/inventory/**`, `web/lib/api/inventory.ts`, `inventory_api.py`, `services/inventory.py`, `api/app/discovery/**` | Built 15:55; host independent PASS 15:58; API container result reported, raw output not seen; browser after rebuild | Host 37 vitest confirmed. Not accepted | M | - |
| E02 | E | 1 | P1 | E01, D04 | Priya / QA Zoya's role | MCP context and request flow files, after F04 releases them | Waiting: D04, F04 files | Targeted PASS (T-C15) | M | - |
| E03 | E | 1 | P1 | E02 | Kabir / QA Zoya's role | `workspace.py`, `workspace_binding.py`, tests | Waiting: E02 | Open | S | - |
| F02 (T-F13-01, 03, T-F7-04) | F | 1 | P1 | - | Omkar / QA Ritu | `test_validation_real_validator.py`, the three named tests, and now `validator/check.sh` and `validator/worker.sh` for the timeout defect | Ritu 16:24: neighbour assertion independent PASS, 1 passed. Real timeout cases passed 16:20. Dirty tree. Not accepted | Targeted independent PASS. Not accepted | M | - |
| C01, D01-D03, E01, F01, F03 | C-F | 1 | P1 | as in TASKS.md | QA lanes | read-only checks; fixes go to the listed writer | Built | Targeted PASS in part | M | - |
| C03, C04 | C | 1 | P1 | C02 | Sana, Meera's role / Ritu, Naina | `web/proxy.ts`, `web/next.config.ts`, `web/app/projects/**`, `settings/**`, `users/**`, and the three catalog form pages; tests; evidence | Host PASS 16:03: type page handles none and unavailable; 55 vitest confirmed; browser S-1 to S-5 after the stack rebuild | Host PASS. Not accepted | M | - |
| D05 | D | 1 | P1 | D04, C04 | Meera's role / Naina | evidence only | Waiting: D04, C04 | Open | S | - |
| R, A, B verdicts | R-B | 1 | P2 | - | QA lanes | evidence only | Built | Targeted PASS in part | M | - |
| I03-B | I | 1 | P1 | F04, I03-A (Laptop 2) | Priya / QA Zoya's role | live token rotation in `mcp_server.py`, `agent_session_auth.py`; flag `token_rotation` | Waiting: F04, I03-A | Open | M | - |
| I04 | I | 1 | P1 | I01-I03, F02, I04-PREP | Vikram / QA Zoya's role | sign-off evidence, `test_stage_i_signoff.py` | Waiting: Stage I | Open | M | - |
| G01 | G | 1 | P1 | F05, I03-A (Laptop 2) | Dev / QA Zoya's role | new `api/app/stage_g/**`, `api/tests/unit/test_stage_g_*` | Waiting: F05, I03-A | Open | L | - |
| G02 | G | 1 | P1 | G01 | Kabir / QA Zoya's role | `api/app/stage_g/**` approval and policy, migrations 0012-0019 | Waiting: G01 | Open | L | - |
| G03 | G | 1 | P1 | G02 | Dev / QA Zoya's role | `api/app/stage_g/**` simulated apply, `request.completed` | Waiting: G02 | Open | L | - |
| G04 | G | 1 | P1 | G03, F06 | Isha / QA Ritu | `web/app/deployments/**`, plan and approval components | Waiting: G03, F06 | Open | L | - |
| H01, H02, H03 | H | 1 | P2 | G04, D05 | Ananya, Aditya, Dev / Ritu, QA | pilot services and tests, existing fixtures only | Waiting: G04, D05 | Open | L each | - |
| J01 | J | 1 | P2 | H01-H03 | Kabir / QA Zoya's role | `api/app/services/background_runs.py`, its tests | Waiting: H | Open | M | - |
| T-SI-19 (part of I02) | I | 1 | P2 | B06 | Rohan / QA Aman's role | `api/app/routers/events_api.py`, `test_stage_i_event_hold.py` | Writer 16:04: real PostgreSQL hold-and-order test; writer reported 1 passed; raw pytest output not in the transcript. Aman independent QA aborted 16:05; not restarted | Writer run. Not independent |
| INT-1 | - | 1 | P1 | first Laptop 2 handover | Aarav, Kavya, QA | integration on `dev`, conflicts, migration order | Waiting: Laptop 2 | Open | M per handover | - |
| Z01-Z04 | Z | 1 | P1 | all accepted, PERF-01 | Aarav, Meera's role, Vikram, Naina | release evidence | Waiting: all | Open | L | - |

## Laptop 2 · branch `parallel-development`

Exact files, requirements and tests: [LAPTOP_2_DEVELOPMENT_PLAN.md](LAPTOP_2_DEVELOPMENT_PLAN.md).

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| L2-SETUP | - | 2 | P1 | `parallel-development` pushed | Reliability | local files only | Assigned 16:28 | Open | M plus downloads | - |
| K01 | K | 2 | P1 | C01, B02 built | Frontend / QA, Browser | K01 set | Assigned 16:28, Wave 1 | Open | M | - |
| I03-A | I | 2 | P1, first | B02 built | Backend / QA | I03-A set | Assigned 16:28, Wave 1, first | Open | L | - |
| I02-A | I | 2 | P1 | B02 built | Database / QA | I02-A set, migrations 0020-0029 | Assigned 16:28, Wave 1 | Open | M | - |
| I01-A | I | 2 | P1 | R03 built | Reliability / QA | I01-A set | Assigned 16:28, Wave 1 | Open | M | - |
| GRD-1 | I | 2 | P2 | - | Senior / QA | GRD-1 set | Assigned 16:28, Wave 1 | Open | S | - |
| K02 | K | 2 | P1 | K01, D01 built | Frontend, Backend / QA, Browser | K02 set | Wave 2: after K01 | Open | L | - |
| K03 | K | 2 | P2 | K02, I03-A | Backend / QA | K03 set, flag `connection_tests` | Wave 2: after K02, I03-A | Open | L | - |
| PERF-01 | Z | 2 | P2 | L2-SETUP | Reliability / QA | `tests/performance/**` | Wave 2: any free lane | Open | M | - |
| I02-B | I | 2 | P1 | F04, F05 (Laptop 1) | Database / QA | I02-B set | Wave 2: closed until F04, F05 are returned | Open | L | - |
| K04 | K | 2 | P2 | K03, C03 (Laptop 1) | Backend / QA | K04 set, flag `project_activation` | Wave 3: closed | Open | M | - |
| K05 | K | 2 | P2 | K04 | Frontend / QA, Browser | K05 set | Wave 3: closed | Open | L | - |
| I01-B | I | 2 | P1 | C02, C03 (Laptop 1) | Frontend / QA, Browser | I01-B set | Wave 3: closed | Open | M | - |
| I04-PREP | I | 2 | P2 | all I parts | Senior / QA | I04-PREP set | Wave 3: closed | Open | M | - |
| J02 | J | 2 | P3 | K05, I02, H01-H03 (Laptop 1) | Backend, Database / QA | J02 set, flags `oidc_sign_in`, `client_lifecycle` | Wave 3: closed | Open | L | - |

I04 is signed only on Laptop 1, after F02 is accepted. T-SI-22 and T-SI-23 need genuine independent sign-off and are
never recorded by the team that built the work.

## Dependency order

```
Laptop 1:  C02 -> D04 -> E02 -> E03 --+
           E04, F04 -> F05 -> F06 ----+-> C-F verdicts -> G01 -> G02 -> G03 -> G04 -> H -> J01 -> release gates
Laptop 2:  setup -> wave 1: I03-A (G01 needs it), K01, I02-A, I01-A, GRD-1
                 -> wave 2: K02 -> K03;  PERF-01;  I02-B after F04 and F05
                 -> wave 3: K04 -> K05;  I01-B after C03;  I04-PREP;  J02 after H
```
