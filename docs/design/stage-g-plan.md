# Stage G plan: Terraform plan, approval and apply through the approved pipeline

Status: **DRAFT planning document. Owner review pending.** No decision in this document is locked. Every item that the
owner has not decided is marked **PENDING** and listed in section 8. No code starts from this document until the owner
has reviewed it and the Tech Lead has written the Stage G phase file.

Date: 29 Dec 2026
Base: commit `4a4f07b` (`tl/d10-base-merge`)
Sources: `.claude/tasks/06-approval-apply.md`, `.claude/tasks/08-later.md`, `.claude/tasks/RULES.md`,
`docs/decisions.md`, `docs/design/secrets-and-credentials.md` (section 12), and the Stage E and F phase files
(`02e`, `02f`) for dependencies.

Note on the base: the owner's lock-file rule (`.terraform.lock.hcl` required in each applicable root stack; Cursor never
modifies or deletes it; provider upgrades are never automatic) is recorded in commit `81a2e9b`. That commit is not an
ancestor of this base. This plan treats the rule as recorded and the Tech Lead reconciles it when the branches are
integrated.

---

## 1. Purpose

Stage G is the first stage that can change AWS. It takes a validated code revision from Stage F (a local request branch)
and turns it into:

1. a saved Terraform plan created in GitHub Actions,
2. a plan impact view on the dashboard,
3. an approval record bound to that exact plan,
4. an apply from the saved plan file only, followed by read-only verification and audit.

Stage G also carries the Stage G parts of the Terraform import capability (G-IMP-1 to G-IMP-4) and of the secrets design
(SEC-G1 to SEC-G3).

Stage G is UAT first. SBE client and production targets are out of scope until M6 is signed off and the owner decides.

---

## 2. Scope

### In scope

- Policy file: UAT auto-apply for listed stacks only; SBE and production always need approval.
- Change classification from the plan JSON: creates, updates, deletes, replacements, no-ops, imports.
- Approval model (write-once), approve and reject endpoints, approval bound to one plan hash, one commit, one target and
  one expiry.
- Plan job in the automation repository, with the plan role.
- Plan impact view on the dashboard, with replacement, destroy and disruption highlighted, and before and after values
  with sensitive values redacted.
- Apply job in the automation repository, `main` only, with the apply role. It applies the saved plan file only.
- One OIDC role per target and per purpose, with exact claims.
- Read-only verification after apply.
- One lock per Terraform state key. No automatic retry. A failure opens a corrective-plan task for the owner.
- Audit events for approval, plan, apply start, apply result and verification.
- Import: import plan check, import approval, state verification, and the ownership change only after verification.
- Stage G secrets: GitHub App key as a secret reference, installation tokens per run, OIDC trust, no long-lived AWS keys.
- Security gates: dependency scan (S-03), tenant isolation re-test (S-04), `/security-review` before M5.

### Out of scope

- SBE client and production plan or apply (M6, owner decision).
- Any `terraform apply` run by hand, and any apply outside the apply workflow.
- Destroy workflow (L-5), drift detection job (L-4), EKS-dependent stacks (L-6), multi-client onboarding (L-7),
  secret-value entry path (L-8), GitHub Team or Enterprise upgrade (L-3), Cursor background worker (L-1).
- Stage H end-to-end import pilot (H-IMP).
- Stage I hardening: the multi-process clone lock, AWS Secrets Manager or the company vault.
- Provider or module version changes. These are a separate owner-approved request, never part of a Stage G change.
- Exposing raw Terraform state to the Cursor Agent, or storing raw state in the application database.
- Code generation (Stage E) and validation (Stage F). Stage G consumes their results and does not redo them.
- Automatic merge of request branches into `main` in the source repository (merge automation is deferred with CI/CD).

---

## 3. Dependencies on Stages E, F, D and gates

### 3.1 Stage E (Cursor integration)

| ID | What Stage G needs | Source | Build status |
|---|---|---|---|
| DEP-E1 | Every plan is bound to one code revision: the sequence number and SHA-256 of the diff in `code_revisions`, reached through `CodeReady`. | E.2, E.8, E.17 | See `status.md` |
| DEP-E2 | Base commit and base ref recorded on the job attempt, so the plan uses a known commit. | E.13, E.14 | See `status.md` |
| DEP-E3 | Agent session credentials and lease fencing stay the rule for every agent action. Stage G adds no agent action that writes to AWS. | E.12, E.16, E.23 | See `status.md` |
| DEP-E4 | Stage E has no approval path (E.15-2). Stage G owns the approval gate. | E.15 | Rule |
| DEP-E5 | Lock-file and provider-version rules for the Cursor Agent (E.21-4, E.21-6). The plan uses the committed lock file. | E.21 and the lock-file rule (`81a2e9b`) | Recorded rule |
| DEP-E6 | Import blocks come from the Cursor Agent through the platform MCP and are validated before Stage G plans them. | E.22 | See `status.md` |
| DEP-E7 | Stage E real Cursor test (E.11) passed. Stage F complete acceptance requires it, and Stage G starts only after Stage F acceptance. | E.11, `02f` Acceptance | Owner-gated |

### 3.2 Stage F (validation and local branch)

| ID | What Stage G needs | Source | Build status |
|---|---|---|---|
| DEP-F1 | Plan runs only on a revision that passed static checks, the isolated workspace and locked-version checks (F.1, F.2, F.7). | F.1, F.2, F.7 | See `status.md` |
| DEP-F2 | Request branch commit (F.3). The conflict check runs again before plan and before apply (decisions.md: before every commit, PR, plan and apply). | F.3, F.4 | See `status.md` |
| DEP-F3 | Base verification and commit tracking (F.11), so the plan records the base and the request commit. | F.11 | See `status.md` |
| DEP-F4 | GitHub push of the request commit to the source repository. Stage F keeps this inactive until the owner approves. Stage G cannot plan without it. | F.3 note, `02f` Pending | **PENDING P-15** |
| DEP-F5 | Validation retry limit (F10-2) is a separate setting and still open. Stage G adds no retry of its own. | F10-2, decisions.md | Open |
| DEP-F6 | `02f` "Pending for later" moves plan against AWS, approval and UAT apply to Stage G. | `02f` Pending | Recorded |

### 3.3 Stage D (discovery and inventory)

| ID | What Stage G needs | Source | Build status |
|---|---|---|---|
| DEP-D1 | Read-only discovery role (M1) for post-apply verification and state metadata. Role name only, never credentials. | secrets design M1 | See `status.md` |
| DEP-D2 | Inventory identity rules (D.4) and import eligibility (D.12) for the import plan check. | D.4, D.12 | See `status.md` |
| DEP-D3 | Modify rules (D.7) and the source identity fields (repository, branch, 40-hex revision, stack, resource address). | D.7, decisions.md rules 6 and 8 | See `status.md` |
| DEP-D4 | Stage D acceptance waits for Stage C acceptance (decisions.md, 29 Dec 2026). | decisions.md | Owner-gated |

### 3.4 Stage gates

Stage G may start only when all of these hold:

1. Stage E and Stage F acceptance pass, including the real Cursor test where the phase file requires it.
2. Stage D acceptance passes.
3. The M4 exit check passes (the commit, conflict check and GitHub plan of `05-pr-plan.md`).
4. The security review required before M5 is done (RULES.md).
5. The owner has decided the PENDING items that the first task needs (section 8).
6. The owner has explicitly signed off to make AWS changes (06 file, "Blocked by").

---

## 4. Planned pipeline (not locked)

```mermaid
flowchart TD
    A["Validated revision on request branch (Stage F)"] --> B["Conflict check before plan (report only)"]
    B --> C["Plan job in GitHub Actions, plan role: init with committed lock file, saved plan file, plan JSON, SHA-256"]
    C --> D["Classifier: create, update, delete, replace, import-only"]
    D --> E["Plan impact view on the dashboard (SSE update)"]
    E --> F{"Policy and gates"}
    F -- "UAT, no delete or replace, stack listed" --> G["Auto-apply allowed"]
    F -- "Delete or replace, or SBE, or production, or stack not listed" --> H["Explicit approval record bound to plan hash, commit, target and expiry"]
    G --> I["Apply job on automation repo main, apply role: verify approval or policy, conflict check, per-key lock"]
    H --> I
    I --> J["terraform apply of the saved plan file only"]
    J --> K["Read-only verification"]
    K --> L["Audit events, status, run link"]
```

Rules this flow keeps from the owner's decisions:

- Destroy and replace need explicit approval, even in UAT (owner confirmation, 29 Dec 2026, item 2).
- Approval is invalidated when the code, the plan, the target or the relevant state changes (item 3).
- The platform never rewrites Terraform. Failures return to Cursor as structured errors (Stage F rule).
- No automatic retry of a failed apply (RULES.md).
- Conflicts are reported, never overridden automatically (decisions.md).

---

## 5. Tasks

Task IDs use the `G<n>-<m>` form. Mapping to the existing items in `06-approval-apply.md` is in section 6.

### G0 Documentation and decisions

- [ ] **G0-1** Resolve the PENDING items in section 8 that the first task depends on. Record each result in
  `docs/decisions.md` as a new entry (owner or leader, not a developer).
- [ ] **G0-2** Write `docs/design/stage-g-pipeline.md` (new file, later): plan job, apply job, refs, artifacts, OIDC
  claims, error codes. Owner review before any code.
- [ ] **G0-3** Write the Stage G phase file from this plan, with test IDs, and update `status.md`. Leader only.

### G1 Policy file and change classification

- [ ] **G1-1** (T-5.2) Policy file (YAML). Fields: target, stack, environment, `auto_apply`, `requires_approval`. UAT
  auto-apply only for listed stacks. SBE and production always require approval. A stack not listed requires approval
  (default deny). File location: **PENDING P-2 and P-5**.
- [ ] **G1-2** Classifier reads the plan JSON produced by G3-4 and counts creates, in-place updates, deletes, replacements,
  no-ops and imports. Any delete or replace sets `explicit_approval_required` for every target, UAT included.
- [ ] **G1-3** Unknown or unparseable plan JSON is a failure. It is never auto-applied.
- Tests: **T-G1-01** unknown plan format refused; **T-G1-02** classifier counts match a fixed fixture plan;
  **T-G1-03** stack not in the policy file requires approval.

### G2 Approval model and endpoints

- [ ] **G2-1** (T-5.1) Table `approvals` (migration number and name: **PENDING P-13**, proposed `0007_stage_g_approval`,
  down revision verified at start). Columns: request ID, target, commit SHA, plan hash (SHA-256), approver identity,
  decision, created at, expires at. Write-once: a decision is a new row, never an update. Enforcement method: **PENDING P-7**.
- [ ] **G2-2** (T-5.3) Approve and reject endpoints. An approval is bound to one plan hash, one commit and one target.
  Who may approve: **PENDING P-3**.
- [ ] **G2-3** Expiry. The expiry window is **PENDING P-4**. An expired approval is refused at apply (G7-4).
- [ ] **G2-4** Invalidation. A new code revision, a new plan hash, a changed target, or a new plan that shows a changed
  state invalidates the approval. A new plan needs a new approval.
- [ ] **G2-5** Import approval uses the same record and rules (G-IMP-2, see G5-4).
- Tests: **T-G2-01** a stored decision cannot be updated or deleted; **T-G2-02** approval for plan hash A cannot be used
  for hash B; **T-G2-03** expired approval refused (also T5-03); **T-G2-04** a reject ends the approval path and the apply
  is refused.

### G3 Plan job (GitHub Actions, plan role)

- [ ] **G3-1** Plan workflow in the automation repository. It checks out the source commit from Stage F (base plus request
  commit). Workflow files change only through owner-reviewed commits (RULES.md). Repository name: **PENDING P-2**.
- [ ] **G3-2** (SEC-G2) Plan role OIDC trust with exact repository, ref and environment claims. No stored AWS key.
  Which refs may assume the plan role: **PENDING P-1**. Environment claim: **PENDING P-9**.
- [ ] **G3-3** Terraform CLI version pinned (**PENDING P-14**). Providers come only from the committed
  `.terraform.lock.hcl` of each root stack. The job fails when the lock file is missing, changed, or not applicable to the
  stack. Cursor never modifies or deletes it. Provider upgrades are never automatic (rule recorded in `81a2e9b`).
- [ ] **G3-4** `terraform plan -out=<planfile>` only. The saved plan file is the only input to apply. The SHA-256 of the
  plan file is the plan hash. The plan JSON (`terraform show -json` of the same file) feeds G1 and G4. The plan file and
  the plan JSON are never logged and never committed.
- [ ] **G3-5** The plan job reports to the portal: plan hash, commit SHA, run ID, counts, status. Artifact storage and
  retention: **PENDING P-8**.
- [ ] **G3-6** The conflict check runs before the plan job starts (portal call). A conflict stops the job. It reports and
  never overrides.
- Tests: **T-G3-01** plan hash equals the SHA-256 of the saved file; **T-G3-02** missing or changed lock file blocks the
  plan; **T-G3-03** no plan file or plan JSON in the repository, logs or database rows (only hash and counts);
  **T-G3-04** a run from a ref not allowed by P-1 does not assume the plan role.

### G4 Plan impact view (dashboard)

- [ ] **G4-1** Shows creates, in-place updates, destroys, replacements, affected dependents (method: **PENDING P-10**),
  and the unchanged count. Replacements, destroys and possible service disruption are highlighted.
- [ ] **G4-2** Before and after values for changed attributes. Sensitive values are redacted using the provider schema's
  sensitive flags, and the redaction rules of `secrets-and-credentials.md` section 4.4 apply. No secret-looking value is
  shown.
- [ ] **G4-3** The code diff (from Stage E and F) is shown with the plan, before any approval.
- [ ] **G4-4** Data by server-side API access. Updates arrive over SSE (Stage B.7). No full page reload.
- Tests: **T-G4-01** a replacement is highlighted; **T-G4-02** a sensitive value is absent from the API response and the
  page; **T-G4-03** the view updates on a plan result event without a reload.

### G5 Import plan check (G-IMP-1, G-IMP-2)

- [ ] **G5-1** (G-IMP-1) The import plan is checked before execution. Only import blocks are allowed. Any create, update,
  destroy or replace blocks the run.
- [ ] **G5-2** The import target has import eligibility (D.12) and an exact verified identity. A duplicate import into the
  same or another state is refused.
- [ ] **G5-3** Ambiguous ownership blocks execution.
- [ ] **G5-4** (G-IMP-2) Human approval is required before execution, through G2. The record binds plan hash, commit and
  expiry.
- Tests: **T-G-IMP-01** a plan with a destroy or replace is blocked; **T-G5-01** a duplicate import is refused;
  **T-G5-02** ambiguous ownership blocks execution.

### G6 Ownership and state verification after import (G-IMP-3)

- [ ] **G6-1** Trusted, read-only state metadata adapter (architecture review H1). It returns sanitized metadata only:
  Terraform address, verified cloud identity, state key name and serial. Raw state never leaves the job and is never
  stored in the application database. Its role, location and exact fields: **PENDING P-16**.
- [ ] **G6-2** (G-IMP-3) Ownership changes to managed only after state verification passes. Audit history, plan
  references and commit tracking are kept.
- [ ] **G6-3** A failed verification leaves ownership unchanged and opens a corrective-plan task for the owner.
- Tests: **T-G-IMP-02** ownership unchanged until state verification passes; **T-G6-01** raw state absent from API,
  MCP output, database, workspace and logs; **T-G6-02** failed verification keeps ownership unchanged.

### G7 Apply workflow (automation repository, `main` only)

- [ ] **G7-1** (T-5.4) The apply workflow runs only from `main` of the automation repository. Its first step calls the
  portal API to verify the approval (or the policy auto-apply) and to run the conflict check. A failure stops before any
  AWS access.
- [ ] **G7-2** (T-5.5, SEC-G2) Apply role trust: `refs/heads/main` only, exact repository, one role per target. Non-main
  refs, forks and pull requests never get the role.
- [ ] **G7-3** (T-5.6, T-5.8) Download the saved plan by run ID, recompute its SHA-256, compare it with the approval, then
  run `terraform apply <planfile>`. No re-plan, no `-auto-approve` on a fresh plan, no variables at apply time.
- [ ] **G7-4** Re-check before apply: commit SHA still equals the approved commit, approval not expired, target and plan
  hash match. Any mismatch stops the run and requires a new plan.
- Tests: **T5-01** to **T5-08** (section 7).

### G8 Post-apply verification (T-5.8)

- [ ] **G8-1** Read-only checks after apply. For the pilot: subnet exists with the approved CIDR, availability zone and
  route table. Verification scope for other resource types (EC2, EKS, security group): **PENDING P-11**.
- [ ] **G8-2** The result is stored with run ID and commit. A failed verification never triggers a retry of the apply.
- Tests: **T5-10** (real, in G14); **T-G8-01** a mismatch is recorded as failed and no second apply starts.

### G9 Lock and failure handling

- [ ] **G9-1** (T-5.10) One lock per Terraform state key. A second apply on the same key is queued. A running apply is
  never cancelled.
- [ ] **G9-2** (T-5.11) No automatic retry. A failed apply opens a corrective-plan task for the owner. The platform does
  not rewrite Terraform.
- Tests: **T5-12**; **T-G9-01** a failed apply starts no second apply run.

### G10 Audit

- [ ] **G10-1** (T-5.9) Events for: approval decision, plan start and result, apply start and result, verification result.
  Each carries run ID and commit SHA. If the event-type CHECK constraint needs a change, it follows the precedent of
  migration `0004a` (event type only). Migration number: **PENDING P-13**.
- [ ] **G10-2** No secret, plan content or state value is written to any audit row.
- Tests: **T5-11**; **T-G10-01** every step of the UAT flow writes its audit row.

### G11 Replacement and destructive gate

- [ ] **G11-1** (T-5.7, owner confirmation item 2) Any replace or destroy needs explicit approval, UAT included. The
  policy file cannot switch this off. Definition of "unexpected" replacement and any list of expected replacements:
  **PENDING P-6**.
- Tests: **T5-09**; **T-G11-01** a UAT stack listed for auto-apply still requires approval when the plan has a replace.

### G12 Secrets and identity for Stage G (SEC-G1 to SEC-G3, proposed 29 Dec 2026)

- [ ] **G12-1** (SEC-G1) GitHub App private key held as a secret reference. Installation tokens minted per run, scoped to
  one repository, valid for 1 hour. GitHub connection choice and key store for the pilot: **PENDING P-12**. Enterprise
  secret store: **PENDING P-17**.
- [ ] **G12-2** (SEC-G2) OIDC trust for plan and apply roles: exact repository, `main` claim for apply, the environment
  claim (**PENDING P-9**), and a separate role per target.
- [ ] **G12-3** (SEC-G3) No long-lived AWS key in GitHub Secrets. A scan of the automation repository and its workflow
  settings finds no key pattern.
- Tests: **T-SEC-G1** installation token lifetime at most 1 hour and scope one repository; **T-SEC-G2** trust policy text
  has exact claims for each role, with no wildcard; **T-SEC-G3** the scan finds no key pattern.

### G13 Security and quality gates

- [ ] **G13-1** (S-03) Dependency scan of `api` and `web`.
- [ ] **G13-2** (S-04) Tenant isolation re-test for approvals, plans, apply status and audit reads.
- [ ] **G13-3** `/code-review` per milestone and `/security-review` before M5 (RULES.md).
- Tests: **S-03**, **S-04**.

### G14 UAT pilot (real AWS, owner-gated)

- [ ] **G14-1** One real UAT subnet is created through the pipeline and verified. The run link is recorded in `status.md`.
  This needs the owner's explicit sign-off to make AWS changes (P-19). No developer runs it. The leader and the owner
  run it.

---

## 6. Mapping of existing items

| Existing item (06 file) | Stage G task |
|---|---|
| T-5.1 approval model | G2-1 |
| T-5.2 policy file | G1-1 |
| T-5.3 approve and reject endpoints | G2-2 |
| T-5.4 apply workflow, `main` only, approval check first | G7-1 |
| T-5.5 apply role trust, `main` only | G7-2 |
| T-5.6 download saved plan, verify hash, apply planfile only | G7-3 |
| T-5.7 replacement detection and approval | G11-1 |
| T-5.8 read-only verification after apply | G8-1 |
| T-5.9 audit events | G10-1 |
| T-5.10 per-key lock | G9-1 |
| T-5.11 failure handling, no retry | G9-2 |
| G-IMP-1 import plan check | G5-1 |
| G-IMP-2 human approval for import | G5-4 |
| G-IMP-3 state verification before ownership change | G6-2 |
| G-IMP-4 tests T-G-IMP-01 and T-G-IMP-02 | G5-1, G6-2 |
| SEC-G1 GitHub App key and installation tokens | G12-1 |
| SEC-G2 OIDC exact claims, separate roles | G12-2, G7-2, G3-2 |
| SEC-G3 no long-lived AWS key | G12-3 |

Related items in `08-later.md` that stay outside Stage G: L-3, L-4, L-5, L-6, L-7, L-8, and L-1.

---

## 7. Acceptance tests

Simulated tests use stubbed GitHub, OIDC and AWS responses on PostgreSQL 16 in the developer's own Compose project. They
publish no ports and make no real calls. Real tests are marked **real** and need owner sign-off.

| Test ID | Covers | Pass condition | Kind |
|---|---|---|---|
| T5-01 | G1, G7 | UAT clean plan, no conflict, policy allows: applies without an approval record | simulated; real in G14 |
| T5-02 | G7, G2 | SBE target: apply refused without approval | simulated |
| T5-03 | G2-3, G7-4 | Expired approval refused | simulated |
| T5-04 | G7-3, G2-2 | Plan hash mismatch refused | simulated |
| T5-05 | G7-4 | Commit mismatch (branch moved) refused; re-plan required | simulated |
| T5-06 | G7-2 | Non-`main` ref: apply role not assumed | simulated |
| T5-07 | G7-2 | Fork or pull request: apply role not assumed | simulated |
| T5-08 | G7-3 | Apply uses the saved plan only | simulated |
| T5-09 | G11-1 | Replacement requires explicit approval | simulated |
| T5-10 | G8-1 | Post-apply verification passes | **real** (G14) |
| T5-11 | G10 | Audit entry complete for approval, apply start, result, verification | simulated |
| T5-12 | G9-1 | Second apply queued; the first is not cancelled | simulated |
| T-G-IMP-01 | G5-1 | Plan with destroy or replace blocked | simulated |
| T-G-IMP-02 | G6-2 | Ownership unchanged until state verification passes | simulated |
| T-G1-01 to T-G1-03 | G1 | Unknown plan refused; classifier counts; default deny | simulated |
| T-G2-01 to T-G2-04 | G2 | Write-once; hash binding; expiry; reject | simulated |
| T-G3-01 to T-G3-04 | G3 | Hash equals file; lock file gate; no plan content stored; ref gate | simulated |
| T-G4-01 to T-G4-03 | G4 | Replacement highlighted; redaction; live update | simulated |
| T-G5-01, T-G5-02 | G5 | Duplicate import refused; ambiguous ownership blocks | simulated |
| T-G6-01, T-G6-02 | G6 | Raw state absent everywhere; failed verification keeps ownership | simulated |
| T-G8-01 | G8 | Mismatch recorded as failed; no second apply | simulated |
| T-G9-01 | G9-2 | Failed apply starts no second run | simulated |
| T-G10-01 | G10 | Every UAT step writes its audit row | simulated |
| T-G11-01 | G11-1 | UAT auto-apply listed stack with replace still needs approval | simulated |
| T-SEC-G1 to T-SEC-G3 | G12 | Token lifetime and scope; exact trust claims; no key pattern | simulated (T-SEC-G3 also scans the real repository settings at G14) |
| S-03 | G13-1 | Dependency scan on `api` and `web` has no unaccepted high finding | simulated |
| S-04 | G13-2 | Tenant isolation holds for approvals, plans and apply status | simulated |

Done when: all T5, T-G, T-SEC and S tests above pass in simulated mode, with the exact results recorded in the Stage G
phase file; G14-1 passes with the run link in `status.md`; the owner signs off in `docs/decisions.md`.

---

## 8. Owner decisions needed

Decided on 29 Dec 2026 by the Senior Tech Lead, on the owner's instruction, for P-1 to P-12 where the item was technical or a recorded default. Each DECIDED item needs owner confirmation, and nothing in Stage G touches AWS before P-19. Each PENDING item says why it is still open.

### 8.1 Pending decisions

| ID | Decision needed | Options or note | Blocks |
|---|---|---|---|
| P-1 | **DECIDED.** Which refs may assume the plan role, and how the saved plan reaches apply. | **Decision (option a):** the plan role is assumed only from request branch refs, is read-only and cannot apply. The apply role is assumed only from `main` and applies only the saved plan artifact referenced by run ID. Merge automation stays deferred. Owner confirms before the first AWS change (P-19). | G3-2, G7-2, T-G3-04 |
| P-2 | **PENDING.** Automation repository name (decisions.md item S2). | **Why not decided:** the repository name is a fact only the owner knows. | G1-1, G3-1, G7-1 |
| P-3 | **PENDING.** Who may approve or reject. | **Why not decided:** this is a governance choice. Tech lead proposal for the owner: the requester may not approve their own request, and destroy or replace needs a second approver. | G2-2, G11-1 |
| P-4 | **PENDING.** Approval expiry window. | **Why not decided:** the number of hours is an owner policy value. Only G2-3 waits on it. | G2-3 |
| P-5 | **DECIDED (default).** UAT auto-apply stack list. | **Decision:** no auto-apply stacks are listed. Default deny stays until the owner lists stacks and the policy file is maintained. | G1-1 |
| P-6 | **DECIDED.** What counts as an unexpected replacement, and whether a replacement may be pre-approved. | **Decision:** every replace needs approval. Pre-approval of replacements is not allowed in v1. | G11-1 |
| P-7 | **DECIDED.** Write-once enforcement for approvals. | **Decision:** both an application rule and a database trigger, the same pattern as the append-only event tables. | G2-1 |
| P-8 | **PENDING.** Plan artifact storage and retention. | **Why not decided:** retention length is a compliance and policy choice. Fixed until then: plan files are never stored in the repository or in logs. | G3-5 |
| P-9 | **DECIDED.** GitHub environment claim for OIDC. | **Decision:** no environment claim. The approval gate stays in the portal (decisions.md Q4), because GitHub Free has no environment reviewers. | G3-2, G12-2 |
| P-10 | **DECIDED.** Method for affected dependents in the impact view. | **Decision for v1:** plan graph only. The Stage D inventory cross-check is a later step. | G4-1 |
| P-11 | **PENDING.** Post-apply verification scope beyond the subnet. | **Why not decided:** scope is an owner call. Recommendation: subnet only for the UAT pilot. | G8-1 |
| P-12 | **DECIDED (recommendation).** GitHub connection for Stage G, and the pilot key store. | **Decision:** GitHub App (O-5 recommendation). Pilot key store: a Compose file secret placed by the owner (O-7). The owner creates the App and places the secret; the tech lead does not. | G12-1 |
| P-13 | **PENDING.** Migration number and name for Stage G (proposed `0007_stage_g_approval`, down revision to be verified), and whether the Stage G event types need an event-type migration. | Technical choice, reversible. | G2-1, G10-1 |
| P-14 | **PENDING.** Pinned Terraform CLI version for plan and apply, and the Terraform version that supports configuration-driven import. | Owner input (the version pin is an owner decision, as with O-2 for the provider). | G3-3, G5 |
| P-15 | **PENDING.** Activation of the GitHub push of request commits to the source repository (Stage F keeps it inactive), and the commit identity (open item Q-D). | Needed before the first plan. | DEP-F4, G3-1 |
| P-16 | **PENDING.** State metadata adapter: which read-only role, where it runs (verification step or backend), and the exact sanitized fields. | Must keep raw state out of the application database and out of the AI path. | G6-1 |
| P-17 | **PENDING.** Enterprise secret store (O-3). Recommendation: AWS Secrets Manager if the platform runs in AWS, otherwise the company vault. | Decide before Stage I. Stage G uses the pilot store. | G12-1 (beyond the pilot) |
| P-18 | **PENDING.** Two-person rule for replacing or revoking production credentials (O-6). | Needed before any SBE or production work (M6). Not needed for UAT. | Later (M6) |
| P-19 | **PENDING.** Explicit owner sign-off to make the first AWS change, with the date and the UAT target. | The 06 file requires it. The sign-off is recorded in `docs/decisions.md`. | G14-1 |
| P-20 | **PENDING.** Owner review of SEC-G1 to SEC-G3 (proposed 29 Dec 2026, "owner review pending" in the 06 file). | Owner review. | G12 |
| P-21 | **PENDING.** UAT account and role names for verification (the account ID is recorded as masked configuration metadata, never in this document or in rows). | Owner input (O-1 in the secrets design). | G8-1, G14-1 |
| P-22 | **PENDING.** Scope of any SBE or production target in Stage G. Current position: none (out of scope until M6). | Owner decision after M6. | Scope (section 2) |

### 8.2 Recorded decisions this plan relies on (not pending)

These are already decided and recorded in `docs/decisions.md` or the phase files. This plan does not change them.

- UAT policy-based auto-apply after a clean plan; SBE and production need a person (Q3, 28 Dec 2026).
- No GitHub branch protection or environment reviewers now; the portal enforces approval and conflict checks (Q4).
- Conflict check blocks and reports; it never overrides automatically.
- Apply workflow in a separate automation repository; apply role trusts only its `main` branch.
- Destroy and replace need explicit approval, even in UAT (29 Dec 2026, item 2).
- Apply the exact reviewed plan only (29 Dec 2026, item 3).
- `.terraform.lock.hcl` rule (29 Dec 2026, recorded in `81a2e9b`).
- No automatic retry of a failed apply (RULES.md).
- No `terraform apply` by hand; no apply outside the workflow (RULES.md).
- Stage G adds no service, queue, framework or AI provider.

---

## 9. Risks and conflicts found while drafting

1. **Ref conflict (P-1).** The apply role trusts `main` only, but the source change is on a request branch. The plan must
   reach the apply job by a reference that the apply job can verify. This is the main open design question.
2. **Two repositories (P-1, P-15).** The Terraform source is in the source repository and the apply workflow is in the
   automation repository. How the commit and the saved plan cross between them is not yet defined.
3. **No environment reviewers on GitHub Free (P-9).** The human gate is in the portal, not in GitHub. The OIDC claims must
   not depend on a GitHub approval feature that is not available.
4. **Affected dependents (P-10).** The plan JSON may not show every dependent. The impact view must say which method it uses.
5. **Import ownership versus raw state (P-16).** Ownership verification needs state data. Only sanitized metadata may cross
   into the application.
6. **Validation retry limit (DEP-F5).** The separate validation retry setting is still open. Stage G does not depend on it.
7. **Base mismatch.** The lock-file rule (`81a2e9b`) is not in this base. The Tech Lead reconciles it at integration.
