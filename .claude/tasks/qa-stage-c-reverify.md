# QA re-verification of Stage C (independent, evidence-based)

Verified commit: `9b5cd6f` (branch `tl/d10-base-merge`, worktree `.claude/worktrees/tl-d10-base`). Evidence commit: `d5312ce`.
Verifier: QA Tester (worktree `agent-a466346a21a38d40d`, branch `worktree-agent-a466346a21a38d40d`). No application code changed. Nothing merged or pushed.

Evidence folder read: `d:/github-bhupendralabs-slack/terraform-ui/.claude/worktrees/tl-d10-base/work/` (git-ignored; the logs are not in the main checkout's `work/`).

## Verdict: NOT ACCEPTED

Blocking reasons:
1. The API E2E suite (`api/tests/e2e`, 10 tests) was skipped on the evidence commit (`work/pg-d5312ce.log`: "acceptance stack not running"). No run on `d5312ce` or on `9b5cd6f` exists. The only "10 passed" runs are on older commits (dd91e18 / 5dc712a era) before `api/tests/e2e/stack.py` and the E2E SQL seeds changed. Stage C acceptance (decisions.md, 29 Dec) requires these 10 tests. This blocks T-C4, T-C5, T-C7, T-C8, T-C9 (API side), T-C15 and T-C16.
2. The browser evidence is for `d5312ce`, but the head adds six web files (DEF-1 modify-refusal fix, `adcd006`, merged in `5967b42`): `web/lib/api/client.ts`, `web/lib/change-payload.ts`, `web/lib/change-payload.test.ts`, `web/lib/api/client-detail.test.ts`, `web/app/requests/new/actions.ts`, plus the T-C17 spec. No browser run covers the head's modify-refusal path (C4-5). Re-run needed on the head.
3. T-C13 (screenshots looked at by the assistant) is only partly done: the files exist, but I viewed 4 of 42 (see below).

## Evidence checked

| Item | Evidence | Result |
|---|---|---|
| PostgreSQL, `d5312ce` | `work/pg-d5312ce.log`: `531 passed, 13 skipped, 1 warning in 158.79s` | Count matches. 3 skips are contract tests, "web/ is not mounted here; run on the host" (expected, host-only). 10 skips are e2e, "acceptance stack not running" (expected for that run, but it is the gap in blocker 1). |
| API code, `d5312ce` vs `9b5cd6f` | `git diff d5312ce 9b5cd6f -- api` is empty | The PostgreSQL run covers the head's API code. |
| Desktop browser, `d5312ce` | `work/pw-desktop-d5312ce.log`: 45 tests, `41 passed`, `4 failed` | Count matches (41 + 4 = 45). The 4 failures are T-C8 (1) and T-C9 (3), all at `expectIdentity`: expected `e2e-requester` / `e2e-auditor`, got `e2e-admin`. Cause: the spec headers say "run with the API started as ... `python -m tests.e2e.stack identity <x>`", and the full run never switched identity. This is a run-procedure error, not a product defect. |
| Identity reruns, desktop | `work/pw-t-c8-requester.log`: 1 passed. `work/pw-t-c9-auditor.log`: 3 passed | Pass. `expectIdentity` asserts the login before the behaviour, so a pass proves the correct identity. |
| Mobile acceptance, `d5312ce` | `work/pw-mobile-acceptance-d5312ce.log`: 16 tests, `12 passed`, `4 failed` (same identity cause) | Count matches (12 + 4). |
| Identity reruns, mobile | `work/pw-mobile-t-c8-requester.log`: 1 passed. `work/pw-mobile-t-c9-auditor.log`: 3 passed | Pass. |
| Mobile @mobile axe and overflow, `d5312ce` | `work/pw-mobile-tagged-d5312ce.log`: 1 passed (every connected page at 390 px, no axe violations, no sideways scroll) | Pass for T-C11 (mobile) and T-C12. |
| T-C17 browser, `d5312ce` + T-C17 spec | `work/pw-t-c17-d5312ce-merge.log`: `4 passed` (desktop 2, mobile-acceptance 2) | Pass. Stale against the head (see blocker 2). |
| T-C17 and T-C18 PostgreSQL | `api/tests/db/test_stage_c_security.py`: 4 T-C17 tests and 1 T-C18 test, all inside the 531 passed | Pass (on `d5312ce`; API code unchanged to head). |
| API E2E, any commit at head | `api/tests/e2e/` (10 tests) skipped in `pg-d5312ce.log`. Older "10 passed" runs: `agent-stagec-fix/work/e2e-gate-run5.txt`, `agent-stagec-final/work/stage-c-final*-pytest-e2e.txt` (11:37 to 11:56, Dec 29) | NOT VERIFIED on the head. The older runs predate changes to `api/tests/e2e/stack.py`, `seed_e2e_identities.sql` and `discovery_reset.sql`, and to the API code. |
| Screenshots (T-C13) | `work/screenshots/`: 21 desktop and 21 mobile PNGs, names match the 21 connected pages in `pages.spec.ts` | Files present. Viewed: `dashboard.png` (live counts, no tokens shown), `audit.png` (filters and allowed/denied rows), `inventory.png` (Pending/Unverified/Not deployed labels, no fake success), `mobile-catalog-subnet.png` (390 px, layout fits). Not viewed: the other 38. |
| Web unit tests, head | `npm test` in `web/` on `9b5cd6f`: 15 files, `136 passed` | Pass (the status line "89 unit tests" is stale). |
| Web lint, head | `npm run lint`: exit 0 | Pass. |
| Web type-check, head | `npx tsc --noEmit`: first run failed with `app/layout.tsx(13,50): TS2304 Cannot find name 'LayoutProps'`. After `npx next typegen`, exit 0 | Pass. The first failure is a missing generated-types step in a fresh worktree, not a code defect. |

Logs of my own web runs: `C:/Users/bsark/AppData/Local/Temp/claude/s/858084678610/scratchpad/web-test-head.log`, `.../web-lint-head.log`, `.../web-tsc-head2.log`.

Known limits confirmed: the route guard (T-C17 browser) covers page routes and API calls, not server actions. The C5-4 revision check is enforced in `api/app/routers/requests_api.py` (`diff()` joins `code_revisions` on request code and project id, then checks the file's folder) and by T-C17 PostgreSQL tests, not by a browser test. The T-C17 browser test uses the test-only database toggle.

## Acceptance table (Stage C, phase file 02c and owner additions)

| ID | Result | Reason and evidence |
|---|---|---|
| T-C1 | PASS (on d5312ce) | Desktop `flows.spec.ts:25` passed. Not rerun on head; web change does not touch project settings. |
| T-C2 | PASS (on d5312ce) | Desktop `t-c2-other-project` and mobile-acceptance passed. |
| T-C3 | PASS (on d5312ce) | Desktop `flows.spec.ts:43`, `:53` passed. The modify refusal copy (DEF-1) is on the head only. |
| T-C4 | NOT VERIFIED on head | Browser desktop and mobile passed on d5312ce. API E2E `test_t_c4_claim_sse.py` skipped on d5312ce, no run since. |
| T-C5 | NOT VERIFIED on head | Browser passed on d5312ce. API E2E `test_t_c5_diff_via_mcp.py` (2 tests) skipped. |
| T-C6 | PASS (on d5312ce) | Desktop `flows.spec.ts:65` passed. PostgreSQL `test_request_replay_api.py` also passes in the 531. |
| T-C7 | NOT VERIFIED on head | Browser desktop and mobile passed (20 s outage). API side is not a separate test in the 10. |
| T-C8 | PASS (reruns, desktop and mobile) | Full-run failure was identity procedure (see above). Reruns `pw-t-c8-requester.log` and `pw-mobile-t-c8-requester.log`: passed. API-side T-C8 is not separately listed in the 10. |
| T-C9 | PASS for the browser part (reruns); NOT VERIFIED for API part | Reruns `pw-t-c9-auditor.log` (3) and `pw-mobile-t-c9-auditor.log` (3) passed. API `test_t_c9_audit_filters_api.py` (4) skipped on d5312ce. |
| T-C10 | PASS (on d5312ce) | Desktop `t-c10-states.spec.ts` (4) and mobile (4) passed; empty, loading, error and unknown-project states each seen. |
| T-C11 | PASS (on d5312ce) | Desktop axe on 21 connected pages passed (`pages.spec.ts`); mobile axe passed (`pw-mobile-tagged-d5312ce.log`). |
| T-C12 | PASS (on d5312ce) | Mobile @mobile overflow check passed (`pw-mobile-tagged-d5312ce.log`). |
| T-C13 | NOT RUN in full (partial) | 42 PNGs exist; 4 viewed by QA. Lead to assign the remaining review, or QA to finish. |
| T-C14 | PASS (on d5312ce) | Desktop `pages.spec.ts:37` (integrations pending) passed. |
| T-C15 | NOT RUN on head | API E2E `test_t_c15_dashboard_workflow.py` (2) skipped. |
| T-C16 | NOT RUN on head | API E2E `test_t_c16_cursor_workflow.py` (1) skipped. |
| T-C17 | PASS (on d5312ce) | Browser 4 passed (`pw-t-c17-d5312ce-merge.log`); PostgreSQL 4 tests passed. Head web change is outside the route guard's scope (server actions). Head re-run recommended. |
| T-C18 | PASS (on d5312ce) | PostgreSQL `test_t_c18_a_diff_over_the_limit_is_cut_and_stays_under_it` passed. Redaction is covered by `test_c5_01_diff_returns_the_latest_revision_with_secret_lines_removed`. |
| Decision gate: "10 skipped e2e tests on sbe-e2e" | NOT RUN | Blocker 1. |
| C0-2 contract test (host run) | NOT RUN | The 3 contract tests skipped in the container ("run on the host"). No host run is in the evidence. |

## Defects and findings

- **QA-S1 (blocker, high): API E2E gate not run on any current commit.** Acceptance IDs blocked: T-C4, T-C5, T-C7, T-C15, T-C16, and the API part of T-C8 and T-C9. Steps: `cd api && SBE_E2E=1 .venv/Scripts/python -m pytest tests/e2e -ra` on a started `sbe-e2e` stack, or the same without a stack. Expected: 10 passed. Actual (evidence): `pg-d5312ce.log` shows 10 skipped, "acceptance stack not running". Lead to assign this run on the shared stack. I did not run it: `stack.py` hard-codes project `sbe-e2e` and ports 13000 and 18000, which I was told not to use.
- **QA-S2 (medium): browser evidence is stale against the head.** Acceptance IDs at risk: T-C3 (modify path), C4-5, T-D10-03. Steps: compare `git diff d5312ce 9b5cd6f -- web`: 6 web files changed (DEF-1 modify-refusal copy, `change-payload.ts`, `client.ts`). Expected: a desktop and mobile browser run on `9b5cd6f`. Actual: none. Lead to assign a browser run on the head.
- **QA-S3 (low, procedure): the full browser run does not switch identities for T-C8 and T-C9.** Steps: run the desktop or mobile acceptance suite in one pass with the API as admin. Expected: T-C8 and T-C9 pass. Actual: 4 failures, all at `expectIdentity` (`pw-desktop-d5312ce.log`, `pw-mobile-acceptance-d5312ce.log`). The reruns pass. Fix: run the identity-specific specs in their own pass after `stack identity requester|auditor`, or add the switch to the runner.
- **QA-S4 (low): T-C13 review is partial.** 4 of 42 screenshots viewed. Lead to assign the rest.
- **QA-S5 (low): stale status figures.** `status.md` still says 89 web unit tests; the head has 136. Not a defect in the product; the Lead should refresh the line at closure.
- **Note (not a defect): fresh worktrees need `npx next typegen` before `tsc`.** The `LayoutProps` error disappears after it.

## Retests

None. No defect was fixed on the head; I ran no retests on application code.

## Not checked

- API E2E (10 tests) on any current commit (QA-S1).
- Browser run on the head `9b5cd6f` (QA-S2).
- Host run of the 3 contract tests (C0-2).
- Screenshots: 38 of 42 not viewed.
- Secret scan of the logs and screenshots: logs were read for the test output only; no token appeared in them. Screenshot pixels were not OCR-scanned for secrets.
- Recovery tests on a restarted stack, beyond the T-C7 browser run.

## Commit

This report is committed locally on `worktree-agent-a466346a21a38d40d` as the verdict file. Nothing is merged or pushed.
