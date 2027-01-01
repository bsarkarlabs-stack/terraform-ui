# Inherited gaps: what the previous team left (checked against commits and source)

Scope: the committed tree at `dev` 9e2349c (this worktree). Cross-checked: `status.md`, `TASKS.md`, `PLAN.md`,
`GAP_REVIEW.md`, `docs/GAP_REVIEW.md`, `docs/TASK_REGISTER.md`, `docs/TESTING_BACKLOG.md`, `docs/XFAIL_REGISTER.md`,
`docs/INTEGRATION.md`, `docs/LOCAL_TEST_GUIDE.md`, `docs/WIZARD_STATUS.md`, `docs/handoff/LAPTOP_2_HANDOVER.md`,
`api/app/feature_flags.py`, the routers and pages that the flags gate, and `git log` for each item.
Not read line by line: the other markdown files (for example `docs/EVIDENCE.md`, 1460 lines, and `docs/CHECKPOINT.md`).
Their status claims were checked only where a committed file could confirm or refute them.

## Corrections to the written status

- The registry holds **19 feature flags**, not 16. `api/app/feature_flags.py` is the source of truth.
- `status.md` (2026-12-31) says K04, J02 and K05 are not built. Commits show otherwise: K04 `5a34e95`, K05 disconnect
  `9c3a2c2`, J01 lifecycle `c3e03a8`. The status text is stale for those items.
- `status.md` says "C-F VERIFIED 0/19" and "F04 not VERIFIED". These are governance states, not code states. They are
  not changed here. Formal acceptance remains the owner's and Naina's call.

## Feature flags (state per flag)

Columns: **gate** = where the flag is enforced (API `require_feature` or handler check; web `featureEnabled`).
**Tests** = committed test files that name the flag or its route (a count of 0 means no test file names it, not that no
test covers the route). **Browser** = committed Playwright specs that exercise it, and whether they run or are `fixme`.

| Flag | Task | Gate | Route/page reachable | Tests | Browser | State |
|---|---|---|---|---|---|---|
| secret_input | I03 | API `secrets_api`; web `secrets` page | yes (flag on) | 1 | `stages/i/secrets-no-echo` 1 active | Built. Redaction bypass open in Zoya's review (owner Sana) |
| token_rotation | I03 | API `secrets_api` | API only; web reads the flag, no UI | 2 | none | Partial (no web UI) |
| connection_tests | K03 | API `connections_api` (4 routes); web accounts, onboarding | yes | 4 | `stage-k-onboarding-forms` 14 active, 8 fixme | Built, simulated. Test gaps per Zoya (owner Sana) |
| project_activation | K04 | API `project_activation_api` (preview, activate); web activation page | yes | 1 DB test (`test_k04_activation_tenant_isolation`) | none | Built (`5a34e95`). Browser not run. Fixture/routable rules pending Kavya review |
| ec2_pilot | H02 | API `projects_ec2_pilot_api`; web ec2-pilot page | yes | 2 | `pilot-scenarios` 6 fixme | Built. Browser path not run |
| subnet_pilot | H01 | API handler check in `subnets.py` (404 when off); web subnet-pilot components | plan route on; UI component only | 1 | `pilot-scenarios` 6 fixme | Partial. Browser path not run; check the page mounts the component |
| validation_feedback | F06 | web only (`validation-feedback-flag.ts`) | yes | 8 | none | Waits on C02 (status.md). Not built end to end here |
| cursor_context_panel | E02 | API `main.py` include; web agents and request pages | yes | 1 | none | Built. MCP/Cursor area, owner: main developer |
| plan_and_approval | G02 | API `approvals_api`; web plan, diff, runs pages | yes | 0 named | `approval-decisions` 7 fixme | Built. Browser not run. G04 review pages are here |
| simulated_apply | G03 | API `runs_api`; web plan and run pages | yes | 3 | `apply-status` 4 fixme | Built (simulated). Browser not run |
| background_runs | J01 | API `background_runs_api` (queue, run, cancel); service in `executor_bounded` | API only, **no web page** | 4 | none | **Partial**: backend lifecycle built (`c3e03a8`), UI not built |
| oidc_sign_in | J02 | API `identity_fake_api`; web sign-in page | yes (fake OIDC only) | 3 | `client-onboarding` 3 fixme | Partial. No real IdP (dummy integration); browser not run |
| client_lifecycle | J02 | API `client_lifecycle_api` | API only, **no web UI** | 1 | `client-onboarding` 3 fixme | Partial (API only) |
| agent_recovery | E04 | API `agents_api`; web request page and recovery panel | yes | 0 named | none | Partial. Read-only panel, browser not run |
| onboarding_edit | K05 | API `onboarding_edit_api` (DELETE disconnect); web onboarding page and `OnboardingDisconnect` | yes | 1 (`test_stage_k05_disconnect`) | stage-k forms (partial) | Built (disconnect). Edit/rollback UX partial per `status.md`. Browser not run for disconnect |
| onboarding_connections | K01 | web onboarding page and `ConnectionRefsPanel`; uses connection routes | yes | 0 named | stage-k forms | Built (UI) |
| project_wizard | K00 | API `project_drafts_api`; web wizard pages | yes | 3 + DB tests | none | Built. No browser run. Create path atomic (`53866b9`, `0c14a4f`); reviewer owns the create tests now |
| workspace_mode | D6 | API `source_registry_api`; web agents page | yes | 5 | none | Built. Workspace files owned by main developer |
| aws_profile_status | C3 | API `aws_profile_api`; web accounts page | yes | 0 named | none | Built (local file only). Browser not run |

Flags off by default (D-035). Every flag is off unless set in `SBE_FEATURE_FLAGS`.

## Inherited items (H03, J01, K04, K05, G04, H01, H02)

| Item | State | Evidence | Next action |
|---|---|---|---|
| **H03** shared security-group pilot | **Not built in the committed tree.** No route, page or flag. | `git ls-files` has no `shared_sg` file. The main checkout has an **uncommitted** `api/app/services/shared_sg_pilot.py` and `api/tests/unit/test_stage_h03_shared_sg.py` (another agent's work). | Do not duplicate. Wait for the owner to commit. Then add the route and page (needs an owner decision on the flag name; none is registered). |
| **J01** background-run UI | API built (`c3e03a8`); **no web page** | `background_runs_api.py` has GET/POST background-job, run and cancel. No web file calls `background-job`. | Build the page. Placement is not decided; if it goes under request pages, which the coordinator owns, **ask first**. |
| **K04** activation UI | Built end to end (`5a34e95`) | API preview and activate behind `project_activation`; web activation page and project link. No browser test. | Browser spec needed. Owner decision pending Kavya review of the rules. |
| **K05** disconnect UI | Built (`9c3a2c2`); edit/rollback partial | DELETE `/api/v1/projects/{slug}/onboarding-connections/{kind}/{label}` behind `onboarding_edit`; `OnboardingDisconnect` on the onboarding page. | Browser spec for disconnect. Edit rollback UX per `status.md` is partial. |
| **G04** review pages | Pages exist (plan, diff, run detail); browser not run | `web/app/requests/[id]/plan`, `diff`, `runs/[operationId]`. `approval-decisions` spec: 7 fixme. | Browser run of the fixme specs. Request pages are coordinator-owned: **ask first**. |
| **H01** subnet pilot browser path | Plan route and components built; browser path **not run** | `pilot-scenarios.spec.ts`: 6 fixme, 0 active. | Make the spec run and pass on a local stack. |
| **H02** EC2 pilot browser path | Route and page built; browser path **not run** | Same spec file, same 6 fixme tests. | Same as H01. |

## Other open items from the written record (not re-verified here)

- Real Cursor IDE testing: pending until quota (owner instruction). Simulated MCP results are not Cursor verification.
- Formal C-F acceptance 0/19 and F04 not VERIFIED (`status.md`, 20:55 entry). Owner and Naina decide.
- Laptop 2 is paused by the owner (`status.md`). Its handover file is not edited here.
- Host unit suite on dev: 44 failures in the sweep I ran on this tree. Most predate my change (queue races, submission
  rules, memory store, stage E, stage I, stage K02). A clean export of dev showed the same failures.
- `docs/XFAIL_REGISTER.md` lists strict xfail markers. One (`T-SI-15`, CSP) XPASSes when `web/` is present, so its
  marker is stale. Owner to review.

## Next steps (proposed order, each one small commit with explicit paths)

1. Browser spec for K04 activation and K05 disconnect (web e2e, local stack). No ownership conflict.
2. H01/H02 pilot browser specs: un-fixme and run. Needs a local stack, so the coordinator or reliability owner should start it.
3. J01 web page placement is not decided; G04 browser run touches request pages (coordinator-owned). Ask the coordinator first.
4. H03: wait for the main checkout's uncommitted work to be committed by its owner, then integrate.
5. Update `status.md` for the stale K04, J02 and K05 lines. Owner decision: that file is a governance record.
