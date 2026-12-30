# Current status

**Updated 2026-12-30 16:13 (Laptop 1).**

- Laptop 1 works on `dev`. Promotion: `dev` -> `staging` -> `uat` -> `main` (D-036). `origin/main` is still `9d6be53`.
- C-F baseline `98e85f1`: work in progress, not accepted, no full regression on it. C-F accepted: **0/19**.
- Work split after dependency analysis (D-034): `docs/DEPENDENCY_ANALYSIS.md`, `docs/TASK_REGISTER.md`. Tests: `docs/TESTING_BACKLOG.md`.
- Feature flags are built and off by default (D-035). FLAG-1 independent QA: **PASS** on `f6f41ba` (Ritu, 26 container + 3 web). Not C-F acceptance.
- 16:28: the user approved Laptop 2 setup and Wave 1, and authorized a push of `parallel-development` only. `dev`, `staging`, `uat` and `main` stay unpushed.
- Built, independent QA open: C02 host gaps PASS 16:01, 83 vitest confirmed. C03 host PASS 16:03, 55 vitest confirmed; browser S-1 to S-5 NOT RUN. E.20 API/DB PASS reported by Aman 16:02, 20 tests; raw pytest output not in the transcript; browser NOT RUN. C02 harness `proj-modify` and `fail` built 15:24; live seed and browser NOT RUN. Kavya 16:04: `simulatedAgent` sends no stdin, so `fail` exits 1.
- Active 16:25: Zoya F04 independent QA. Kabir 16:25: early-check writer fix; E.19 3 passed; focused 31 passed. F04 not accepted. Ritu 16:24 F02 neighbour independent PASS. F02 not accepted on the dirty tree. Kabir 16:18: CRLF patch now applies; E.19 still 3 failed. Zoya 16:12 F04 FAIL. F04 files held. Omkar F02 writer returned 16:08: timeout fix reported; neighbour string test still expects the old `timeout "$T"`. Isha harness helper aborted 16:05; `support.ts` unchanged; not restarted. Aman T-SI-19 QA aborted 16:05; no verdict; not restarted. Accepted remains **0/19**. D04: 37 vitest confirmed 15:58. API container result reported, not rechecked. Browser NOT RUN. D04 not accepted.
- Waiting, not launched: Naina next review about 16:33. Ritu browser and D04 API recheck after a free slot and a rebuilt stack. Karan F05 after F04 files are released. Neha F06 after F04, F05 and C02. Priya E02 after D04 and F04. Tanvi, Ananya and Arjun hold finished writer work. Nikhil and Vikram hold local platform and I04. Aditya and Dev wait on D04/C04 and G. Laptop 2 stays closed. Push is held.
- Ritu 14:40 on 10 rewritten tests: 46 passed, 6 xfailed. T1-05 and T1-07 PASS; F04 and the validator group FAIL because three tests do not prove their behaviour.
- Naina 15:03: the two-laptop plan is **ALIGNED** and safe to share once FLAG-1 is `PASS` and the user has confirmed the GitHub settings. FLAG-1 is now PASS. 16:06: the user said do not push. Laptop 2 stays closed.
- Naina 16:12: **NOT ALIGNED**. Checkpoint, not a timer. Findings: stale F02 ledger, stale headers, L2-SETUP still said branch push, `workspace.py` was outside the F04 file list. Restamped 16:13. Naina reread is the next check.
- Naina 15:24: **NOT ALIGNED**. Git, push hold, FLAG-1, C-F 0/19, writer-versus-QA labels, the abort holds and the open C03 defect matched. `status.md` and `docs/LEDGER_CF.md` were stale. Both restamped 15:26.
- Naina 15:51: **ALIGNED**. The 15:24 restamp is closed. Accepted stays **0/19**. This is not an acceptance of C-F.

## Earlier record, 14:27

Updated 2026-12-30 14:27. Committed on main: 9d6be53 (N04). origin/main = 9d6be53. Evidence: docs/EVIDENCE.md. Matrix: docs/TRACEABILITY.md.

Localhost `sbe-aarav-live` is up on 127.0.0.1:3000 and :8000 and still mounts `./work`. Acceptance stack `sbe-e2e` is up on 127.0.0.1:13000 and :18000 and now mounts `./work-e2e`. D-027: `aws_vpc` form on sbe-e2e is 200. Identity is `e2e-admin` (restored 14:04).

D-026: current release is desktop and laptop only. Mandatory browser acceptance is Playwright `--project=desktop` at 1280 px. Mobile projects stay optional and out of scope.

Cand5 freeze: TEMP `sbe-cand5-full` 12:24. Isolated full API suite 12:24–12:32: **2223 passed, 16 skipped, 7 deselected, 116 xfailed**, exit 0. Skipped and xfail are not a pass. Meera 13:06 classified the 116: REQ 18, OBS 5, STALE 10, HELD 83. Working tree: 17 markers removed (OBS 5, STALE 10, F.11, F.10-01); 99 xfails remain (REQ 16, HELD 83), count confirmed by Naina 14:22. Of the 17, 7 are independently checked on the working tree (Ritu 14:19: F.11, B.4 name, T-SI-10, T-SI-11, T-SI-17, E.22 ×2); 10 are unverified (T1-05, T1-07, F.2 ×3, F.13 ×3, F.7, F.10-01). REQ remaining: E.20 ×3, E.17 ×3, F.4 ×2, F.10-02..05 ×4, F.12 ×4.

Ritu 14:13 full `--project=desktop` on sbe-e2e as `e2e-admin`: **76 collected, 48 passed, 5 failed, 23 skipped**, exit 1 (13:31 was 41/12/23). **FAIL.** T-C8 x1 and T-C9 x3 failed on identity; they passed 13:59 and 14:03 in separate runs, which does not repair this run. T-C10 failed on API restart; not reproduced in 3 runs, likely laptop standby, not proven. Ritu 14:26, after two harness fixes: T-C10 **3 passed**; T-C15 e2e **2 passed** (simulated MCP client); targeted runs on the working tree, not acceptance. C03 open. Fixme and skips are not a pass. Naina 14:22: NOT ALIGNED. Accepted remains 0/19. Push not done.

The testing-only hold, the uncommitted state and the main-only rule recorded here ended at 14:36 (D-028, D-029, D-036).

## C-F status
See docs/LEDGER_CF.md (the only current record). `docs/verdicts.tsv` still holds earlier T-F02/F03/F05 FAIL rows until a frozen independent PASS is recorded.
