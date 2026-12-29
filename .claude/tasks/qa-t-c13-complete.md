# QA completion of T-C13 visual review (Stage C)

Status: **T-C13 cannot be closed.** Every connected page was opened in the newest set that was checked, but the
evidence does not show a current, passing run. Two Medium defects still show in the newest post-fix capture, and
the error-state evidence is unstyled.

QA branch: `worktree-agent-a23ec9ce0d1caa83a`, based on `e86a09a`. Reviewer partial review: `59f1dc6`
(`.claude/tasks/t-c13-visual-review.md`, branch `agent/senior/t-c13-visual-review`). No application code changed.
No shared E2E stack was started. No port was published.

## 1. Conflict settled: how many screenshots were viewed

The reviewer's claim (all 42 opened) and the earlier QA claim (4 viewed) can both be checked against files.

- Each batch has 42 files (21 named desktop, 21 `mobile-*`). The reviewer's file was written at 15:51, and it
  describes the 10:10 batch in the main checkout.
- The reviewer's doc itself is internally inconsistent: the header says "17 of 18 rows reviewed", the counts line says
  "PASS 15, DEFECT 2, MISSING 1".
- Spot checks of the 10:10 batch confirm the reviewer's descriptions for DEF-01 (`request-new.png`), DEF-02
  (`integrations.png`: "Session active" beside "Disconnected"), DEF-04 (`catalog-instance.png`: "database step (D3)",
  "phase B") and the inventory empty state (`inventory.png`). A written claim cannot prove that every file was opened.
  What is verifiable: the claims about the files I checked are accurate.
- Several reviewer statements are wrong for the newer sets: "pager controls not visible" (the requests and audit
  pages show "Next page"), and "refused-outcome state not in this set" (the audit page shows `denied` rows).

## 2. Screenshot sets and timestamps

| Set | Location | Files | Timestamps (2026-12-29) | Relation to fix commits |
|---|---|---|---|---|
| A (reviewer's set) | main checkout `work/screenshots/` | 42 | 10:10:57 to 10:11:59 | Before 7ed9f75 (15:58:27) |
| B (chosen per instruction, newest of the two named locations) | `tl-d10-base` `work/screenshots/` | 42 | 15:13:49 to 15:20:09 | Before 7ed9f75 and 17eaebe (15:59:25) |
| C (newest set anywhere, post-fix) | worktree `agent-a72361eb1e4d7562a` `work/screenshots/` (HEAD `e86a09a`, detached) | 42 | 16:05:51 to 16:07:09 | After 17eaebe, 010cc25 (16:00:43) and c8e3dea (16:00:59); run started before e86a09a (16:06:30) |
| C-web | same worktree `web/work/screenshots/` | 5 | 16:05:32 to 16:05:33 | After 17eaebe |

Set C is outside the two locations named in the task. It is included because it is the only capture newer than
17eaebe. Its head `e86a09a` contains 7ed9f75 (checked by ancestry). I could not run git inside that worktree, so the
build it served is not verified.

Set B file list (all 42 viewed; timestamps are the file LastWriteTime):

Desktop: dashboard 15:13:49, projects 15:13:50, project-new 15:13:52, project-overview 15:13:54,
project-settings 15:13:56, requests 15:13:58, request-new 15:14:00, request-detail 15:14:03, request-diff 15:14:04,
request-plan 15:14:06, catalog 15:14:08, catalog-subnet 15:14:10, catalog-instance 15:14:12, accounts 15:14:14,
environments 15:14:16, users 15:14:19, integrations 15:14:21, inventory 15:14:24, deployments 15:14:27,
secrets 15:14:29, audit 15:14:32.

Mobile: mobile-dashboard 15:19:46, mobile-projects 15:19:47, mobile-project-new 15:19:49,
mobile-project-overview 15:19:50, mobile-project-settings 15:19:51, mobile-requests 15:19:52,
mobile-request-new 15:19:54, mobile-request-detail 15:19:56, mobile-request-diff 15:19:57,
mobile-request-plan 15:19:58, mobile-catalog 15:19:59, mobile-catalog-subnet 15:20:00,
mobile-catalog-instance 15:20:02, mobile-accounts 15:20:02, mobile-environments 15:20:03, mobile-users 15:20:04,
mobile-integrations 15:20:05, mobile-inventory 15:20:06, mobile-deployments 15:20:07, mobile-secrets 15:20:08,
mobile-audit 15:20:09.

Set C: 32 of its 42 files are byte-identical to set B (same sizes, same PNG bytes, so same pixels). The 10 that differ
are dashboard, projects, requests, integrations and audit (desktop and mobile). All 42 of set C were opened.

Run logs in set B's worktree (`work/pw-*-d5312ce.log`, 14:32 to 15:20): these are the logs the reviewer said were
missing. They are at commit d5312ce, which predates the fix. The reviewer looked only in the main checkout.

## 3. Page results (21 connected pages, desktop and mobile)

Result key: PASS = no Medium or higher item at page level. Low items are listed as notes. Set B is the primary set.
Set C column = result of the same page in the post-fix capture.

| # | Page | Desktop (set B) | Mobile 390 px (set B) | Set C (post-fix) |
|---|---|---|---|---|
| 1 | dashboard | PASS: KPI tiles, targets, recent requests, empty deployment runs; `dashboard.png` | PASS: targets and requests tables clip inside containers with "Scroll sideways"; `mobile-dashboard.png` | PASS (changed content: 54 open, 4 failed) |
| 2 | projects | PASS; note DEF-12 (selector truncates names); `projects.png` | PASS; `mobile-projects.png` | PASS |
| 3 | project-new | PASS; `project-new.png` | PASS; `mobile-project-new.png` | PASS (identical bytes) |
| 4 | project-overview | PASS; `project-overview.png` | PASS; `mobile-project-overview.png` | PASS (identical bytes) |
| 5 | project-settings | PASS; note DEF-03 (input font differs); `project-settings.png` | PASS; `mobile-project-settings.png` | PASS (identical bytes), DEF-03 remains |
| 6 | requests | PASS; note DEF-05 (IDs wrap); pager visible; `requests.png` | PASS; `mobile-requests.png` | PASS (changed content) |
| 7 | request-new | **FAIL, DEF-01 (Medium)**: Operation radios at x about 764, labels at x about 274, first radio at y 478 vs label y 497; `request-new.png` | **FAIL, DEF-01**: radio at y 1343 sits above label "Create a new resource" at y 1362; `mobile-request-new.png` | **FAIL, DEF-01 still present**: `request-new.png` identical bytes; `mobile-request-new.png` identical bytes |
| 8 | request-detail | PASS; progress, configuration, history, checks and plan pending states; `request-detail.png` | PASS; history clips with scroll cue; `mobile-request-detail.png` | PASS (identical bytes) |
| 9 | request-diff | PASS; "No code yet" empty state; `request-diff.png` | PASS; `mobile-request-diff.png` | PASS (identical bytes) |
| 10 | request-plan | PASS; "Plan review is not connected yet", no approve or reject buttons; `request-plan.png` | PASS; `mobile-request-plan.png` | PASS (identical bytes) |
| 11 | catalog | PASS; counts 3 / 1473 / 50 render; `catalog.png` | PASS; table clips with scroll cue; `mobile-catalog.png` | PASS (identical bytes) |
| 12 | catalog-subnet | PASS; note DEF-04 (internal IDs "M1", "task T3-01" in code preview); `catalog-subnet.png` | PASS; note DEF-09 (code block clipped at right edge, no cue); `mobile-catalog-subnet.png` | PASS with notes (identical bytes) |
| 13 | catalog-instance | PASS; "Temporary" banner and prompt builder render; `catalog-instance.png`. DEF-04 text ("D3", "phase B") is in the 10:10 file, not this one | PASS; `mobile-catalog-instance.png` | PASS (identical bytes) |
| 14 | accounts | PASS; note DEF-03 (input font differs); `accounts.png` | PASS; table clips with cue; `mobile-accounts.png` | PASS (identical bytes) |
| 15 | environments | PASS; `environments.png` | PASS; `mobile-environments.png` | PASS (identical bytes) |
| 16 | users | PASS; role selects and Remove buttons; `users.png` | PASS; `mobile-users.png` | PASS (identical bytes) |
| 17 | integrations | **FAIL, DEF-02b (Medium)**: agent `e2e-sim-agent` named in Active sessions and Session history with no "Simulated agent (test client)" label (C9-4, A9); `integrations.png` | **FAIL, DEF-02b**; `mobile-integrations.png` | **FAIL, DEF-02b still present**; status contradiction (DEF-02a) not present; `integrations.png` (set C) |
| 18 | inventory | **DEFECT, DEF-10 (Medium, Lead ruling needed)**: rows show "Deployed" and "Managed by Terraform" while the banners above say "nothing here is confirmed against AWS"; `inventory.png`. Note DEF-11 (last column clipped at card edge) | **DEFECT, DEF-10**; `mobile-inventory.png` | Identical bytes: DEF-10 still present |
| 19 | deployments | PASS; "not connected yet" and empty state; `deployments.png` | PASS; `mobile-deployments.png` | PASS (identical bytes) |
| 20 | secrets | PASS; pending and empty state, no values; `secrets.png` | PASS; `mobile-secrets.png` | PASS (identical bytes) |
| 21 | audit | PASS; allowed and denied rows, pager visible; `audit.png` | PASS; table clips with cue; `mobile-audit.png` | PASS (changed content) |

Count: **18 of 21 PASS** (with Low notes). **3 FAIL or DEFECT**: request-new (DEF-01), integrations (DEF-02b),
inventory (DEF-10).

Page-level horizontal scroll: none of the 21 mobile captures in set B or set C shows page-level overflow. Tables and
code blocks clip inside their containers. The exception is DEF-09 (code block clipped with no cue), which is
container-level.

## 4. Defects (IDs follow the reviewer where the defect already existed)

| ID | Severity | Blocks | Status on latest evidence | Evidence and steps |
|---|---|---|---|---|
| DEF-01 | Medium | T-C13 (page 7), T-C11 (label association on axe) | **Open.** Present in set A, set B and set C (post-fix) | Steps: open `/requests/new` at 1280 px and at 390 px. Expected: each radio sits beside its label. Actual: radios are far right (desktop x about 764) and vertically offset from labels. Evidence: set B `request-new.png`, set C `request-new.png` (identical bytes) and `mobile-request-new.png` |
| DEF-02a | Medium (as reported) | T-C13 (page 17), C9-4 | **Not reproduced in the latest capture.** Present only in set A (10:10): "Session active" beside "Disconnected" (`integrations.png`). Absent from set B and set C. Needs confirmation on the final head | Steps: open `/integrations` with a manual Cursor agent in session. Expected: session status and connection status agree. Actual in set A: contradictory. Set C: "Cursor agents" section is empty and "Active sessions" shows Connected |
| DEF-02b | Medium | T-C13 (page 17), C9-4 and A9 | **Open** in sets A, B and C | Steps: open `/integrations`. Expected: `e2e-sim-agent` shows the "Simulated agent (test client)" badge wherever it is named. Actual: no badge in Active sessions, Session history or Systems (`integrations.png` set B and C; `mobile-integrations.png`) |
| DEF-07 | Medium | Error-state evidence (T-C10, C8-3); not a connected page | **Open.** The two project and request not-found pages render unstyled, with no app shell or navigation | Steps: open `/projects/<unknown>` and `/projects/<id>/requests/<unknown>`. Expected: in-app Page not found state with navigation. Actual: `404: Project not found` and `404: Request not found` as default HTML (set C-web `404-project.png`, `404-request-with-project.png`). The styled in-app states are correct for an unknown route, an unknown catalog type and a soft 404 (`404-unknown-route.png`, `404-catalog-type.png`, `soft-404-request-no-project.png`) |
| DEF-10 | Medium (Lead to rule) | T-C13 (page 18); H1 direction: preserve Unknown and Not Verified status | **Open pending ruling.** Present in set B and set C | Steps: open `/inventory` on a project with a failed or partial discovery run. Expected: no resource marked Deployed until discovery verifies it (the page's own banner and status legend say so). Actual: rows show "Deployed" and "Managed by Terraform" with "Source OK" (`inventory.png` set B and C). Set A shows the empty state instead, so the populated state appeared in a later build |
| DEF-03 | Low | Visual consistency | Open | Input and select text uses a different system font from body text: `project-settings.png`, `accounts.png` (Default branch "main") |
| DEF-04 | Low | Copy for users | Open | Internal IDs in user-facing copy: `catalog-subnet.png` ("M1", "task T3-01"); set A `catalog-instance.png` ("database step (D3)", "phase B") |
| DEF-05 | Low | Scanability | Open | Request IDs break inside the link text: `requests.png` ("req-out-" / "tmy8ino7w519-2") |
| DEF-06 | Low | Mobile usability | Open | Full sidebar nav fills the first mobile screen: every `mobile-*.png` |
| DEF-08 | Closed | T-C8 | Superseded | 2026-12-28 `32-audit-refused.png` is not current. Current audit pages show `denied` rows (`audit.png` set B and C) |
| DEF-09 | Low | Mobile overflow cue | Open | Code block clipped at right with no visible scroll hint: `mobile-catalog-subnet.png` |
| DEF-11 | Low | Desktop table clipping | New | Last column ("Observed") of the inventory table is cut at the card edge at 1280 px with no visible scroll cue: `inventory.png` |
| DEF-12 | Low | Scanability | New | Project selector truncates names ("E2E C10 empty my8gs4y8"): `projects.png` |

Test-log defects (not visual, but they block T-C8 and T-C9 evidence): in set B's `pw-desktop-d5312ce.log` and
`pw-mobile-acceptance-d5312ce.log`, four audit tests fail: `t-c8-audit-forbidden`, and three in `t-c9-audit-auditor`
("the outcome filter", "action, request code and date filters", "an auditor sees the audit events"). Each fails
with `Expected: "e2e-requester"` or `"e2e-auditor"`, `Received: "e2e-admin"` at `expect((await me.json()).login)`. This is
the test-identity binding problem, not a page defect. It needs its own fix and a rerun.

## 5. Automated evidence in set B's logs (commit d5312ce, before the fix)

- `pw-desktop-d5312ce.log`: 41 passed, 4 failed (the audit tests above). T-C10 states pass (empty, loading, API
  unreachable error). T-C7 outage recovery passes. T-C11 (desktop): 21 pages each "200, no axe violations" pass.
- `pw-mobile-tagged-d5312ce.log`: "T-C11/T-C12 @mobile: every connected page at 390 px has no axe violations and no
  sideways page scroll" passes.
- `pw-mobile-acceptance-d5312ce.log`: 12 passed, 4 failed (the same audit tests).

These results are real but stale: they predate 7ed9f75 and 17eaebe, and they cover the layout before DEF-01 and
DEF-02 changed. The axe pass at d5312ce means DEF-01 was not an axe violation at that commit. It does not prove the
label is correct now.

## 6. Stale-evidence list

- Set A (main checkout, 10:10): stale. Predates the fix. Used only for the reviewer-claim check.
- Set B (tl-d10-base, 15:13 to 15:20): stale for DEF-01 and DEF-02 (predates 7ed9f75 at 15:58 and 17eaebe at 15:59).
  Valid as evidence of the pre-fix state only.
- Set B pw logs at d5312ce: stale for all items (commit predates the fix).
- Older 2026-12-28 batch (`work/screenshots/01` to `36`, `m1` to `m3`): stale, and the not-found row is there only as
  unstyled default pages (see DEF-07).
- Set C-web 404 pages: current (16:05) but show DEF-07.
- Set C (16:05): **current.** It is newer than 17eaebe. DEF-01 and DEF-02b reproduce in it. DEF-02a does not.
  Its served build is not verified, so a fresh run from the final head is still needed.

## 7. What T-C13 requires and what is still missing

T-C13 (from `.claude/tasks/02c-stage-c-frontend-integration.md`): "Screenshots of every connected page, looked at by
the assistant. Stored in `work/screenshots/` (git-ignored)."

Met: all 42 files of set B were opened. All 42 of set C were opened (32 byte-identical to set B).

Not met:
1. A current run on the final integrated head with a verifiable run identity. No set after 17eaebe has a matching
   log or commit ID.
2. DEF-01 (radio alignment) fixed in a current capture.
3. DEF-02b (simulated agent label, C9-4) fixed and visible in every place an agent is named.
4. DEF-07 fixed: styled not-found and error pages for project and request routes.
5. DEF-10 ruled on by the Lead, and the inventory status rule confirmed against H1.
6. Loading and error states captured for connected pages (T-C10): no loading or error screenshot exists in any set.
   The T-C10 log results exist only at d5312ce.
7. Refused and forbidden audit state (T-C8): no current screenshot. The forbidden test fails on identity binding.
8. Reconnecting state (T-C7): not captured.
9. Axe output for T-C11 (desktop and 390 px) on the final head. Only the d5312ce log exists, and it is stale.
10. Page-level mobile scroll (T-C12) on the final head. Only the d5312ce log exists, and it is stale.

Not checked: the 16:05 worktree's served build (cannot run git there), the mobile captures of the 16:05 set beyond
those listed in section 2, and anything outside the 21 pages and the not-found routes.

## 8. Recommended retest order

1. Fix DEF-01 and DEF-02b in the web app. Fix DEF-07 styling. Lead to rule on DEF-10.
2. Fix the audit identity binding so T-C8 and T-C9 can run (test-stack issue).
3. Capture the full set on the final integrated head with the commit SHA and the Playwright log recorded in `work/`.
   Include the loading, error and forbidden states.
4. Run axe at desktop and 390 px and record the output file path.
5. QA re-views the new set and closes T-C13 only if every row of section 3 is PASS.
