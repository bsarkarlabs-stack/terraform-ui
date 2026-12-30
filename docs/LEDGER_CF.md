# C-F evidence ledger (authoritative; supersedes counts in status.md and earlier reports)

**14:45:** baseline committed as `98e85f1` (not accepted). C02, D04 and E02 are released (D-029). Current writers and files: [TASK_REGISTER.md](TASK_REGISTER.md); it replaces the write-path list and the "Held" states below.

**Accepted** = independent PASS on a frozen or committed candidate. **Provisional** = independent PASS on a
moving working tree. Accepted: **0/19**. Base: baseline `98e85f1` on `dev` plus current edits.

Rows updated 2026-12-30 15:02 by Aarav. Older record from 14:22: D-026: desktop/laptop only. Cand5: 2223 passed, 16 skipped, 7 deselected, 116 xfailed, exit 0. Not a pass. Working tree: 99 xfails remain (REQ 16, HELD 83). sbe-e2e mounts `./work-e2e`. Ritu 14:13 desktop **76 collected, 48 passed, 5 failed, 23 skipped**, exit 1, FAIL. Targeted independent PASSes do not replace a full desktop pass. Ritu 14:19 API checks **91 passed, 3 xfailed**, working tree. T-C10 not reproduced (14:20), cause likely standby, unproven. Ritu 14:26 after harness fixes: T-C10 **3 passed**, T-C15 **2 passed** (simulated MCP), working tree. Zoya T-F04 aborted 13:16. Aman T1 aborted 13:12. Meera F rewrite verify aborted 13:18. Aborted is not PASS. Naina 14:22 NOT ALIGNED. Accepted 0/19.

Write paths of the 14:27 wave (ended; current ones are in TASK_REGISTER.md): kabir-joshi `docker-compose.e2e.yml`, `api/tests/e2e/client.py`, `api/tests/e2e/stack.py` (T-C5 isolation); ananya-reddy `api/app/registry/catalog_policy.py`, `web/app/requests/new/page.tsx` (D-027); isha-kapoor `web/e2e/acceptance/support.ts`, `web/e2e/pages.spec.ts`, `web/e2e/acceptance/t-e-agent-views.spec.ts`; karan-malhotra F.11 and T-SI-17; priya-iyer B.4; aditya-bose E.22; omkar-gupta F.7/F.2/F.13; arjun-nair T-SI-10/11. No writer is active at 14:27; all paths released. Remaining: independent verifies (T1-05/07, F04 with F.10-01, F.2/F.7/F.13), 16 C–F REQ xfails, new freeze, then one full API and one full desktop run on it.

| Task | State | Owner | Evidence / open item |
|---|---|---|---|
| C01 | Full desktop FAIL 14:13 | isha-kapoor / ritu-saxena | Ritu 14:13 as `e2e-admin`: 76 collected, **48 passed, 5 failed, 23 skipped**, exit 1 (13:31 was 41/12/23). Open: T-C10 API restart, cause unknown. T-C8/T-C9 x4 failed on identity only. Not accepted. |
| C02 | Built 14:57, not accepted | neha-verma / ritu-saxena | 631 web tests passed on the shared tree. Six browser cases NOT RUN; two need the `proj-modify` fixture. |
| C03 | Open. S-5 targeted runs only; S-1 failed 14:13 | sana-khan / ritu-saxena | Ritu 13:59 T-C8 **1 passed** as requester; 14:03 T-C9 **3 passed** as auditor. T-C10 (S-1) error-state test failed 14:13 on API restart. Not PASS. |
| C04 | Not started | meera-shah | needs C03 |
| D01 | Provisional PASS; T1 writer closed, independent rerun aborted | rohan-das / aman-singh | Isha 13:06 writer **20 passed, 0 xfailed**. Aman independent T1 aborted 13:12. Not accepted. |
| D02 | Provisional PASS | aditya-bose / zoya-mirza | Zoya 12:03 independent PASS. Ritu 14:19 E.22 independent **5 passed** on working tree; success for an eligible item is not asserted. Not accepted. |
| D03 | T-D10-03 independent PASS on working tree; D03 unsigned | ananya-reddy / ritu-saxena | D-027 enabled `aws_vpc`. Ritu 13:46 T-D10-03 **2 passed**. Not accepted. |
| D04 | Active | ananya-reddy / ritu-saxena | Started 14:47 |
| D05 | Not started | meera-shah | needs D04, C04 |
| E01 | Provisional PASS | priya-iyer / zoya-mirza | Zoya 12:40 frozen cand5: T-E1-02 PASS. Not accepted. |
| E02 | Waiting for D04 and F04 files | priya-iyer | Released (D-029). Not started. |
| E03 | Provisional PASS; T-C5 isolation on e2e stack | kabir-joshi / zoya-mirza | Zoya 12:40 frozen cand5 git isolation PASS. Ritu 13:57 T-C5 independent **1 passed** after `work-e2e`. Not accepted. |
| E04 | Provisional PASS | tanvi-kulkarni / aman-singh | Aman 13:00 frozen cand5 **28 passed**. E20 browser 4 passed, 5 fixme. Not accepted. |
| F01 | Provisional PASS | karan-malhotra / zoya-mirza | Zoya 12:40 frozen cand5 F1.1 5 passed. Not accepted. |
| F02 | Provisional PASS; F.7/F.13 writer rewrites unverified | omkar-gupta / zoya-mirza | Meera independent verify aborted 13:18. Not accepted. |
| F03 | Provisional PASS; F.2 writer rewrite unverified | omkar-gupta, karan-malhotra / zoya-mirza | Not accepted. |
| F04 | Returned, unverified | kabir-joshi / zoya-mirza | Zoya 13:03 FAIL on cand5. Writer returns unverified. Zoya independent retest aborted 13:16. Remaining E.17 ×3 and F.10-02..05 xfails. Not accepted. |
| F05 | F.11 provisional PASS | karan-malhotra / ritu-saxena | Ritu 14:19 independent F.11 **31 passed** on working tree. F.4 ×2 still REQ xfail. Not accepted. |
| F06 | Returned, unverified | neha-verma / ritu-saxena | Browser SSE trace NOT RUN. F.12 ×4 still REQ xfail. |

## Security findings
| Finding | State |
|---|---|
| Temp-table self-approval / stale plan | Aman 13:00 frozen cand5 PASS. Provisional, not Accepted |
| Mutable request creator (needs raw SQL) | Hardening, arjun-nair; unverified |
| Workspace git RCE | Zoya provisional PASS 11:19; frozen cand5 targeted PASS 12:40 |
| Validator false `passed` | Zoya provisional PASS 11:29; frozen cand5 targeted PASS 12:40 |
| Security-group rules bypass on generic/MCP create | Aman provisional PASS 11:29; cand5 frozen targeted 12:36 xfail verdict FAIL |
| Validator worker abort path | Zoya provisional PASS 11:29; live worker hash matches tree |
| Shared `./work` live recovery deleting e2e clones | Kabir 13:55 isolated sbe-e2e to `./work-e2e`. Ritu 13:57 T-C5 independent PASS. Not accepted. |

## B01
Aman 13:00 frozen cand5 T-B01: **44 passed, 2 skipped**, exit 0. Provisional, not Accepted.

Release gate: closed. No push of unaccepted C-F work. origin/main remains 9d6be53. G and H follow C-F. Promotion only through the gates in RELEASE.md.

## Handbacks under the gate (from 10:20)
Accepted 0, rejected 0. Provisional working-tree PASSes are not Accepted.
