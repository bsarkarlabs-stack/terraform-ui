# Current status

**Updated 2026-12-30 14:45 (Laptop 1). This block replaces older statements below about held work, uncommitted work and main-only.**

- Baseline committed on local `main`: `98e85f1`, work in progress, not accepted, no full regression on it. `origin/main` is still `9d6be53`.
- Two-laptop model: D-028 to D-033. Work split: `docs/TASK_REGISTER.md`. Tests: `docs/TESTING_BACKLOG.md`. Laptop 2: `docs/LAPTOP_2_DEVELOPMENT_PLAN.md`.
- `parallel-development` is **not pushed**: GitHub branch rules, webhooks and connected apps could not be viewed from this laptop.
- Active: E.20 (Tanvi), C02 (Neha), F04 with E.17 and F.10 (Kabir), real validator proofs (Omkar). Ritu 14:40 on 10 rewritten tests: 46 passed, 6 xfailed. T1-05 and T1-07 PASS; F04 and the validator group FAIL because three tests do not prove their behaviour.
- C-F accepted: 0/19.

## Earlier record, 14:27

Updated 2026-12-30 14:27. Committed on main: 9d6be53 (N04). origin/main = 9d6be53. Evidence: docs/EVIDENCE.md. Matrix: docs/TRACEABILITY.md.

Localhost `sbe-aarav-live` is up on 127.0.0.1:3000 and :8000 and still mounts `./work`. Acceptance stack `sbe-e2e` is up on 127.0.0.1:13000 and :18000 and now mounts `./work-e2e`. D-027: `aws_vpc` form on sbe-e2e is 200. Identity is `e2e-admin` (restored 14:04).

D-026: current release is desktop and laptop only. Mandatory browser acceptance is Playwright `--project=desktop` at 1280 px. Mobile projects stay optional and out of scope.

Cand5 freeze: TEMP `sbe-cand5-full` 12:24. Isolated full API suite 12:24–12:32: **2223 passed, 16 skipped, 7 deselected, 116 xfailed**, exit 0. Skipped and xfail are not a pass. Meera 13:06 classified the 116: REQ 18, OBS 5, STALE 10, HELD 83. Working tree: 17 markers removed (OBS 5, STALE 10, F.11, F.10-01); 99 xfails remain (REQ 16, HELD 83), count confirmed by Naina 14:22. Of the 17, 7 are independently checked on the working tree (Ritu 14:19: F.11, B.4 name, T-SI-10, T-SI-11, T-SI-17, E.22 ×2); 10 are unverified (T1-05, T1-07, F.2 ×3, F.13 ×3, F.7, F.10-01). REQ remaining: E.20 ×3, E.17 ×3, F.4 ×2, F.10-02..05 ×4, F.12 ×4.

Ritu 14:13 full `--project=desktop` on sbe-e2e as `e2e-admin`: **76 collected, 48 passed, 5 failed, 23 skipped**, exit 1 (13:31 was 41/12/23). **FAIL.** T-C8 x1 and T-C9 x3 failed on identity; they passed 13:59 and 14:03 in separate runs, which does not repair this run. T-C10 failed on API restart; not reproduced in 3 runs, likely laptop standby, not proven. Ritu 14:26, after two harness fixes: T-C10 **3 passed**; T-C15 e2e **2 passed** (simulated MCP client); targeted runs on the working tree, not acceptance. C03 open. Fixme and skips are not a pass. Naina 14:22: NOT ALIGNED. Accepted remains 0/19. Push not done.

This laptop stays testing-only. Deployment/publish held: G01–G04, H01–H03, Z03, real apply. Aborted independent QA (Aman T1, Zoya T-F04, Meera F rewrites) is not a PASS and is not re-dispatched unless the user asks. New freeze required after writer returns.

C-F accepted: **0/19**. All C-F product work remains uncommitted on the working tree. WIP backup `wip/cf-handover-20261230` = 828cebd is unaccepted and is not delivery (D-016: main only).

Directive this session: testing and bug fixing only. No new feature development (C02, D04, E02, G-K held).

Old assignment table removed (stale). Assignments and state: docs/LEDGER_CF.md.

## C-F status
See docs/LEDGER_CF.md (the only current record). `docs/verdicts.tsv` still holds earlier T-F02/F03/F05 FAIL rows until a frozen independent PASS is recorded.
