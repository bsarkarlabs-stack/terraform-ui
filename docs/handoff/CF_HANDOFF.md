# Handoff: finish Stages C to F (19 tasks)

Written for: an AI agent cluster (Cursor or similar) that takes over delivery of tasks C01–F06.
Status as of 2026-12-30, about 10:50. Every fact below is from a recorded test run or a file in the repo. Where a result was not run, it says NOT RUN.

## 1. Where things stand

| Item | State |
|---|---|
| Published remote `origin/main` | `9d6be53` (pushed 10:49, fast-forward from `3a7e01f`) |
| Local `main` | same as remote; no other branch may be created |
| Uncommitted work | about 189 files in the working tree, **none accepted** |
| Accepted C–F tasks | **0 of 19** |
| Accepted outside C–F | N03 (`7baa3dd`), N04 (`9d6be53`) |
| Frozen candidates | `405eab6f` (partial run, 180 passed, 1 xfailed) and `df700b45` (older) |

Source of truth: `docs/LEDGER_CF.md` (per-task state), `docs/EVIDENCE.md` (dated evidence), `docs/decisions.md` (D-010..D-024). If this handoff and those files disagree, the files win.

## 2. Non-negotiable rules

1. Branch: only `main` in `bsarkarlabs-stack/terraform-ui`. No feature, agent or temporary branches. The Stage F `req/<code>` branch belongs only to disposable test repositories.
2. Nobody pushes except the owner (Aarav). No force push, no history rewrite, no reset of shared work, no deletion of volumes or worktrees.
3. Commit only verified, coherent sets of files. Commit message ends with `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
4. Never change a test assertion, a security rule or a gate to make a result pass. Never stub the rule under test. A skipped, xfailed or deselected test is not a pass.
5. Every confirmed defect gets a permanent regression test that fails without the fix.
6. Simulated parts (simulated Cursor, validator, approvals, AWS) must be labelled. No real AWS, no real client repository, no live deployment, no credentials.
7. Maximum 8 concurrent agents. One slot is always kept for independent verification.
8. Handback gate (D-024): `scripts/handback-gate.sh NAME FILES.txt [TESTS.txt]`, with `BASE=<frozen revision>` while work is uncommitted. Exit 0 = pass. Exit 3 = incomplete: a mandatory check did not run. Exit 3 is acceptable only if independent QA covers every uncovered item on the same content hash. Exit 1 = rejected.

## 3. Task board (19 tasks)

Status words: **Accepted** (independent PASS on a committed or frozen revision), **Verified part** (some checks passed, others NOT RUN), **Fix required**, **In progress**, **Not started**.

| Task | Owner | Verifier | Status | What is done | What is missing (acceptance) |
|---|---|---|---|---|---|
| C01 refusal reasons, OpenAPI fields, malformed input | Isha | Aman | Verified part | Web shows the API refusal reason; vitest 554/554, tsc, eslint, build pass (`web/lib/refusal.ts`, `web/app/requests/new/actions.ts`) | Live API cases (invalid JSON, invalid schema, missing resource, concealed project) NOT RUN. Contract test `test_c0_02_every_web_field_is_in_the_openapi_schema` FAILS on the combined set: `audit-and-connections` (agent fields) and `projects` (POST) are not in the OpenAPI schema |
| C02 dashboard create, modify, claim, diff status, reconnect | Isha | Ritu | Not started | - | Wire dashboard to the real local API; browser proof |
| C03 protected pages, route errors, requester/auditor visibility, direct URLs | Sana | Ritu | Verified part | API RBAC: 35 passed (`test_auth_rbac`, `test_stage_c_security`, `test_target_rbac` incl. B2_11/13/14, `test_stage_c_api`) on `df700b45`; web unit 543/543 | Role gates by direct URL on the candidate NOT RUN; unknown, failed and reconnect states in browser NOT RUN; catalog subnet and security-group pages may lack the role gate |
| C04 C acceptance evidence, S-8 decision | Meera | Naina | Not started | - | Needs C03 accepted |
| D01 read-only discovery, paginated, isolated Git metadata | Aditya | Aman | Fix required | Interface exists | 7 failing tests after `resource_rules.py` change (`VPC not found` 400s). Fix the rule-consumer tests, not the rule |
| D02 S4 classification, managed change, controlled import | Aditya | Zoya | In progress | `stale_source` refusal, `resolve_import_item`, `tests/db/test_s4_classification.py` | 12 failing tests in the new file; import operation needs migration + `requests_db.py` wiring (Arjun, Rohan) |
| D03 selectors bound to target data | Ananya | Ritu | Fix required | Subnet and SG forms in web | API path skips SG rules (P1 security, see §4); browser T-A02 failed (VPC selector empty on new change; target switch submitted to old target) — web fixes landed by Isha, not browser-verified |
| D04 safe inventory refresh, provenance, change preview | Ananya | Ritu | Not started | - | Needs D02 and C02 |
| D05 close S-6, S-7, D part of S-8 | Meera | Naina | Not started | - | Needs D04 and C04 |
| E01 MCP registration, allowed tools, session credential transport | Priya | Zoya | In progress | Lease token moved out of tool arguments is NOT yet done | Token still a tool argument (E23-1); per-call session verification; T-N01 |
| E02 dashboard↔Cursor request and context flow | Priya | Zoya | Not started | - | Needs E01 and D04 |
| E03 workspace bound to verified base, session, diff reference | Kabir | Zoya | Fix required | Git RCE: Zoya confirmed 0 of 5 vectors execute (fsmonitor, clean filter, diff.external, textconv, post-index-change) on `405eab6f` | 4 failing `tests/unit/test_workspace_*.py` (stale assertions, stale git mock, changed exception). Then re-verify. Also: single patch file per request can overwrite an accepted diff |
| E04 simulated agent loss, heartbeat, manual vs background | Tanvi | Aman | Verified part | 5 new tests pass; queue unit 68 pass | One suite failure (`test_b12`, order-dependent: `mark_lost_sessions` sweeps other tests' sessions); DB recovery tests passed only with rules stubbed — must be re-run unstubbed (Rohan's rule fix) |
| F01 path, type, size, stack, root, dependency, forbidden-content checks | Karan | Zoya | Fix required | 105 passed (2 with the real validator); static checks | Lock-file rule F.1 (`test_F1_1_lock_file_change_by_agent_is_refused_by_a_lock_rule`) is still xfail. Implement it and make the test pass; re-verify on a frozen revision |
| F02 isolated validator, offline mirror, pinned inputs | Omkar | Zoya | Fix required | Validator image builds; boot PASS on `df700b45` (api, web, validator healthy, no safe.directory errors) | Worker has no wall-clock limit (a stub hang blocks the next job); validator job end to end NOT RUN on candidate |
| F03 check-only format, pinned TFLint, Trivy, offline init/validate | Omkar | Zoya | Fix required | Phases run | FALSE PASS: `check.sh` pipes output through `head -c 6000`, so a missing phase can report `passed`. Require all five phase results; test with long output |
| F04 T-F10-01 response shape, bounded correction feedback | Kabir | Zoya | Verified part | `workspace_feedback.py` written | NOT RUN on candidate; MCP does not yet return the feedback shape (Priya) |
| F05 local Git promotion, base check, advisory lock, recovery | Karan | Zoya | Fix required | Promotion repo moved outside agent-writable root (with Kabir) | Stale or rejected result still creates `req/<code>` before `not_validated`. Stop before promotion; regression test. Refused promotion must stay Validated |
| F06 progress, validation report, corrected submit, branch panel | Neha | Ritu | Verified part | `validation_api.py` router, web panel; API 18 passed, 1 skipped (real validator) | Browser SSE trace NOT RUN; the one web test failure (`client.test.ts`) was fixed by Isha; router is now included in `main.py` (syntax-checked only) |

## 4. Security blockers (release gate stays closed until all are independently verified)

| Blocker | State | Owner | Acceptance |
|---|---|---|---|
| Temporary-table self-approval and stale-plan bypass | Fixed; Aman PASS on `df700b45` (26 passed; probe refused). Commit set under review | Arjun, Aman | Combined set (HEAD + files) must be clean; see §6 |
| Mutable request creator and approver residual | Hardening in progress. Runtime role can still insert an approval naming any approver | Arjun | Immutability test; approver must come from the authenticated session, not raw SQL. Not gate-compliant yet |
| Workspace git RCE | Fixed for 5 vectors; 4 test failures | Kabir → Zoya | 0 vectors execute; all `test_workspace_*` pass unstubbed |
| Validator false `passed` | Open | Omkar | Missing phase = not passed; regression test |
| Security-group rules bypass on generic/MCP create path | Open (P1) | Rohan | Subnet and SG rules enforced on every create path (web, API, MCP); tests for each |

## 5. Known test and gate facts (do not trust older numbers)

- Full API suite: last full run on the old tree was 1977 passed, 30 failed, 127 xfailed, 13 skipped. It has not been re-run since. Do not quote it as current.
- Targeted run on `405eab6f` (13 files, Aarav, not independent): 180 passed, 1 xfailed, exit 0.
- Combined set HEAD `9d6be53` + the five B01 files + C01/C03 related files: 41 passed, 2 failed (`test_c5_02` needs the matching test change in the same commit; `test_c0_02` OpenAPI contract). Not commit-ready.
- Naina (independent second owner) verdict: NOT ALIGNED on the last two reviews. Open items: verified work uncommitted, localhost unverified, verifier capacity (7 writers to 1 verifier), F1.1 rule missing.

## 6. Order of work (dependency-aware)

1. **Security first, in parallel:** Kabir fixes the four `test_workspace_*` failures (E03). Rohan fixes the SG path and the seven red tests (D01). Arjun finishes the approval immutability with an unstubbed test. Omkar fixes the F03 false pass and the F02 wall limit.
2. **Independent verification, one verifier per item, on a frozen revision** (`git archive` of a revision plus only the listed files). Zoya: E03, F01, F02, F03, F04, F05. Aman: B01 combined set, D01, E04, C01 API cases, boot. Ritu: C01/C02/C03/D03/F06 browser.
3. **Commit** each verified coherent set to local `main` with the trailer. Push only after the owner says so.
4. **Then** C02 → D04, E01 → E02, F04 MCP shape, F06 browser SSE, C04 → D05.
5. **Last:** full suite on one committed revision, browser run against the same revision, fresh checkout test, Naina and QA clearance, then the owner pushes.

## 7. How to run checks

- Full API suite (on a clean checkout of the candidate): `docker compose -p <project> --profile test run --rm tests` then stop the project. Record passed/failed/skipped/xfail counts exactly.
- Single files: `docker compose -p <project> --profile test run --rm tests sh -c "pytest -q --tb=short -p no:cacheprovider <files>"`.
- Gate: `BASE=<rev> bash scripts/handback-gate.sh <name> <files.txt> [tests.txt]`.
- Localhost (after stopping the old one): build a candidate, `docker compose -p sbe-cand up -d --build`. Web on `http://127.0.0.1:3000`, API on `http://127.0.0.1:8000`. Never bind to `0.0.0.0`.
- Host memory is low (about 0.6 to 1 GB free of 11.6 GB). Run at most 3 test containers at once; stop each project when its run ends; do not remove volumes.

## 8. Reporting format for each handback

Task ID | Files changed | Test command | Counts (passed/failed/skipped/xfailed) | Revision or content hash | PASS / FAIL / NOT RUN per acceptance condition | Remaining defects.

A handback with any NOT RUN or FAIL item is not a return. A task is accepted only when an independent verifier records PASS on the same revision.
