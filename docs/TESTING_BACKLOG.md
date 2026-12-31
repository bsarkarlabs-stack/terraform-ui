# Testing backlog

Owner and only writer: Laptop 1. Policy: D-030 and D-037 in [decisions.md](decisions.md). A deferred test is still mandatory. It
is not deleted, weakened or counted as a pass. A task can be VERIFIED on its required targeted tests and independent QA.
The phase milestone still cannot be formally accepted until deferred phase tests and the full regression have run.

## When each kind of test runs

| Test | When |
|---|---|
| Developer self-test and affected regression | After every code change |
| Independent QA of the changed behaviour | When the writer finishes the task |
| Security pack (below) | With every change that touches the area |
| Workflow integration tests | During the phase that owns the workflow |
| Full API suite and full desktop suite | At major integration milestones and before each promotion `dev` -> `staging`: C-F, Laptop 2 integration, G-H, release. Not required to mark one task VERIFIED |
| Workflow integration with accepted flags on and off | Before `staging` -> `uat` |
| Complete local Docker check | Before every handover. Laptop 2 has no Docker Desktop (17:36): development only there; Docker QA and the handover Docker check run on Laptop 1. Do not mark Docker PASS from Laptop 2. Handover stays Pending until that check. |
| Comprehensive security test | Stage I, and complete before `uat` -> `main` |
| Complete product E2E | Once, after all approved phases, before `uat` -> `main` |
| Performance, load and resource use | Before `uat` -> `main` |
| Mobile | Excluded (D-026) |

Unchanged tests are not repeated. A run is repeated only when its code, fixtures, image or environment changed, or when
it failed.

**Security pack, always kept:** access control, tenant isolation, audit protection, self-approval refusal, Cursor
session checks, workspace Git isolation, lock-file rule, validator isolation, stale promotion refusal.

## Effort

Agent time to run or build the test. Run-only figures marked * are measured. S = 3-5 min, M = 8-15 min, L = 20-35 min.

## Backlog

| Test ID | Purpose | Priority | Dependency | Execution phase | Execution trigger | Effort | Status | Reason for deferral |
|---|---|---|---|---|---|---|---|---|
| T1-05, T1-07 | Portal field and non-member rules | P1 | none | C verdict run | Commit of C-F | S | Targeted PASS (Ritu 14:40, 20 passed) | Repeats only on the final C-F commit |
| T-F2-01..03, T-F13-04 | Failed checks lead to correction, job folder removed | P1 | none | F verdict run | Commit of C-F | S | Targeted PASS with a simulated worker (Ritu 14:40) | Real validator proof is in the next row |
| T-F13-01, T-F13-03, T-F7-04 | Real proof: no network, real timeout, offline init from the mirror | P1 | validator image | Now | Case-completeness | M | F02 VERIFIED 17:57. Zoya T-F13-03 **3 passed** on `validation.py` `7472ABD4…`. Formal C–F acceptance still a milestone gate | Not deferred |
| T-F10-01, T-F04 | Cursor and dashboard get equal feedback | P1 | F04 code | F | Case-completeness | S | F04 re-QA open on `workspace.py` `5879C963…`. Formal C–F acceptance still a milestone gate | Not deferred |
| T-C4, T-C5, T-C9, T-C16 (API side) | Request flow and identity on the running stack | P1 | rebuilt `sbe-e2e` | C | Next stack rebuild with C02 and E04 | S | Queued | Would run on code that is changing now |
| Real validator cases (3) | Real offline validator, not simulated | P1 | validator image, F04 | F | F04 returned | S | F03 VERIFIED 18:00. Aman 17:37 app-real **1 passed**. Formal C–F acceptance still a milestone gate | Not deferred |
| T-E20-01, 02, 04 | Agent connected, busy, background labels | P1 | E04 code | E | Browser after rebuild | S | API/DB independent PASS: Aman 17:00, 20 passed. Browser NOT RUN. T-E20-04 fixme. E04 not VERIFIED | Browser needs rebuilt images |
| T-E17-01..03 | Correction loop on submit | P1 | F04 code | E/F | Independent QA | S | F04 re-QA open on current `workspace.py` hash. Formal C–F acceptance still a milestone gate | Not deferred |
| T-F10-02..05 | Retry limit, one run per stack, minimum interval | P1 | F04 code | F | Independent QA | S | F04 re-QA open on current hash. T-F10-03 rewritten under D-038. Formal C–F acceptance still a milestone gate | Not deferred |
| T-F4-01, 02 | Second open request on one stack is blocked | P1 | F05 code | F | Independent QA | S | F05 VERIFIED 18:16. Aman case map: every T-F05 and T-F4 clause independently PASS. Aarav rehash match. Formal C–F acceptance not given | Not deferred |
| T-F12-01 (2 cases), 02, 03 | Validation events, restart recovery, safe log excerpt | P1 | F06 code, migration 0012 | F | F06 writer returns | S | Queued | Behaviour does not exist. 0011 is `0011_approval_session_bind` |
| T-E agent view specs (5 fixme) | Agent page in the browser | P1 | E04, F06 | E | E04 and F06 in a rebuilt stack | S | Deferred | Needs the new API fields |
| Stage E Cursor specs | Cursor workflow in the browser | P1 | E02, E03 | E | E03 returned | M | Deferred | Workflow is not complete |
| Stage F validation specs (12 fixme) | Validation progress and retry in the browser | P1 | F06 | F | F06 returned | M | Deferred | Screen is not complete |
| GAP-2 mock-server leg | Validation feedback on the real page | P1 | mock server | F | F06 browser run | S | Deferred | Needs its own server setup |
| T-D02 including eligible-import success | S4 classification, allow and deny | P1 | none | D | D verdict run | S | Queued | Runs with the D verdicts |
| T-C02, T-C03, T-C04, T-D04, T-D05, T-E01..E04, T-F01..F06 | Task verdicts on a commit SHA or matching file hashes (D-037) | P1 | matching code | C-F | Task returned; independent QA on SHA or hashes | L | C01, D02, F01, F03 and F05 QA PASS, VERIFIED withdrawn 2026-12-31 (see docs/CHECKPOINT.md). F02 restored under D-042. F04 re-QA open. C–F VERIFIED **1/19** (F02). Formal acceptance **0/19** | A dirty tree does not defer the task verdict. Full suites stay at the milestone |
| Full API suite | Regression | P1 | C-F code complete | Milestone 1 | C-F complete | 8 min* | Deferred | Milestone test |
| Full desktop suite, separate admin, requester and auditor legs | Regression | P1 | C-F code complete, rebuilt stack | Milestone 1 | C-F complete | 8 min* plus two short legs | Deferred | Milestone test |
| T-K04, T-K05, T-K09 (stage K numbering), T-K01..T-K05 | Onboarding and mapping | P1 | K code | K | Laptop 2 task returned | M | Deferred to Laptop 2 | Behaviour does not exist |
| T-SI-15, T-SI-18, T-I01 | Browser security header, Python lock, runtime user | P1 | I01 code | I | Laptop 2 task returned | M | Deferred to Laptop 2 | Behaviour does not exist |
| T-SI-12, 13, 14, 21; T-I03 | Write-only secrets, leak scan, token rotation | P1 | I03-A; T-I03 also I03-B | I | Laptop 2 task returned; T-I03 after Laptop 1 wires rotation | M | Deferred to Laptop 2 | Behaviour does not exist |
| T-SI-01..08, T-I02 | Two-process safety, database roles, TLS, restore | P1 | I02 code | I | Laptop 2 task returned | L | Deferred to Laptop 2 | Behaviour does not exist |
| T-SI-19 | Events held by a long transaction | P2 | event code | I | Laptop 1 change returned | S | VERIFIED Aman 16:45, 1 passed, hashes `EF73B89C…` / `9A856A6C…` | Not deferred. Not formal C-F acceptance |
| T-SI-20 | No unapproved component | P2 | GRD-1 (wave 1) | I | Laptop 2 task returned | S | Deferred to Laptop 2 | Behaviour does not exist |
| T-I04, comprehensive security test | Whole-platform security review | P1 | I01-I03, F02 | I | I integrated into `dev` | L | Deferred | Needs all of Stage I |
| G cases (41) and `request.completed` | Plan, approval, simulated apply | P1 | G code | G | Matching G task returned | L | Deferred | Phase not started. T5-01 must be rewritten to D-012 before use |
| T-G01..T-G04, T-H01..T-H03, H-IMP (4) | Deployment controls and pilots | P1 | G, D05 | G, H | Task returned | L | Deferred | Phase not started |
| T-J6-01, 02, T-J01 | Background executor | P2 | H, J01 | J | J01 returned | S | Deferred | Phase not started |
| Other J cases (13), T-J02 | Second client, simulated sign-in, offboarding | P2 | K05, H, J02 | J | J02 returned | M | Deferred to Laptop 2 | Phase not started |
| Full regression after integration | Laptop 2 work together with `dev` | P1 | Laptop 2 handover | Integration | Next promotion to `staging` | 16 min* | Deferred | Milestone test |
| PERF-1 page and API response time | Speed at normal use | P1 | PERF-01 scripts | Release | All phases integrated | M | Deferred | Results on unfinished code would not hold |
| PERF-2 load | Concurrent requests, claims, live updates | P1 | PERF-01 scripts | Release | All phases integrated | M | Deferred | Same |
| PERF-3 resource use | Memory, CPU, connections, growth over time | P1 | PERF-01 scripts | Release | All phases integrated | M | Deferred | Same |
| T-Z01, T-Z02 with complete product E2E | Release verdict | P1 | every phase accepted | Release | All phases accepted | L | Deferred | Final test |
| T-Z03, T-Z04 | Publication and fresh-checkout test | P1 | T-Z02, repository settings seen | Release | T-Z02 PASS | L | Deferred | Final step |
| Feature flags | Off by default, refused when unknown or not accepted | P1 | none | Now | FLAG-1 QA | S | Independent PASS: Ritu on `f6f41ba`, 26 container + 3 web. Not C-F acceptance | Not deferred |
| Flagged features, on and off | Nothing leaks when off, everything works when on | P1 | matching feature | With each feature | Feature returned, and `staging` -> `uat` | S each | Deferred | Features not built |
| T-C15 on the running stack | Simulated Cursor round trip | P1 | rebuilt `sbe-e2e` | C | C-F milestone | S | Targeted PASS 14:26 | Repeats on the C-F commit |
| B.4 tool name, F.11, T-SI-10, T-SI-11, T-SI-17 | Tool name, moved base, audit protection, lock file | P1 | none | C-F verdicts | C-F milestone | S | Targeted PASS 14:19 | Repeats on the C-F commit |
| `users.status` user-update route (1 skip, `test_m6_4`) | App user-update path keeps working | P1 | a runtime user-update route | B or K | B02 verdict: add the route test or delete the placeholder (owner decision) | S | Deferred, skipped today | No runtime route exists; `test_m6_3` now runs the 0007 status grant (B01) |
| Windows path case (1 skip) | Mount comparison on Windows | P2 | Windows host run | R | R03 verdict | S | Deferred, skipped in the container | Needs a Windows host |
| T-SI-22, T-SI-23 | Independent security sign-off | P1 | genuine reviewer | External | A real sign-off exists | - | External | Cannot be self-signed |
| T-E-REAL-01..03, E11-1..4 | Real Cursor IDE run | P1 | real Cursor setup | External | Setup available | - | External | Only simulated Cursor here |
| F5-3, real discovery, T5-10, T-SEC-G2, T-SI-09, real sign-in | Real AWS, GitHub and identity provider | P1 | authorized access | External | Access approved | - | External | No live service in this assignment |

When a row passes, change its status to `PASS <short SHA>` and keep the row.
