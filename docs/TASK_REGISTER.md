# Central task register

Owner and only writer: Laptop 1 (Aarav). Laptop 2 reads this file and never edits it; its own progress goes to
[LAPTOP_2_HANDOVER.md](handoff/LAPTOP_2_HANDOVER.md). Work definitions stay in [TASKS.md](../TASKS.md), acceptance
cases in [TEST_PLAN.md](../.claude/tasks/TEST_PLAN.md), deferred tests in [TESTING_BACKLOG.md](TESTING_BACKLOG.md).

Product baseline for both laptops: `98e85f10560b23d0792b31a95289e1e641b4e86c`. It is a work-in-progress baseline and
is not accepted. No full regression has been run on it.

16:28: the user approved Laptop 2 setup and Wave 1. 20:39: the user ordered logical `dev` commits and a push to `origin/dev`. First `origin/dev` is `84f600e`; current `origin/dev` is `eef5a5b`. Do not push `staging`, `uat` or `main`.

## Rules

- **Status:** `Ready`, `Active`, `Waiting` (dependency named), `Built` (writer finished, QA open), `VERIFIED` (D-037: independent QA PASS on an identifiable revision), `Accepted` (formal milestone only).
- **QA status:** `Open`, `Targeted PASS` (some cases checked), `FAIL`, `PASS` (every required case of the task, independently, on a commit SHA or on recorded file hashes). `PASS` allows `VERIFIED`. Formal `Accepted` waits for the milestone gate. A skip, xfail or fixme is not a pass.
- **Effort** is agent working time for writing plus focused tests, excluding waiting, defect rounds and full suites.
  S = 3-5 min, M = 8-15 min, L = 20-35 min. These are planning figures from measured fixes and test runs in this
  project, not commitments. Measured suites: full API 8 min, full desktop browser about 8 min.
- One writer per path. A path that is not listed for a task is not authorized for it.

- Laptop 2 gets a task only after the check in [DEPENDENCY_ANALYSIS.md](DEPENDENCY_ANALYSIS.md) (D-034). Contracts are listed there.
- `VERIFIED` and formal `Accepted` are set on `dev` by Laptop 1 only. Promotion `dev` -> `staging` -> `uat` -> `main`: [RELEASE.md](runbooks/RELEASE.md).

## Laptop 1 · branch `dev`

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| FLAG-1 | - | 1 | P1 | - | Aarav / QA Ritu | `feature_flags.py`, `features_api.py`, `routers/extensions.py` and `db/extensions.py` (both go to Laptop 2 after PASS), `config.py`, `main.py`, `web/lib/features.ts` | Built | PASS Ritu on `f6f41ba` (26 + 3). Not C-F acceptance | S | f6f41ba |
| C02 | C | 1 | P1 | C01, B06 | Neha / QA Isha (web review), Ritu (browser) | `web/app/page.tsx`, `web/app/requests/**`, `web/app/api/events/**`, `LiveUpdates`, `RequestSubnav`, `StateBadge`, `DiffView`, `NewChangeForm`, `web/lib/api/requests.ts`, `request-view`, `live-events`, `diff`, `change-payload`, `change-reference` | Host gaps PASS 16:01. 19:46 T-C02 desktop **3 passed, 3 failed**. Zoya file-mode independent PASS on `workspace.py` `5879C963…`. Kabir marker-path writer: submit-diff CodeReady. Independent T-C02 retest open | Browser FAIL. Not VERIFIED | M | 84f600e |
| C02 harness | C | 1 | P1 | - | Isha / QA Ritu | `web/e2e/acceptance/support.ts` and `web/acceptance-support.test.ts` | Built 16:46: Isha writer. `fail` now sends one newline. Host vitest writer **2 passed**. Hashes `17675E7D…` / `8CC1EFE2…`. Ritu 18:40 independent host QA **PASS**: **2 passed**, hashes `17675E7D…` / `8CC1EFE2…`. Live fail and browser NOT RUN | Independent helper PASS. Browser NOT RUN | S | hashes |
| E04 (E.20) | E | 1 | P1 | E03, B05 | Tanvi / QA Aman | `platform_api.py`, `web/components/agent-*`, `web/lib/agent-*`, `web/app/agents/page.tsx`, `web/app/integrations/session-table.tsx`, `AgentStatusLabel` in `web/lib/api/types.ts`, `test_agent_session_list.py`, T-E20 browser spec, `store/postgres_requests.py`, `test_request_store.py`, tests | Aman 17:00 independent API/DB **20 passed in 32.24s**, hashes match. Tanvi 18:16 spec corrected. Meera 18:39 spec review **PASS** on `2F1C9684…`. T-E20-04 stays fixme. Browser after rebuild | API/DB independent PASS. Not VERIFIED | M | - |
| F04 (E.17, F.10) | F | 1 | P1 | F01 | Kabir / QA Meera | `request_queue.py`, `mcp_server.py`, `workspace_feedback.py`, `validation.py`, retry and feedback domain files. `validation_api.py` is with Arjun for the feedback schema only. 16:13: `workspace.py` added for the CRLF patch fix only; Kabir is the one writer. E03 stays closed until E02 | Meera 17:12 PASS on `workspace.py` `AC8F6A99…`. Hash now `5879C963…`. Meera re-QA running. 2026-12-31 desk check (Meera, no container): 13 of 14 recorded files match; `workspace.py` moved AC8F6A99 → 5879C963 (in F04 scope, CRLF fix). Six F04 files have no PASS baseline. Gaps: no assertion for "no platform-generated HCL fixes" (Kabir to add); browser F10-1/F10-2 are `fixme`. Container run waits for a test slot | Re-QA open (OPEN verdict). Not VERIFIED on current hash | M | hashes |
| F05 (F.4) | F | 1 | P1 | F03, F04 | Karan / QA Zoya | `requests_db.py`, `local_promotion.py`, new conflict-check service, tests | Aman 18:15 case map: every T-F05 and T-F4 clause independently PASS. Aarav 18:16 rehash match. F03 VERIFIED. F04 re-QA is open on the moved `workspace.py` hash | QA PASS 18:16 (VERIFIED withheld: dependency F04 not VERIFIED, D-037). Formal C–F acceptance not given | M | hashes |
| F06 (F.12) | F | 1 | P1 | F05, C02 | Neha / QA Ritu | validation events, startup recovery, log excerpt, `web/lib/validation-*`, `ValidationProgress.tsx`, migration **0012** (0011 is now `0011_approval_session_bind`) | F05 VERIFIED 18:16. Neha 18:15 prep only. Implementation waiting: C02. Next free Laptop 1 migration is 0012 | Open | L | - |
| D04 | D | 1 | P1 | D02, D03, C02 | Ananya / QA Aman, Ritu | `web/app/inventory/**`, `web/lib/api/inventory.ts`, `inventory_api.py`, `web/proxy.ts` for the foreign-item 404, new T-D04 Playwright spec under `web/e2e/acceptance/`, and `api/tests/e2e/inventory_fixture.sql` for the shared security-group fixture only. `services/inventory.py` stays with Aditya | Host 37 vitest 15:58. Aman 17:59 **31 passed** on old hash. Current `inventory.py` `6CEFFA5C…`. 19:52 T-D04 **2 passed, 4 failed**. Ananya 19:25 aborted; user 20:39 restarted Ananya. Writer edits in progress. 2026-12-31 on `878205d` (stack rebuilt, migrate fixed in `47912fd`): PM targeted T-D04 desktop run **6 passed** (the 19:52 FAIL predates `78926c7`). Independent re-QA open | Targeted PASS (PM run). Not VERIFIED | M | 878205d |
| E02 | E | 1 | P1 | E01, D04 | Priya / QA Zoya's role | MCP context and request flow files, after F04 releases them | Waiting: D04 VERIFIED. F04 files released | Targeted PASS (T-C15) | M | - |
| E03 | E | 1 | P1 | E02 | Kabir / QA Zoya's role | `workspace.py`, `workspace_binding.py`, tests | Waiting: E02 | Open | S | - |
| F02 (T-F13-01, 03, T-F7-04) | F | 1 | P1 | - | Omkar / QA Ritu, Zoya | `test_validation_real_validator.py`, the three named tests, and now `validator/check.sh` and `validator/worker.sh` for the timeout defect | Zoya 17:56 real API T-F13-03 **3 passed**, hashes match. Ritu 17:14 **31 passed**. Sandbox hashes match 16:20 | QA PASS 17:57 (VERIFIED withheld: TASKS index lists dependency E04 not VERIFIED, D-037). Formal C–F acceptance not given | M | hashes |
| D01 | D | 1 | P1 | C01, B02 | Aditya / QA Aman | `api/app/discovery/**`, live `collect_aws` in `services/inventory.py` | Prior independent PASS on old `inventory.py` `4A4896BB…`. Current hash `6CEFFA5C…`. Aman 19:29 aborted; user 20:39 restarted Aman for current-hash D01. C01 VERIFIED 19:59. Aditya 20:39 writer: `interface.py` `38D19A92…` missing-role before region | 2026-12-31 Aman independent QA on `878205d`: `test_aws_discovery.py`, `test_discovery_config.py`, `test_terraform_discovery.py` **167 passed**, 0 skipped, exit 0; `-k T_D01` 12 passed. The `inventory.py` "hash change" is CRLF only, content identical. No T-D01 case exists in `tests/db`. QA PASS on this evidence. VERIFIED withheld: dependency B02 has no status row (D-037). | QA PASS (Aman, 878205d), VERIFIED withheld | M | 878205d |
| F01 | F | 1 | P1 | E04 | Karan / QA Zoya | pre-init static checks, lock-file rule, tests | Zoya 17:10 independent **81 + 5 passed**, hashes match. T-F01 cases PASS | QA PASS 17:10 (VERIFIED withheld: dependency E04 not VERIFIED, D-037; Naina NOT ALIGNED 2026-12-31). Formal C–F acceptance not given | M | hashes |
| F03 | F | 1 | P1 | F01, F02 | Karan / QA Zoya | five-phase validation, F.2 rewrite, real benign/bad | Zoya 17:59 case map: every T-F03 clause independently PASS. Aman 17:17 **39 + 2**. Aman 17:37 app-real **1 passed**. Hashes match | QA PASS 18:00 (VERIFIED withheld: depends on F01 and F02, which are QA PASS only). Formal C–F acceptance not given | M | hashes |
| E01 | E | 1 | P1 | D02, B05 | Priya / QA Zoya | MCP registration, tools, session credential | Aman 17:20 independent **164 passed, 7 deselected**. Hashes match. D02 QA PASS 19:14 (VERIFIED withheld). 18-file rehash still open | Targeted independent PASS. Not VERIFIED | M | hashes |
| C01, D02, D03 | C-F | 1 | P1 | as in TASKS.md | QA lanes | read-only checks; fixes go to the listed writer | C01 QA PASS 19:59 (VERIFIED withheld: dependencies B03 and A02 have no status row; retry-only close noted by Naina V7). Aman independent T-C01 PASS, hashes match. D02 QA PASS 19:14 (VERIFIED withheld: dependency D01 not VERIFIED, D-037). Zoya independent **70 passed**, hashes `6CEFFA5C…` / `24E09002…`. D03 unsigned. | C01 and D02 QA PASS, VERIFIED withheld for dependency records. D03 open | M | hashes |
| 0011 approval bind | G | 1 | P1 | 0010 | Arjun / QA Aman | `api/migrations/versions/0011_approval_session_bind.py`, `api/tests/db/test_lifecycle_records.py` | Writer 29 passed. Independent QA (Aman, 2026-12-31, `de676bd`): `test_lifecycle_records.py` 20 passed and DB-backed `test_schema_matches_migrations.py` passed, together **22 passed, 0 skipped**, two runs, exit 0. Alembic one head `0021_merge_bind_stack_deps`. Fresh-database upgrade (Naina V6) still open. VERIFIED withheld: dependency `0010` has no status row | QA PASS, VERIFIED withheld | M | de676bd |
| C03, C04 | C | 1 | P1 | C02 | Sana, Meera's role / Ritu, Naina | `web/proxy.ts`, `web/next.config.ts`, `web/app/projects/**`, `settings/**`, `users/**`, and the three catalog form pages; tests; evidence | Host PASS 16:03. Independent Ritu C03 desktop running 20:55. Ananya currently holds `web/proxy.ts` for D04 404 | Host PASS. Not VERIFIED | M | - |
| D05 | D | 1 | P1 | D04, C04 | Meera's role / Naina | evidence only | Waiting: D04, C04 | Open | S | - |
| R, A, B verdicts | R-B | 1 | P2 | - | QA lanes | evidence only | Built | Targeted PASS in part | M | - |
| I03-B | I | 1 | P1 | F04, I03-A (Laptop 2) | Priya / QA Zoya's role | live token rotation in `mcp_server.py`, `agent_session_auth.py`; flag `token_rotation` | F04 re-QA open. I03-A merged onto `dev` as INT-1 `269aad0`. I03-B stays closed until INT-1 QA and F04 re-QA | Open | M | - |
| I04 | I | 1 | P1 | I01-I03, F02, I04-PREP | Vikram / QA Zoya's role | sign-off evidence, `test_stage_i_signoff.py` | Waiting: Stage I | Open | M | - |
| G01 | G | 1 | P1 | F05, I03-A (Laptop 2) | Dev / QA Zoya's role | new `api/app/stage_g/**`, `api/tests/unit/test_stage_g_*` | G01 QA PASS on `d4753f4` (Zoya, independent, committed revision: 45 passed, 8 clauses, ruff and mypy clean). VERIFIED withheld: F05 is QA PASS only (F04 dependency open) and I03-A runtime QA is open (INT-1). G02 stays gated until G01 is VERIFIED. | QA PASS, VERIFIED withheld | L | d4753f4 |
| G02 | G | 1 | P1 | G01 | Kabir / QA Zoya's role | `api/app/stage_g/**` approval and policy, migrations 0013-0019 (0012 reserved for F06) | Waiting: G01 | Open | L | - |
| G03 | G | 1 | P1 | G02 | Dev / QA Zoya's role | `api/app/stage_g/**` simulated apply, `request.completed` | Waiting: G02 | Open | L | - |
| G04 | G | 1 | P1 | G03, F06 | Isha / QA Ritu | `web/app/deployments/**`, plan and approval components | Waiting: G03, F06 | Open | L | - |
| H01, H02, H03 | H | 1 | P2 | G04, D05 | Ananya, Aditya, Dev / Ritu, QA | pilot services and tests, existing fixtures only | Waiting: G04, D05 | Open | L each | - |
| J01 | J | 1 | P2 | H01-H03 | Kabir / QA Zoya's role | `api/app/services/background_runs.py`, its tests | Waiting: H | Open | M | - |
| T-SI-19 (part of I02) | I | 1 | P2 | B06 | Rohan / QA Aman | `api/app/routers/events_api.py`, `test_stage_i_event_hold.py` | VERIFIED 16:45: Aman independent container rerun **1 passed in 12.10s**, exit 0. Hashes unchanged: `events_api.py` `EF73B89C…`, test `9A856A6C…`. Not formal C-F acceptance | PASS Aman 16:45 | S | hashes |
| INT-1 | - | 1 | P1 | first Laptop 2 handover | Aarav, Kavya, QA | integration on `dev`, conflicts, migration order | Merged `ea595a7` as `269aad0`. No file overlap. Empty join `0021` makes one Alembic head. Zoya static QA 2026-12-31 on 878205d: PASS on 5 static checks (merge loses no work, one Alembic head, flags OFF, no new secrets, Laptop 2 worktree untouched). Runtime checks still open: `alembic upgrade head` on fresh PostgreSQL 16, flag 404s, pytest, performance scripts, independent isolation check. Laptop 2 worktree not touched. Return to `parallel-development` waits QA | Built. QA open | M per handover | eef5a5b |
| Z01-Z04 | Z | 1 | P1 | all accepted, PERF-01 | Aarav, Meera's role, Vikram, Naina | release evidence | Waiting: all | Open | L | - |

## Laptop 2 · branch `parallel-development`

Exact files, requirements and tests: [LAPTOP_2_DEVELOPMENT_PLAN.md](LAPTOP_2_DEVELOPMENT_PLAN.md).

| Task ID | Phase | Laptop | Priority | Dependency | Assigned Team | Authorized Files | Status | QA Status | Effort | Commit SHA |
|---|---|---|---|---|---|---|---|---|---|---|
| L2-SETUP | - | 2 | P1 | `parallel-development` pushed | Reliability | local files only | Laptop 2 reported setup without Docker. Setup commit `6c9f67b`. Remote tip now `ea595a7`. Docker QA stays on Laptop 1 | Open. Docker NOT RUN on Laptop 2 | M plus downloads | 6c9f67b |
| K01 | K | 2 | P1 | C01, B02 built | Frontend / QA, Browser | K01 set | Laptop 2 pushed K01 at `13f0266`. Host checks reported. Laptop 1 QA not started | Open. Browser/Docker NOT RUN | M | 13f0266 |
| I03-A | I | 2 | P1, first | B02 built | Backend / QA | I03-A set | Laptop 2 pushed I03-A at `f740fd9`. Laptop 1 QA not started. INT-1: no dirty-file overlap | Open. Docker/QA NOT RUN on Laptop 1 | L | f740fd9 |
| I02-A | I | 2 | P1 | B02 built | Database / QA | I02-A set, migrations 0020-0029 | Laptop 2 pushed I02-A at `de108f2`. Laptop 1 QA not started | Open. Docker/QA NOT RUN on Laptop 1 | M | de108f2 |
| I01-A | I | 2 | P1 | R03 built | Reliability / QA | I01-A set | Laptop 2 pushed I01-A at `1e291aa`. Laptop 1 QA not started | Open. Docker/QA NOT RUN on Laptop 1 | M | 1e291aa |
| GRD-1 | I | 2 | P2 | - | Senior / QA | GRD-1 set | Laptop 2 pushed GRD-1 at `4d391f6`. Laptop 1 QA not started | Open. Docker/QA NOT RUN on Laptop 1 | S | 4d391f6 |
| K02 | K | 2 | P1 | K01, D01 built | Frontend, Backend / QA, Browser | K02 set | Laptop 2 pushed K02 gap close at `f98cb74`; handover SHA `ea595a7`. Form and POST `/stacks` refuse a cycle on `depends_on`. Migration `0020_stack_dependencies` revises `0010`. Host checks reported. Laptop 1 QA not started | Open. Browser/Docker/DB NOT RUN | L | f98cb74 |
| K03 | K | 2 | P2 | K02, I03-A | Backend / QA | K03 set, flag `connection_tests` | Laptop 2 pushed K03 at `bc69099`. Flag stays off. Laptop 1 QA not started | Open. Docker/QA NOT RUN on Laptop 1 | L | bc69099 |
| PERF-01 | Z | 2 | P2 | L2-SETUP | Reliability / QA | `tests/performance/**` | Laptop 2 pushed PERF-01 at `19187e2`. Laptop 1 QA not started | Open. Docker/QA NOT RUN on Laptop 1 | M | 19187e2 |
| I02-B | I | 2 | P1 | F04, F05 (Laptop 1) | Database / QA | I02-B set | F04 and F05 VERIFIED on dirty `dev`, but `request_queue.py` and `requests_db.py` are not returned to `parallel-development`. I02-B stays closed until INT-1 returns those files | Waiting: F04/F05 code return | L | - |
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
