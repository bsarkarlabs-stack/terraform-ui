# C-F evidence ledger (authoritative; supersedes counts in status.md and earlier reports)

**Accepted** = independent PASS on a frozen or committed candidate. **Provisional** = independent PASS on a
moving working tree. Accepted: **0/19**. Base: HEAD 9d6be53; C-F product changes are uncommitted.

| Task | State | Owner | Evidence / open item |
|---|---|---|---|
| C01 | Fix required | isha-kapoor | refusal reason missing in generic forms |
| C02 | Not started | isha-kapoor | isha returned C01-independent web fixes (QA findings); C02 not begun |
| C03 | Returned; verifying | sana-khan / aman-singh | vitest 45/45; API RBAC tests not yet run |
| C04 | Not started | meera-shah | needs C03 |
| D01 | Fix required | rohan-das | 7 failing tests from resource_rules |
| D02 | In progress | aditya-bose | 104 passed, 12 failed |
| D03 | Fix required | ananya-reddy, rohan-das | API path skips SG rules; browser QA failed T-A02 |
| D04 | Not started | ananya-reddy | needs D02, C02 |
| D05 | Not started | meera-shah | needs D04, C04 |
| E01 | In progress | priya-iyer | session token still a tool argument |
| E02 | Not started | priya-iyer | |
| E03 | Fix required | kabir-joshi | CRITICAL git RCE (confirmed by zoya-mirza) |
| E04 | Returned, unverified | tanvi-kulkarni | DB tests passed only with rules stubbed |
| F01 | Provisional | karan-malhotra / zoya-mirza | PASS 10:1x on a tree that changed during testing; re-verify frozen |
| F02 | Fix required | omkar-gupta | no worker wall limit; boot clone defect |
| F03 | Fix required | omkar-gupta | false `passed` |
| F04 | Returned, unverified | kabir-joshi | MCP feedback shape pending |
| F05 | Fix required | karan-malhotra | stale result still promotes |
| F06 | Returned, unverified | neha-verma | 1 web test since fixed by isha; no browser trace |

## F01 / F02 discrepancy
zoya-mirza passed F02's tool scope at 09:52 (run.sh sha 2095a599, check.sh 0a82051c) and noted "no overall
wall limit". Aarav counted F02 verified despite that open acceptance item: that was wrong. Her later run
reproduced the hang (FAIL) and passed F01. Neither was on a committed revision.

## Security findings
| Finding | State |
|---|---|
| Temp-table self-approval / stale plan | Fixed; aman-singh PASS; uncommitted |
| Mutable request creator (needs raw SQL) | Hardening, arjun-nair |
| Workspace git RCE | **Open** (kabir-joshi) |
| Validator false `passed` | **Open** (omkar-gupta) |
| Security-group rules bypass on generic/MCP create | **Open** (rohan-das) |

Release gate: closed. No push.

## Handbacks under the gate (from 10:20)
Accepted 0, rejected 0.
