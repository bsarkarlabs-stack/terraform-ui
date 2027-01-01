# SBE platform: user manual

This manual covers every feature in the approved project plan (TASKS.md, phases R, A to K and Z). Each feature shows its status. The status comes from the task register (docs/TASK_REGISTER.md) and the evidence log (docs/EVIDENCE.md), as of commit `f470383`. If a status here disagrees with the register, the register wins and this manual is out of date.

## How to read the status

| Mark | Meaning |
|---|---|
| **USABLE** | Works on localhost, and the register shows a QA PASS on a recorded revision |
| **BUILT, NOT VERIFIED** | Code exists and host tests pass, but there is no independent QA PASS on localhost or in the database |
| **FAIL** | An independent QA run failed. Do not rely on it |
| **FLAG OFF** | Built, but hidden until its feature flag is turned on |
| **PLANNED** | Not built yet, or only a stub |
| **NOT RECORDED** | The register has no status for it |

A feature marked USABLE is still a local, simulated result. Nothing in this platform runs a real Terraform apply, a real AWS call, a real Cursor or a real identity provider.

## 1. Getting started

### 1.1 Start and check the app

- Web: `http://localhost:3000`
- API health: `http://localhost:8000/health` should return `{"status":"ok"}`
- Feature list: `http://localhost:8000/api/v1/features` shows each flag as true or false.

The local stack is rebuilt every 5 minutes from the latest commit. A new build may take a few minutes to appear.

### 1.2 Feature flags

Flags are set in the local, git-ignored `.env` as `SBE_FEATURE_FLAGS=<comma list>`. Changing them needs an API restart. The repo default is all off. The code defines 19 flags: the original 16, plus `workspace_mode`, `project_wizard` and `aws_profile_status`, added later. The local stack has all 19 on. A flag only shows or enables its feature. It never turns off a security check.

| Flag | Feature |
|---|---|
| `secret_input` | Secret reference input (K03/I03) |
| `token_rotation` | Token rotation (I03) |
| `connection_tests` | Simulated connection tests (K03) |
| `project_activation` | Project activation (K04) |
| `ec2_pilot` | EC2 pilot (H02) |
| `subnet_pilot` | Private subnet pilot (H01) |
| `validation_feedback` | Correction feedback panel (F06) |
| `cursor_context_panel` | Cursor context panel (E02) |
| `plan_and_approval` | Plan review and approval (G02, G04) |
| `simulated_apply` | Simulated apply (G03) |
| `background_runs` | Background runs (J01) |
| `oidc_sign_in` | Local sign-in (J02) |
| `client_lifecycle` | Second client and offboarding (J02) |
| `agent_recovery` | Recovery timeline (E04) |
| `onboarding_edit` | Onboarding edit and disconnect (K05) |
| `onboarding_connections` | Connection references (K03) |

### 1.3 Sign in

Open `http://localhost:3000/sign-in`. The local owner account signs in with the local login form (`oidc_sign_in` must be on). Sign-in sets an HTTP-only session cookie. Use **Sign out** to clear it.

Status: **USABLE** for the local owner. Sign-in lookup against the database has not been run in a container: **BUILT, NOT VERIFIED** for the database path.

### 1.4 Roles

Each project has its own roles. The three named roles are:

- **Admin:** can save, change and disconnect references, approve plans and create enrollment codes.
- **Requester:** can create and modify requests.
- **Auditor:** read only.

Direct URLs are checked too: a requester who types an admin page address is refused. Status: **BUILT, NOT VERIFIED** on localhost. The protected-page test (C03) has a host-level PASS, not a browser run.

## 2. Phase R: prerequisites

| Task | Feature | Status |
|---|---|---|
| R01 | Inventory of the local repo, branches and worktrees | VERIFIED (a0931c4) |
| R02 | Review of earlier decisions and conflicts | Open. Evidence committed (`baaccfe`); Naina's verdict pending |
| R03 | Windows and Docker prerequisites | PASS with gaps. Not VERIFIED until the record has a SHA and a command |
| R04 | Test baseline | Open |
| R05 | Map of reported failures to tasks | Open |
| R06 | Agent and skill check, and the 20-minute alignment review | Open. First timer firing not recorded |

## 3. Phase A: dashboard, projects and forms

| Task | Feature | How to use | Status |
|---|---|---|---|
| A01 | Dashboard, project navigation, inventory, catalog, settings, requests, code and plan screens | Use the top navigation: Dashboard, Requests, Inventory, Environments, Settings | Page loads on localhost. QA **open** (A01 not recorded as verified) |
| A02 | EC2, subnet and security-group forms with a typed review screen | `New change` in navigation (`/requests/new?project=<slug>`) | **FAIL** on the browser run. Fix committed (`d04b103`); rerun pending |
| A03 | Keyboard, focus and desktop layout in forms | Use Tab through a form; focus should land on the right field | **FAIL** on the earlier run; retest on localhost pending |

Desktop only (mobile is out of scope for this release).

### 3.1 Create Project wizard (K00, flag `project_wizard`)

With the flag on, **Projects** shows **Saved drafts** and **Create project** (platform admins). Create project opens the nine-step wizard at `/projects/wizard/new`. With the flag off, Create project opens the one-form page `/projects/new`. Drafts are saved at each step and are private to their creator.

| Step | Title | What the platform checks | Status |
|---|---|---|---|
| 1 | Project information and mandatory tags | Slug, name, tag values, fixed values | DONE (host tests) |
| 2 | Git repository and branch | Provider, https URL on the provider host, branch names. Local source picker | DONE for the URL and branch rules. Provider sync NOT BUILT (no provider access). Only GitHub repositories are stored on create |
| 3 | Cloud account integration | Free-text note only. Accounts are attached on `/accounts` after creation | PARTIAL |
| 4 | Environments | Names stored only | PARTIAL: not checked, not mapped to targets |
| 5 | Terraform configuration and code discovery | Folder rules. Stack folders are listed from the linked local source (read only) and can be picked | DONE (local source) |
| 6 | Cursor and MCP | Intent only. MCP is switched on from the Agents page | PARTIAL |
| 7 | Team and access | Admin names stored as text. Access is granted after creation | PARTIAL |
| 8 | Automation and governance | One approval flag stored | PARTIAL |
| 9 | Review and validation | Per-step status and blocking issues. Create only when every validated step passes | DONE |

A created draft becomes read-only and links to the project. A browser run of the wizard has not been done.

## 4. Phase B: database, requests and recovery

| Task | Feature | Status |
|---|---|---|
| B01 | Database schema and migrations | QA PASS partial. VERIFIED withheld: the 0009 inspection and ORM consistency cases have not run on PostgreSQL |
| B02 | Default-deny identity and roles | Own tests PASS. Withheld until B01 is verified |
| B03 | One request path for portal and Cursor, idempotent writes | **VERIFIED** (D-042, 2026-12-31) |
| B04 | Atomic claim, lease and audit | QA PASS partial. Withheld: rollback case added (`9a036ab`), not yet re-run |
| B05 | Heartbeat, expiry and recovery on startup | Own tests PASS. Withheld until B04 is verified |
| B06 | Replayed live events and immutable history | **VERIFIED** (D-042, 2026-12-31) |
| B07 | Compose boot and restart | Built. Container run pending |

Recovery on startup (B05) runs only when `background_runs` is on.

## 5. Phase C: live dashboard and request flow

| Task | Feature | How to use | Status |
|---|---|---|---|
| C01 | Field validation, malformed-input rules | Enter a bad value in a form and check the message | QA PASS, VERIFIED withheld (depends on A02 and B03) |
| C02 | Dashboard create, modify, claim and live status | Create a request, watch its status update without reload | **FAIL** on 6 cases (two runs). Fix pending a clean rerun |
| C03 | Protected pages and direct URLs | Try each page as each role | Built. Host PASS, browser run pending |
| C04 | C acceptance evidence | Internal | Not started |

## 6. Phase D: discovery and inventory

| Task | Feature | How to use | Status |
|---|---|---|---|
| D01 | Read-only discovery of resources, with paging | `/inventory` | **VERIFIED** (D-042, 2026-12-31) |
| D02 | Classification of changes: configuration only, managed, import | Open a change on a resource and read its classification | QA PASS (VERIFIED withheld) |
| D03 | Selectors bound to real target data | Pick VPC, subnet or security group in a form | Built. Container runs passed on `2e41d07`; waits for A02 browser QA |
| D04 | Inventory refresh with provenance and errors | Refresh the inventory and read the source and any error | QA PASS (Ritu, 878205d), VERIFIED withheld: current hash changed since |
| D05 | Closure of D | Internal | Waiting on D04 and C04 |

## 7. Phase E: Cursor and MCP

Cursor is the only tool that writes Terraform. The platform never writes it.

| Task | Feature | How to use | Status |
|---|---|---|---|
| E01 | MCP server and tools (14 tools) | `http://localhost:8000/mcp/` with the bearer token. Without it: 401 | Targeted PASS (T-C15); VERIFIED withheld |
| E02 | Cursor context panel on a request | Open a request; the **Cursor context** section shows read-only context | API checked (200 on localhost). UI check pending. Flag on |
| E03 | Verified workspace binding for diffs | Internal. Used by Cursor submissions | Built (`23d8bab`). Waits for E02 QA |
| E04 | Recovery timeline after simulated agent loss | Open a request; the **Recovery timeline** section shows the timeline | API checked (200). UI basic. Flag on |

**Connect Cursor** is on the Agents page (`/agents?project=<slug>`, flag `cursor_context_panel`). A project admin creates the enrollment code there. The live Cursor connection is not tested: no real Cursor is available. See docs/CURSOR_INTEGRATION_TEST.md.

## 8. Phase F: validation and promotion

| Task | Feature | Status |
|---|---|---|
| F01 | Checks on paths, sizes, stacks and forbidden content, before init | QA PASS 17:10, re-run needed (no hashes recorded) |
| F02 | Isolated validator with an offline provider mirror | **VERIFIED** (D-042 restore, 2026-12-31) |
| F03 | Check-only format, TFLint, Trivy, offline validate | QA PASS, restore after the F01 re-run |
| F04 | One response shape and bounded correction feedback | Built. Re-QA pending on `d5940b5` |
| F05 | Local Git promotion, base checks, locking | QA PASS. Re-run needed (hash change) |
| F06 | Progress, validation report, corrected submission, branch panel | Panel on the request page with `validation_feedback` on. **Not checked**: needs a request with a failed validation |

## 9. Phase G: plans, approvals and simulated apply

| Task | Feature | Status |
|---|---|---|
| G01 | Offline source promotion and dispatch contract | QA PASS, VERIFIED withheld |
| G02 | Plan saving, independent policy, approval binding | Built. Database route not run in a container. Flag `plan_and_approval` |
| G03 | Simulated apply, serialised, with audit | Built. Apply accepts only database approvals and refuses a replay. Database run pending. Flag `simulated_apply` |
| G04 | Code, plan, rejection, retry and run review pages | Built. Pages exist: plan page (`/requests/<code>/plan?project=`). Approval only after a plan exists |

The apply never changes real infrastructure. It records a simulated result only.

## 10. Phase H: pilots

| Task | Feature | Status |
|---|---|---|
| H01 | Private subnet pilot (synthetic UAT network) | Plan route built. Flag `subnet_pilot`. Database flow test written, not run |
| H02 | EC2 pilot (synthetic existing VPC) | Eligibility route and page built. Flag `ec2_pilot`. Browser and database runs not done |
| H03 | Shared security-group pilot and separate import mapping | Service and tests written (42 passed). **No page yet** |

## 11. Phase I: security and hardening

| Task | Feature | Status |
|---|---|---|
| I01 | Strict headers and a nonce for every script (CSP) | Nonce fix committed (`45869af`). Localhost shows 20 of 20 scripts with a nonce. Container run pending |
| I02 | Database roles, RLS and audit immutability | Partly covered by B tests. Database run pending. **Two-process safety (I02-B) waits for F04 to close** |
| I03 | Secret references, rotation, redaction | Screening and redaction built (`87da018`). Static FAIL on one redaction case, fix in progress |
| I04 | Whole-platform security review | Waiting on I01 to I03 |

## 12. Phase J: background runs and second client

| Task | Feature | Status |
|---|---|---|
| J01 | Bounded background executor (retries, limits, cancel) | Service and first slice built. Flag `background_runs`. Persistence and UI not complete |
| J02 | Local sign-in, client offboarding, managed database policy | Sign-in page and session cookie built (flags `oidc_sign_in`, `client_lifecycle`). Database lookup and offboarding not run |

## 13. Phase K: onboarding

| Task | Feature | How to use | Status |
|---|---|---|---|
| K01 | Onboarding draft save and conflict check | `/onboarding` | Laptop 2 pushed `13f0266`. Laptop 1 QA not started |
| K02 | Target, branch, backend and stack mapping | `/environments` mapping view | **FAIL** (static): stack creation can race. Fix pending |
| K03 | Connection references (scoped, simulated tests) | `/onboarding?step=connect&project=<slug>`: the Connection references panel. Save, Test, Retry | Built (`16e0763`). Flags `onboarding_connections` and `connection_tests` on. Browser check pending |
| K04 | Project activation and role checks | Project activation page | Built (`5a34e95`, `63e9e61`). QA open |
| K05 | Edit, rollback, disconnect, recovery | On the Connect step: **Disconnect**, then confirm | Built (`924aae4`). Flag `onboarding_edit`. Browser check pending |

## 14. Phase Z: release

| Task | Feature | Status |
|---|---|---|
| Z01 | Reconciliation of every stage | Not started |
| Z02 | Full local suite, real PostgreSQL, browser | Not started |
| Z03 | Publish the verified candidate | Not started. No push to `main` without the promotion gates |
| Z04 | Fresh checkout test and final report | Not started |

## 15. End-to-end workflows

### 15.1 Make a change request (portal)

1. Sign in. Open `New change` (`/requests/new?project=<slug>`).
2. Fill in the form. Review the typed summary.
3. Submit. The request appears in the list. Its status updates live.

Status: **FAIL** on the browser run (A02, C02). Re-test after the CSP fix on localhost is pending.

### 15.2 Work the change from Cursor

Blocked until the enrollment screen exists. See docs/CURSOR_INTEGRATION_TEST.md. Once connected: claim the request, edit the code, submit the diff, read the validation result.

Status: **PLANNED** for the live Cursor run. Each MCP tool is built and tested through the tool interface only.

### 15.3 Validate and correct

1. A submitted diff is validated.
2. A failed validation shows the correction feedback (F06).
3. Correct in Cursor and submit again.

Status: **FLAG OFF** by default; on locally. **Not checked** on localhost (no failed-validation request yet).

### 15.4 Plan, approve and apply (simulated)

1. Open the plan page: `/requests/<code>/plan?project=<slug>`.
2. Approve or reject. Approval needs a saved plan.
3. Run the simulated apply. The result is recorded in the audit trail.

Status: **BUILT, NOT VERIFIED**. Database approval and apply runs are pending.

### 15.5 Onboard a project

1. Create the project: the wizard (section 3.1, `/projects/wizard/new`) when `project_wizard` is on, else `/projects/new`. The wizard stores the GitHub repository on create; environments are not turned into targets, so map them on `/environments` (step 2).
2. Map targets, branches, backends and stacks (`/environments`).
3. Save connection references and test them (simulated). Disconnect a reference if needed.
4. Activate the project.

Status: steps 1 and 3 **BUILT, NOT VERIFIED** on localhost; step 2 has a static FAIL; step 4 **QA open**.

## 16. Known gaps (summary)

- Connect Cursor is on the Agents page, but the live Cursor connection is untested (no real Cursor).
- A02 and A03 browser runs failed earlier; C02 has a 6-case failure.
- No failed-validation request exists on localhost, so F06 is unchecked.
- Database-backed checks (sign-in, approvals, background runs, tenant tests) have not run in a container.
- H03 (shared security-group pilot) has no service, route or page in the code. No commit for H03 was found.
- J01 background jobs have API routes (`/requests/<code>/background-job`) and no UI.
- Git providers: the database accepts only `github` (migration 0002 check, `REPO_PROVIDERS`). GitLab, Bitbucket and Azure DevOps are accepted by the wizard rules but not stored. The Bitbucket change-request adapter (N04) works on local repositories only.
- Wizard step 4 (environments) is stored, not mapped to targets.
- Z (release) is not started.
- The register has a few stale rows. Where this manual and the register differ, check the register and the EVIDENCE log.
