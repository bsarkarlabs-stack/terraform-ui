# Current status

**Updated 2026-12-30 19:59 (Laptop 1).**

- Laptop 1 works on `dev`. Promotion: `dev` -> `staging` -> `uat` -> `main` (D-036). `origin/main` is still `9d6be53`.
- D-037 is in force: a task is VERIFIED after targeted tests and independent QA on an identifiable revision. Formal C–F acceptance stays a milestone gate.
- C-F baseline `98e85f1`: work in progress. C–F VERIFIED: **7/19** (C01 Aman 19:59; F01 Zoya 17:10; F04 Meera 17:12; F02 Zoya 17:56; F03 Zoya 17:59; F05 Aman 18:15; D02 Zoya 19:14). Formal C–F acceptance: **0/19**. No full regression on this baseline.
- 19:59: Aman independent T-C01 **PASS**, hashes matched, C01 **VERIFIED**. 19:24: user approved RAM floor **200 MB** and parallel fixes. T-C02 desktop **3 passed, 3 failed**; Kabir assigned. T-D04 desktop **2 passed, 4 failed**. Ananya 19:25 aborted; not restarted. T-C17 **2 passed**. T-C10 states **3 passed**. T-C8 **1 passed**. T-C9 **3 passed**. T-D10-01 **2 passed**. T-D10-02 **FAIL**: expected `NotConfigured`, got `cross_scope`. Aditya assigned. Kabir writer changed `workspace.py` hash `AC8F6A99…` → `5879C963…`; F04 re-QA required on the new hash. Formal **0/19**.
- T-SI-19 VERIFIED 16:45: Aman independent **1 passed in 12.10s**, hashes matched. Not a C–F task.
- Work split after dependency analysis (D-034): `docs/DEPENDENCY_ANALYSIS.md`, `docs/TASK_REGISTER.md`. Tests: `docs/TESTING_BACKLOG.md`.
- Feature flags are built and off by default (D-035). FLAG-1 independent QA: **PASS** on `f6f41ba` (Ritu, 26 container + 3 web). Not C-F acceptance.
- 16:28: the user approved Laptop 2 setup and Wave 1, and authorized a push of `parallel-development` only. `dev`, `staging`, `uat` and `main` stay unpushed.
- Built, independent QA open: C02 host gaps PASS 16:01, 83 vitest confirmed. C03 host PASS 16:03, 55 vitest confirmed; browser S-1 to S-5 NOT RUN. D04 API Aman 17:59 **31 passed in 23.03s** on old `inventory.py` `4A4896BB…`; hash now `6CEFFA5C…`; API rerun required; Ritu 18:55 spec review **PASS**; browser NOT RUN; D04 not VERIFIED. E.20 API/DB independent PASS 17:00: Aman **20 passed in 32.24s**, hashes match; browser NOT RUN. C02 harness `proj-modify` seeded 18:39. Isha 16:46: `fail` now sends stdin. Ritu 18:40 independent helper QA **PASS**, **2 passed**. Browser NOT RUN.
- Active 19:12: user asked for accelerated execution. F01–F05 VERIFIED. C–F VERIFIED **5/19**. Formal acceptance **0/19**. Aditya 19:10 D02 writer product repair: `NotConfigured` is not an observation refresh. Hashes `inventory.py` `6CEFFA5C…`, `test_import_eligibility.py` `24E09002…`. Writer tests passed. Zoya independent T-D02 retest running. Writer PASS is not VERIFIED. D01 and D04 API hashes moved with `inventory.py`; those earlier PASSes must be rerun. `inventory.py` writer is Aditya until Zoya returns; Ananya does not write that file. Aman T-C01 queued until Zoya container stops. Aarav host C01 contract **3 passed**; not independent. 0011 independent QA still open. Rebuild held. Free RAM about 1142 MB. Dirty tree **112** files. `origin/parallel-development` = `ea595a7`. Last ALIGNED 18:43. Naina 19:09 **NOT ALIGNED**; restamp 19:12. Naina 19:12 reread aborted; not restarted. F06 waits C02; migration **0012**. Laptop 2 worktree not interrupted. `dev` not pushed.
- Naina 19:09: **NOT ALIGNED**. Checkpoint, not a timer. Last ALIGNED 18:43. Findings relayed unchanged below. Restamp 19:12. Naina 19:12 reread aborted before a verdict; not restarted. Aborted is not ALIGNED. Zoya T-D02 independent retest still running. This is not C–F acceptance.
- Naina 18:43 reread: **ALIGNED**. Checkpoint, not a timer. Five 18:42 findings closed. 0011 independent QA still open. C–F VERIFIED **5/19**. Formal acceptance **0/19**. This is not C–F acceptance.
- Naina 18:42 reread: **NOT ALIGNED**. Five 18:40 record findings closed. New stale lines: Meera 18:20 abort, E04 helper wording, ledger header, register D02 restart, historical helper abort. Restamped 18:43. 0011 independent QA still open.
- Naina 18:37: **NOT ALIGNED**. Checkpoint, not a timer. Last ALIGNED 18:14. Findings: overdue review; status frozen at 18:20; ledger header 18:16; evidence stops at 18:20; T-F12 still says migration 0011; register partly stale; 0011 writer 29 passed is not independent QA. Restamped 18:41.
- Naina 18:14: **ALIGNED**. Checkpoint, not a timer. 18:12 findings closed on that restamp. C–F was **4/19** then. F05 VERIFIED 18:16 is after that reread.
- Naina 18:12: **NOT ALIGNED**. Overdue checkpoint, not a timer. Last ALIGNED 17:43. Findings: overdue review; status omitted D04; F05 register stale; F06 still waited on VERIFIED F04; ledger header 18:00. Restamped 18:14.
- Naina 17:37: **NOT ALIGNED**. Checkpoint, not a timer. Findings: ledger header 17:07; testing backlog stale F04/F.4/T-E17/T-F10; evidence 17:10 count and order; F04 register columns; Laptop 2 Docker missing from evidence and register; Meera F05 abort missing from status and F05 ledger; overdue alignment. Restamped 17:38.
- Naina 17:42: **NOT ALIGNED**. Checkpoint, not a timer. Six of seven 17:37 findings closed. Remaining: evidence 17:10 F01 block still after 17:12/17:13. Restamped 17:43: 17:10 block moved after 17:09 and before 17:12.
- Naina 17:43: **ALIGNED**. Checkpoint, not a timer. 17:42 finding closed. C–F VERIFIED **2/19**. Formal acceptance **0/19**. This is not C–F acceptance. Next timer due about 17:57.
- Waiting: browser after rebuild. Neha F06 after C02; F06 migration is **0012**. Priya E02 after D04 is VERIFIED. Aman T-C01 queued until Zoya container stops. INT-1 merge held on dirty `dev`. I03-B and G01 wait for I03-A on `dev`. Do not interrupt Laptop 2. `origin/parallel-development` = `ea595a7`. `dev` is not pushed.
- Ritu 14:40 F04/validator FAIL is superseded by later independent runs: Zoya F04 16:30 **31 + 3 + 2**, Aman F04 17:05 **6 passed**, Ritu F02 16:24 neighbour PASS.
- Naina 15:03: the two-laptop plan is **ALIGNED** and safe to share once FLAG-1 is `PASS` and the user has confirmed the GitHub settings. FLAG-1 is now PASS. 16:28: Laptop 2 Wave 1 approved. `parallel-development` pushed.
- Naina 16:12: **NOT ALIGNED**. Checkpoint, not a timer. Findings: stale F02 ledger, stale headers, L2-SETUP still said branch push, `workspace.py` was outside the F04 file list. Restamped 16:13.
- Naina 16:37: **NOT ALIGNED**. Ledger header still said 16:13 and do-not-push; F05 row did not show Karan active. Both restamped 16:38.
- Naina 16:43: **NOT ALIGNED**. 16:37 corrections closed. Restamped 16:45. Naina reread aborted 16:44; not restarted.
- Naina 17:01: **NOT ALIGNED**. Restamped 17:02. Four findings closed on reread.
- Naina 17:05: **NOT ALIGNED**. Six findings closed on 17:06 reread.
- Naina 17:06: **NOT ALIGNED**. Findings: status said T-F05 in progress while other files said NOT RUN; D01 hash stale; D01 neighbour fail not in evidence; Karan start not evidenced; register D01 omitted 17:06 hash. Restamped 17:07. T-F05 later independently PASS 17:06. Naina 17:07 reread aborted before a verdict; not restarted. F01 VERIFIED 17:10. C–F VERIFIED **1/19**. Formal C–F acceptance stays **0/19**.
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
