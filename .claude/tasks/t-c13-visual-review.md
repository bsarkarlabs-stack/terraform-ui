# T-C13 visual and accessibility review of the Stage C screenshots

Status: partial. 17 of 18 Stage A page rows have screenshots from the latest run and were reviewed. The not-found and
error row has no screenshot from that run. Browser acceptance for T-C11 (axe) and T-C12 (page-level horizontal scroll)
cannot be decided from screenshots and remain unverified.

Branch: `agent/senior/t-c13-visual-review`, based on `tl/d10-base-merge` (commit 9b5cd6f). This file is the only change.
No application code was changed. The shared E2E stack (ports 13000 and 18000) was not run.

## Evidence used

- Screenshot folder: `work/screenshots/` in the main checkout (git-ignored, not in this worktree).
- Latest run set: files dated 2026-12-29 10:10 to 10:11. It has 21 named desktop files and 21 `mobile-*` files (42 total).
  Every desktop and mobile file of this set was opened and read.
- Older set, dated 2026-12-28 21:45 to 21:46, numbered `01` to `36`, and `32-audit-refused.png`. Used only for the
  not-found row, marked as older evidence.
- Playwright logs named in the task (`pw-desktop-d5312ce.log`, `pw-mobile-acceptance-d5312ce.log`,
  `pw-mobile-tagged-d5312ce.log`): NOT FOUND in `work/`. A file search of `work/` returned no `pw-*` files. The commit
  `d5312ce` could not be checked from this worktree, because git commands against the main checkout are refused for
  this agent. The run identity of the screenshot set is therefore not confirmed.

## Page review (18 Stage A rows, latest run)

Result key: PASS = no defect at the level of the page; LOW notes are listed in the defect table. DEFECT = at least one
Medium or higher item. MISSING = no screenshot in the latest run.

| # | Page (routes) | Desktop evidence | Mobile evidence | Result | One line of evidence |
|---|---|---|---|---|---|
| 1 | Dashboard `/` | work/screenshots/dashboard.png | work/screenshots/mobile-dashboard.png | PASS | KPI tiles, targets, recent requests and empty deployment-runs state all render; Pending pills readable. |
| 2 | Projects `/projects`, overview `/projects/[id]`, create project | projects.png, project-overview.png, project-new.png | mobile-projects.png, mobile-project-overview.png, mobile-project-new.png | PASS | List, overview and create form render with no overlap; the forbidden state is not captured in this set. |
| 3 | Project settings `/projects/[id]/settings` | project-settings.png | mobile-project-settings.png | PASS (LOW notes) | Form and Save button render; inputs use a different system font than the page text (DEF-03). |
| 4 | AWS accounts `/accounts` | accounts.png | mobile-accounts.png | PASS (LOW notes) | Empty state, add forms and repository form all visible; input font differs (DEF-03). |
| 5 | Environments `/environments` | environments.png | mobile-environments.png | PASS | Target table renders; mobile table clipped at the right with a "Scroll sideways" hint (container scroll). |
| 6 | Resource catalog `/catalog`, `/catalog/[type]`, `/catalog/subnet` | catalog.png, catalog-instance.png, catalog-subnet.png | mobile-catalog.png, mobile-catalog-instance.png, mobile-catalog-subnet.png | PASS (LOW notes) | Counts (3 enabled, 1473 discovered, 50 blocked) and both type forms render; internal task IDs in copy (DEF-04). |
| 7 | New change `/requests/new` | request-new.png | mobile-request-new.png | DEFECT (MEDIUM) | Operation radio buttons sit far right of their labels, so the labels and radios do not line up (DEF-01). |
| 8 | Change requests `/requests` | requests.png | mobile-requests.png | PASS (LOW notes) | 22 rows fit; request IDs wrap across two lines (DEF-05). Pager controls not visible (unverified). |
| 9 | Request detail `/requests/[id]` | request-detail.png | mobile-request-detail.png | PASS | Progress, configuration, history and the pending checks and plan states render; history clipped with a scroll hint on mobile. |
| 10 | Diff `/requests/[id]/diff` | request-diff.png | mobile-request-diff.png | PASS | Changed-file table and the diff block render; the added line is readable. |
| 11 | Plan `/requests/[id]/plan` | request-plan.png | mobile-request-plan.png | PASS | "Plan review is not connected yet" pending state is shown; no approve or reject buttons. |
| 12 | Inventory `/inventory` | inventory.png | mobile-inventory.png | PASS | Pending state and status meanings render; no resource rows and no deployed marks. |
| 13 | Deployments `/deployments` | deployments.png | mobile-deployments.png | PASS | "Deployments are not connected yet" and the empty state render. |
| 14 | Integrations `/integrations` | integrations.png | mobile-integrations.png | DEFECT (MEDIUM) | An agent row shows Session "active" next to a "Disconnected" pill, and no "Simulated agent (test client)" badge is shown (DEF-02). |
| 15 | Secrets `/secrets` | secrets.png | mobile-secrets.png | PASS | Pending state and empty state render with no secret values. |
| 16 | Users and roles `/users` | users.png | mobile-users.png | PASS (LOW notes) | Member row, role select, Remove button and add-member form render; input font differs (DEF-03). |
| 17 | Audit log `/audit` | audit.png | mobile-audit.png | PASS (LOW notes) | Filters and the event table render; the refused-outcome state is not in this set (see unverified). |
| 18 | Not found and error pages | NONE in latest run | NONE | MISSING | No latest-run screenshot. The 2026-12-28 batch has `33-not-found-request.png`, `34-not-found-project.png` and `35-not-found-type.png`. These are unstyled default HTML (no app shell or banner); see DEF-07. |

Counts: PASS 15 (rows 1 to 6, 8 to 13, 15 to 17), DEFECT 2 (rows 7 and 14), MISSING 1 (row 18). Total 18.

## Defect list

| ID | Severity | Page / file | Evidence (one line) | Requirement |
|---|---|---|---|---|
| DEF-01 | Medium | New change: work/screenshots/request-new.png and mobile-request-new.png | Operation radios (x about 764 on desktop) are separated from their labels, so a user cannot tell which radio is which option. | Accessibility and label association; check with axe (T-C11). |
| DEF-02 | Medium | Integrations: work/screenshots/integrations.png and mobile-integrations.png | Row "e2e-agent, manual_ide, Session active" shows a "Disconnected" pill, and there is no "Simulated agent (test client)" badge. | A9 and C9-4 (simulated label in every place an agent is named). |
| DEF-03 | Low | Project settings, AWS accounts, Users and roles, Project create, catalog form: project-settings.png, accounts.png, users.png, project-new.png, catalog-instance.png | Input and select text uses a different system font from the page body. | Visual consistency. |
| DEF-04 | Low | Resource catalog forms: catalog-instance.png, catalog-subnet.png | User-facing copy shows internal IDs: "database step (D3)", "phase B", "task T3-01", "M1". | Copy for users. |
| DEF-05 | Low | Change requests: requests.png and mobile-requests.png | Request IDs break inside the link text ("req-" on one line, the hash on the next). | Scanability. |
| DEF-06 | Low | All mobile pages (e.g. mobile-dashboard.png) | The full sidebar nav is shown above the content and fills most of the first screen, so page content starts well below the fold. No layout break. | Mobile usability. |
| DEF-07 | Medium if still present (older run only) | Not-found pages: 33-not-found-request.png, 34-not-found-project.png, 35-not-found-type.png (2026-12-28) | Pages render as unstyled default HTML with no app shell, navigation or banner. | Error states (T-C10, C8-3). Re-capture needed in the latest build. |
| DEF-08 | Low (superseded) | 32-audit-refused.png (2026-12-28) | Shows the older "MOCK DATA" banner and a "claim.refused" row. This is not the current audit page. | Re-capture the 403 and refused state (T-C8). |
| DEF-09 | Low | Mobile catalog subnet: mobile-catalog-subnet.png | The main.tf code block and the preview header are clipped at the right edge with no visible scroll hint. | Mobile overflow cue (T-C12). |

## Still unverified (not passed)

- T-C11 axe scan (desktop and 390 px): no axe output is in the evidence. DEF-01 and DEF-03 are likely axe findings
  but are not confirmed.
- T-C12 mobile page-level horizontal scroll: the mobile captures show no page-level overflow. Tables and code blocks
  clip inside their containers, most with a "Scroll sideways" hint (DEF-09 is the exception). A page width measure is
  needed, and it is not in the evidence.
- T-C10 loading, empty and error states: empty states are visible (accounts, secrets, deployments, inventory). No
  loading state and no error state are captured in the latest run. The not-found row is missing (row 18).
- Refused and 403 audit state (T-C8): not in the latest set.
- Pager on Change requests: only page 1 is shown, so paging is not verified.
- Reconnecting and recovered state (T-C7): not captured.
- The three Playwright logs are not in `work/`, so the run identity (`d5312ce`) and the pass or fail counts of the
  latest full run are unverified.

## Recommended next steps (owner of each item to decide)

1. Re-capture row 18 (not-found and error pages) in the latest build, with desktop and mobile widths.
2. Fix or accept DEF-01 and DEF-02 (both Medium) before T-C13 closes. DEF-02 is an A9 requirement.
3. Run axe on the connected pages (T-C11) and record the output file path.
4. Put the three Playwright logs in `work/` or record their location, so the run can be confirmed.
