# Stage K: self-service onboarding and configuration

Status: approved by the owner on 29 Dec 2026 (decisions.md item 14). Tasks K-3 to K-5 written on 29 Dec 2026 as a
planning proposal. Owner review of the OWNER-NEEDED items (section 2) is required before any developer is assigned.

Scope (from the owner's approval): self-service onboarding and configuration. A project admin can onboard a
project and configure it without the leader's help: create the project, add members within the approved roles,
connect accounts and repositories, and set policy. Every step is audited and project-scoped. Nothing in Stage K
enables real AWS or GitHub writes; the Stage I gate still applies.

Next step: the owner answers OWN-1 to OWN-9. Then the Stage K Phase Lead confirms the estimates (one session per
task, below) and the Project Manager sets the Stage K date from them (decisions.md item 15).

## 1. Units and what is already built

Checked against `origin/main` at 87a29b8 on 29 Dec 2026.

| Unit | Scope | Where it is | Tests | Status |
|---|---|---|---|---|
| K-1 | Project admin audit: non-admin and cross-project writes refused and audited; no self-add; roles from the fixed list | `stage-k/k1-project-admin-audit` `6c70f71`, an ancestor of main | T-K-01, T-K-02 in `api/tests/db/test_stage_k_project_admin.py` (22 DB tests per the handover) | Built. Review and fixes are TEAMS stage-k-01 |
| K-2 | Onboarding wizard: create project, add members, connect (steps that have an API) | Wizard files are on main (`web/app/onboarding/`, `web/lib/onboarding.ts`, `web/components/OnboardingSteps.tsx`). Same content as `stage-k/k2-onboarding-wizard` `edde27b`, which is not an ancestor of main | T-K-03 in `web/components/OnboardingSteps.test.tsx` | Built. Review of `edde27b` is open (TEAMS stage-k-02). `stage-k/onboarding-wizard` `444a3a5` is superseded |

Facts the K-3 to K-5 gates depend on (all on main):

- GAP-1 API: `POST /api/v1/projects/{slug}/targets` and `POST /api/v1/projects/{slug}/stacks` in
  `api/app/routers/project_admin_api.py`. Stack source folders are checked against the verified source.
- GAP-2 web: target and stack forms in `web/components/TargetForms.tsx`, calls in `web/lib/api/targets.ts`.
- GAP-4: `0004e_unique_state_key` (unique state key per project).
- Stale text to fix: the wizard's pending list (`PENDING_INTEGRATIONS` in `web/lib/onboarding.ts`) still says there is
  no endpoint to register a target or define a stack. Both endpoints exist now. K-4 corrects this.
- Stale row to fix: the M8 entry in `INFRASTRUCTURE_GAP_TASKS.md` says there is no target create route. That is
  out of date. The environment check in M8 is still open (K-3).

## 2. Owner decisions needed (OWNER-NEEDED)

Nothing below is decided. Each item gives the choice and the proposal the Phase Lead would use if the owner agrees.
No developer starts work that depends on an open item.

- **OWN-1 (K-3, target environment rule).** M8 says "target create checks environment" but does not say the rule.
  Choice: (a) a target's environment must equal its AWS account's environment (proposal); or (b) an owner-named list of
  allowed pairs, for example a UAT target in a sandbox account.
- **OWN-2 (K-3 gate).** The architect review (`docs/reviews/architect-review.md`, section 8, item 5 "Before Stage K or any
  second client") says H5, M9 and M10 come before Stage K. H5 is on `security/h5-project-source` `4188d57`, not
  integrated. M9 is Stage I. M10 is Stage F. Choice: (a) hard gates for K-3; or (b) accept the single global source for
  K-3 to K-5 while there is one client, with H5 still a hard gate before a second client (proposal).
- **OWN-3 (K-3 scope).** Edit and disable for targets and stacks. Choice: in Stage K now, or later. Proposal: later.
  K-3 to K-5 are create and read only. The architecture does not require edit or disable.
- **OWN-4 (K-4 design).** The Connect step. Choice: (a) embed the GAP-2 target and stack forms in the wizard
  (proposal); or (b) link to the Environments page, as the other steps do.
- **OWN-5 (K-4 navigation).** The Stage K team rule says no navigation entry for onboarding without owner approval.
  Choice: add a navigation entry, or keep the wizard reachable by link only (proposal).
- **OWN-6 (K-5, ASIA keys).** M3: `ASIA` temporary keys are not detected. The gap table puts M3 in Stage I; the
  architect's order (section 8, item 3) puts it before Stage E. Choice: (a) pull the `ASIA` check
  forward so T-K-12 passes in K-5; or (b) keep T-K-12's ASIA case as xfail until Stage I (proposal).
- **OWN-7 (Stage K scope, "set policy").** Decision 14 includes "set policy". There is no endpoint, field or
  definition for it. Choice: define what policy means in Stage K, or move it to Stage G (E-5 covers designated
  approvers per target). No task is written for it.
- **OWN-8 (Stage K scope, activation).** Decision 14 and the architect's section 3 ask to verify every connection
  before a project is activated. That needs H2 (STS identity) and D4 (AssumeRole with an external ID), which wait on
  O-1, O-4 and Stage I. There is no project activation status today. Choice: what "activated" means, and whether the
  check waits for Stage I (proposal). No task is written for it.
- **OWN-9 (K-5 gate, admin rules).** Handover owner question 11 asks the owner to confirm the admin-only creation
  rules and "member add before SSO". T-K-01 and T-K-10 assume the rules K-1 implements (project creation by a platform
  admin only). Choice: confirm or change.

## 3. Tasks

Each task is one session for one developer. A task is closed only when its acceptance row passes and the Phase Lead
gate in `.claude/skills/continuous-integration/SKILL.md` is met. Merges go into `int/stage-k`, never into `int/project`
or `main` directly.

### K-3: target and stack API (backend)

| Field | Value |
|---|---|
| Goal | The API the wizard and the GAP-2 forms need: the M8 environment check on target create (rule per OWN-1), and a read-only stack list for the project. No edit or disable (OWN-3). |
| Owns | `api/app/routers/project_admin_api.py`: the `add_target` function only. `api/app/routers/projects_api.py`: a new `GET /{slug}/stacks` beside `GET /{slug}/targets`. `api/app/services/stack_admin.py`: the pure environment rule. `api/tests/db/test_stage_k3_targets_stacks.py` (new). The response uses the existing `StackOut` schema. No Alembic revision and no `api/app/main.py` change; if either is needed, ask the PM first. |
| Tests to add | **T-K-04:** a target whose environment differs from its account's environment (rule per OWN-1) is refused with 400 and field `environment`; no target row and no audit row is written. **T-K-05:** `GET /api/v1/projects/{slug}/stacks` returns only stacks whose target the caller may see (the M1 rule), returns 404 for another project, and contains no 12-digit account ID, ARN or secret-shaped value. **T-K-06:** a stack create that reuses a state key already used in the same project gets 409; the same key in another project is allowed; each successful write is audited. |
| Acceptance | T-K-04 to T-K-06 pass on PostgreSQL 16 (throwaway database), and the existing T-K-01, T-K-02 and GAP-1 tests still pass. `ruff check`, `ruff format --check` and `mypy` pass for the touched API files. |
| Gate | Before work starts: K-1 on main (met); GAP-1 and GAP-4 on main (met, section 1); `int/stage-k` created from `int/project` (PM action, not yet done); OWN-1 and OWN-2 answered. |
| Estimate | One session. |

### K-4: environment and stack forms in the onboarding wizard (web)

| Field | Value |
|---|---|
| Goal | The Connect step gets the target and stack forms (per OWN-4) and the stack list from K-3. The two stale pending items are removed or corrected. The only new API call is the stack list. |
| Owns | `web/app/onboarding/page.tsx`. `web/components/OnboardingSteps.tsx` and `web/components/OnboardingSteps.test.tsx` (T-K-03 may need its expected text updated). `web/lib/onboarding.ts` and `web/lib/onboarding.test.ts` (`PENDING_INTEGRATIONS`). `web/lib/api/targets.ts`: add `listStacks`. A new `web/lib/api/targets.test.ts` if needed. Reuses without editing: `web/components/TargetForms.tsx`, `web/lib/actions/targets.ts`, `web/lib/target-stack-form.ts` (GAP-2). A change to a GAP-2 file goes to the Phase Lead first. The navigation file is not touched (OWN-5). |
| Tests to add | **T-K-07:** project admins see the target and stack forms on the Connect step; other roles see the stack list and no form. **T-K-08:** a refused create (400 with a field reason, or 409 for a duplicate) shows the reason and keeps the step open; a success refreshes the list. **T-K-09:** `PENDING_INTEGRATIONS` no longer says there is no endpoint for target registration or stack definition; the remaining pending items keep their reasons. |
| Acceptance | In `web/`: `npm test`, `npm run lint` and `npx tsc --noEmit` pass. T-K-07 to T-K-09 pass. T-K-03 passes (with its text updated where OWN-4 changes it). The browser run waits for the combined run after K-5. |
| Gate | K-3 merged into `int/stage-k` for the stack list. K-4 may build against the K-3 contract in parallel, but merges after K-3. K-2 `edde27b` reviewed (its content is on main; the branch review is open). OWN-4 and OWN-5 answered. |
| Estimate | One session. |

### K-5: onboarding security tests

| Field | Value |
|---|---|
| Goal | One test module that proves the onboarding rules across every onboarding write: admin only, project scope, no account ID or ARN in reference fields, no secret value echoed, and audit. Tests only. No product code is changed; a failing test goes back to the task that owns the code. |
| Owns | `api/tests/db/test_stage_k5_onboarding_security.py` (new). Nothing else. |
| Tests to add | **T-K-10:** every onboarding write that T-K-01 does not cover (target, stack, member change and remove, project PATCH, AWS account, repository) refuses a non-admin and a cross-project caller with 403 or 404, and each refusal is audited. **T-K-11:** a 12-digit account ID written plainly, with dashes and with spaces, and an ARN, are each refused with 400 in every onboarding reference field (account label, repository label, target label, state key, source folder); the value is absent from the response body and from the audit detail. **T-K-12:** an `AKIA` and an `ASIA` key shape are refused in every onboarding text field. The `ASIA` case is xfail with the reason "M3" unless OWN-6 pulls M3 forward. |
| Acceptance | The new module passes on PostgreSQL 16, with the T-K-12 ASIA case xfail (or passing, if OWN-6 pulls M3 forward). `ruff check`, `ruff format --check` and `mypy` pass for the test file. The diff touches no product code. |
| Gate | K-3 and K-4 merged into `int/stage-k`. For T-K-11 to pass, the D1 account-ID fix merged into `int/project` first: `has_account_id` in `api/app/discovery/config.py` misses the dashed and spaced forms (branch `fix/d1-account-id-format`, worktree `fix-d1-account-id`, not yet committed). OWN-9 confirmed. The test module may be written in parallel with K-3 and K-4 against the routes on main; it merges last. |
| Estimate | One session. |

## 4. Not in K-3 to K-5 (no task until the owner answers)

- Set policy (OWN-7).
- Activation and connection verification (OWN-8). The verify step depends on H2 and D4 and so on Stage I.
- Target and stack edit or disable (OWN-3).
- Cross-project health (N15) and new-client onboarding (L-7). Both are Stage J.

## 5. Test ID register

| IDs | Unit | File |
|---|---|---|
| T-K-01, T-K-02 | K-1 (built) | `api/tests/db/test_stage_k_project_admin.py` |
| T-K-03 | K-2 (built) | `web/components/OnboardingSteps.test.tsx` |
| T-K-04 to T-K-06 | K-3 | `api/tests/db/test_stage_k3_targets_stacks.py` |
| T-K-07 to T-K-09 | K-4 | `web/components/OnboardingSteps.test.tsx`, `web/lib/onboarding.test.ts` |
| T-K-10 to T-K-12 | K-5 | `api/tests/db/test_stage_k5_onboarding_security.py` |
