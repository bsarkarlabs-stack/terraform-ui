# Enterprise benchmark review, 29 Dec 2026

Status: analyst review for the Project Manager and the Senior Tech Lead. Not an approved roadmap. No application code, configuration, phase file, `status.md` or `decisions.md` was changed. The only shared file touched is the E section of `INFRASTRUCTURE_GAP_TASKS.md` (copied to this branch and edited there only; not committed to `int/project`).

- Branch: `review/enterprise-benchmark`. Base of this branch: `62656bc`.
- Head reviewed: `int/project` at `6a67d56` (migration chain merge). Dashboard and API paths changed by 44 commits since `62656bc`. The 15 gap statuses below were re-checked against the head code. Other matrix rows were not re-checked line by line.
- Read date for every external source: 29 Dec 2026. Sources are listed in section 3.
- Earlier pass: `docs/reviews/enterprise-platform-benchmark.md` and `docs/design/dashboard-capability-matrix.md` (both at `984c375`). This review confirms, corrects or extends them. It does not repeat them unchecked.

## 1. Summary

- Dashboard: 21 route pages and 14 menu items (verified on `6a67d56`, `web/app/**/page.tsx` and `web/components/Nav.tsx`). The earlier matrix's 15 gaps (N1 to N15) were checked against the head: the code checks in section 2 confirm the absence of each one that was grepped. No gap was found closed.
- Backlog E section: 8 existing entries updated, 12 new entries added (E-9 to E-20), 0 closed.
- Essential findings (gate a stage): E-2 and E-5 (Stage G), E-20 (Stage G), E-19 (Stage G, conditional on a private EKS endpoint), E-3 (Stage I).
- Owner decisions needed: 6 (section 5).
- Prior-pass claims corrected: drift detection is not absent from the roadmap (it is `L-4` in `.claude/tasks/08-later.md`); HCP audit retention is 14 days and confirmed; Spacelift audit retention is 30 days (new); the HCP enforcement-level claim was not re-verified; the Stage K gap is still a roadmap gap, but a `stage-k/onboarding-wizard` branch is named in `status.md`.

## 2. Dashboard review (head `6a67d56`)

Status key: Implemented, Partial, Planned, or Gap (new). Row-level detail stays in `docs/design/dashboard-capability-matrix.md`.

| Page (route) | Status at head | Notes for this review |
|---|---|---|
| Dashboard `/` | Implemented | Deployment runs panel is a placeholder (Planned G). Cross-project view is E-17. |
| Projects `/projects`, `/projects/new` | Implemented | Creator becomes project admin. |
| Project overview `/projects/[id]` | Partial | Policy label is text only (G). |
| Project settings `/projects/[id]/settings` | Partial | No Git URL, backend or account role mapping. |
| AWS accounts `/accounts` | Implemented (reference only) | Connection test missing: E-8. |
| Environments `/environments` | Partial | No discovery status: E-6. Create or edit is planned (GAP-1, GAP-3). |
| Inventory `/inventory` | Implemented | List is unbounded: E-9. |
| Resource catalog `/catalog` and `/catalog/[type]`, `/catalog/subnet` | Partial | Discovered list capped at 100 with no next page: E-9. Subnet form is a preview and check only. |
| New change `/requests/new` | Implemented | Modify uses an inventory item; typed fallback is an owner question (earlier matrix section 15). |
| Change requests `/requests` | Implemented | No withdraw: E-4. No filters beyond state: E-10. |
| Request detail `/requests/[id]` | Partial | Inventory link not shown: E-13. Cost warning: E-14. Checks and plan are placeholders (F, G). |
| Request diff `/requests/[id]/diff` | Implemented | Redaction count and truncation alerts are shown. |
| Request plan `/requests/[id]/plan` | Planned (G) | Approve and reject need the `approve` permission, which no role has yet (`api/app/auth/rbac.py`). |
| Deployments `/deployments` | Planned (G) | Placeholder. |
| Integrations `/integrations` | Implemented (status only) | Connection test missing: E-8. Enrollment is planned (E). |
| Secrets `/secrets` | Planned | Placeholder; design only. |
| Users `/users` | Partial | No role reference: E-15. Remove has no confirmation step: E-15. |
| Audit log `/audit` | Implemented | Filters work. The word "export" in the page code is a component name, not a feature. Export missing: E-3. |
| Navigation (14 items, 4 groups) | Partial | Menu shows every item to every role. Denial is shown by the page, not hidden. This is a deliberate design; no E entry. |
| Platform admin settings | Gap | E-16. |

Verified on the head: the 14 menu items; all 21 routes; no withdraw action or route; no `/test` route in the API routers; no `limit` or `offset` on `GET /inventory` (`api/app/routers/inventory_api.py`); the discovered catalog cap of 100 (`web/lib/catalog-view.ts`); `request_inventory_refs` used only in the API (`api/app/db/inventory.py`, `api/app/services/inventory.py`); no advisory or blocking field on check results; no state-lock code in `api/app/services`.

## 3. Sources (read 29 Dec 2026)

| ID | URL | Used for |
|---|---|---|
| F1 | https://developer.hashicorp.com/terraform/cloud-docs/api-docs/audit-trails | HCP audit retention: "HCP Terraform retains 14 days of audit log information". `GET /organization/audit-trail`; Standard and Premium editions; not available for Terraform Enterprise. |
| F2 | https://developer.hashicorp.com/terraform/cloud-docs/workspaces/health | HCP drift detection (health assessments). Reports drift and proposes changes; "HCP Terraform will not modify your infrastructure as part of an assessment." Standard and Premium editions. |
| F3 | https://developer.hashicorp.com/terraform/cloud-docs/workspaces/state | HCP state versions retained; rollback to a known good version through the UI; warning on orphaned resources; workspace stays locked after rollback. Encryption at rest not described. |
| F4 | https://developer.hashicorp.com/terraform/cloud-docs/users-teams-organizations/single-sign-on | HCP SSO page names SAML only. Non-owner members must sign in through SSO once it is enabled; owners keep password access. |
| F5 | https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement | Failed policies can stop a run depending on enforcement level; permitted users can override; policy results are shown per policy set. The level definitions are on another page that was not read. |
| F6 | https://docs.spacelift.io/concepts/stack/drift-detection | Spacelift drift detection: cron schedule; detection runs only on private workers; reconciliation creates a tracked run that follows auto-deploy and plan policies; Business plan or higher. |
| F7 | https://docs.spacelift.io/integrations/audit-trail | Spacelift audit trail: "Logs are kept for 30 days."; export by signed webhook (`X-Signature`); no query API described; Enterprise plan only. |
| F8 | https://docs.spacelift.io/concepts/policy/ | Ten policy types; approval policies return approve or reject; plan policies use deny and warn and cannot approve; timeouts. |
| F9 | https://docs.envzero.com/docs/drift-detection (the docs.env0.com URL redirects here) | env0 drift: cron schedule (minimum one day on lower plans, one hour on Enterprise); status changes to Drifted; "Drift detected" event; remediation is automatic or manual as a separate option. |
| F10 | https://docs.scalr.io/docs/drift-detector | Scalr drift: per environment; checks spread across a window; pauses after five unactioned drift runs; Ignore, Sync State and Revert Infrastructure, each started by a user with `runs:create`. The page states no automatic remediation. |
| F11 | https://docs.envzero.com/guides/admin-guide/audit-logs | env0 audit: events for most create, update and delete requests; no retention period stated; "Fetch Audit Logs" API with filters; forwarding to Datadog and Splunk; `View Audit Logs` permission. |
| F12 | https://www.runatlantis.io/docs/command-requirements.html | Atlantis apply rules: approved by someone other than the author, mergeable, undiverged. Approval is not tied to a specific plan. "anyone that can comment on the pull request can run the actual `atlantis apply` command." |
| F13 | https://www.runatlantis.io/docs/locking.html | Atlantis locks per directory and workspace; unlocks when the PR is merged or closed, or on `atlantis unlock`; global apply lock; state storage handled by the Terraform backend (not named). |

Not re-read in this pass (carried from the earlier pass, marked as such): HCP policy sets and RBAC roles (S2, S3); HCP run tasks (S5); Spacelift spaces and stack dependencies (S9, S10); env0 approval policy input (S12); Scalr policy checks (S15, S16). Scalr learning-center articles were not used as sources. Two search-only leads are not used: the env0 audit excerpt from search, and the Spacelift built-in audit changelog (January 2025).

## 4. Findings: what changed since the earlier pass

Confirmed:
- HCP audit retention is 14 days (F1). Audit trails need Standard or Premium.
- Atlantis approval is not bound to a plan and any commenter can apply (F12). Our plan-hash binding is a real difference.
- Atlantis locks per directory and workspace (F13).
- Audit export is absent on the head. The architecture (4.2) requires "Filter and export".

Corrected or extended:
- Drift detection is not "absent from every phase file". `.claude/tasks/08-later.md` L-4 already plans a read-only scheduled plan. It is now E-18. Vendor evidence: HCP reports only (F2); Spacelift reconciles through a tracked run only when enabled and needs private workers (F6); env0 offers automatic or manual remediation (F9); Scalr has no automatic remediation (F10).
- Spacelift audit retention is 30 days, export is by signed webhook, and it is an Enterprise feature (F7). Earlier, retention was unknown.
- Spacelift policy types now read as ten, including approval rules that approve or reject, and plan policies that cannot approve (F8). The earlier claim that one denial overrides an approval was not re-verified.
- The HCP enforcement levels (hard, soft, advisory) are not defined on the page read (F5). Treat the earlier S2 claim as unverified in this pass.
- env0 audit retention is not stated on its audit page (F11). Earlier claims about env0 retention do not apply.
- HCP state can be rolled back through the UI, with a warning on orphaned resources (F3). Our platform has no state-lock code on the head.
- HCP SSO is documented for SAML only, with enforcement for non-owner members (F4). Production identity is the architect's M12; this review adds no separate E entry.
- Stage K: the architecture roadmap still lists stages A to J only. `status.md` names a `stage-k/onboarding-wizard` branch. This is a roadmap gap, not an open branch question. It stays with the Tech Lead.

Prior-pass point dispositions:
- Production identity and SSO: covered by M12 (architect, Stage J). No new E entry.
- Private execution path for UAT apply: E-19 (runner model). Essential only for an EKS-dependent stack.
- Drift detection: E-18 (extends L-4).
- Policy engine before approval: E-1 (advisory or blocking per check) and E-2 (plan review shows check results before approval). No second policy language (out of scope; decisions.md).
- Audit export and retention: E-3.
- State backend: E-20.
- Runner model: E-19.

## 5. Backlog changes (E section of INFRASTRUCTURE_GAP_TASKS.md)

Mapping: earlier matrix IDs N1 to N15 are given the E IDs below. Duplicates were merged, not added twice. N1 and N2 share one ID because both are "list without paging". N13 and the remove-confirmation issue share E-15. N3 is E-4.

Updated (existing E-1 to E-8): E-1, E-2, E-3, E-4, E-5, E-6, E-7, E-8.
New: E-9 to E-20. Closed: none.

| ID | Recommendation | Priority | Status at head | Team and phase | Change this pass |
|---|---|---|---|---|---|
| E-1 | Each validation check recorded as advisory or blocking | recommended | open (no field on head) | Stage F, F.10 | Updated. Vendor pattern: HCP run tasks and policy results (F5); Spacelift plan policies warn or deny (F8). |
| E-2 | Approval with approver identity and plan hash, shown in the UI; plan review shows check results before approval | essential for G | open (`approve` permission unused) | Stage G | Updated. Adds the check-result requirement. Atlantis gap confirmed (F12). |
| E-3 | Audit export (CSV or JSON) with filters, plus retention statement | essential for I | open (no export) | Stage I | Upgraded from recommended. Architecture 4.2 requires export. Retention vendor facts: HCP 14 days (F1); Spacelift 30 days with webhook export (F7); env0 API and forwarding (F11). No automatic deletion stays (decisions.md). |
| E-4 | Requester can withdraw a Pending request | optional | open (no action or route) | Stabilization follow-up, after C | Updated (= N3). The earlier "common in reviewed tools" claim is removed; no vendor page checked. Owner decides (decision D-6). |
| E-5 | Designated approver per target (UAT auto, SBE and production manual) | essential for G | open | Stage G, decisions.md Q3 | Updated. Atlantis lets any commenter apply (F12); the platform must record the approver. |
| E-6 | Per-target status and last discovery run on the environment page | recommended | open (verified) | Stage D follow-up | Updated (= N8). |
| E-7 | Monitoring view: expired leases, lost sessions, retries | recommended | open (verified) | Stage E | Updated (= N9). |
| E-8 | Connection test (`POST /connections/{id}/test`), read-only | recommended | open (no route) | Stage D follow-up | Updated (= N7). Architecture 10.2 requires it. |
| E-9 | Paged lists with next page: inventory, selectors, discovered catalog | recommended | open (verified: no limit or offset; cap 100) | Stage D follow-up, before GAP-6 | New (= N1 and N2). |
| E-10 | Change-request filters: origin, operation, date range | optional | open | Stage C follow-up | New (= N4). |
| E-11 | Notifications for approval requests, failures and drift (channel chosen by owner) | recommended | open | Stage G (with approvals) | New (= N6). Vendor pattern: Spacelift notification policies (F8); env0 "Drift detected" event (F9); HCP alerts for continuous validation (F2). |
| E-12 | Module and variable view from Terraform source discovery | optional | open | Stage D or E follow-up | New (= N10). |
| E-13 | Request detail shows the inventory item a modify changes | recommended | open (verified: stored in the API, not shown) | Stage D.7 follow-up | New (= N11). |
| E-14 | Cost-impact warning before approval | optional | open | Stage G or later | New (= N12). env0 has a cost step before approval (earlier pass, not re-read). Needs an external estimator. |
| E-15 | Role reference page; confirmation step for member removal | optional | open | Stage C follow-up | New (= N13, plus the remove-confirmation finding). |
| E-16 | Platform admin settings page (global config, MCP token status, connection health) | optional | open | Stage I | New (= N14). |
| E-17 | Cross-project health for platform admins | optional | open | Stage J | New (= N15). |
| E-18 | Drift detection: scheduled read-only plan, report only; any remediation is a normal new request | recommended | planned (08-later L-4); not built | Stage I or J | New. Extends L-4. Vendor evidence: F2, F6, F9, F10. Not essential: no stated requirement breaks. Note: the "Not now" line in section 2 says drift detection has "details unverified". That line is the PM's to update. |
| E-19 | Execution path for a private endpoint: a self-hosted runner in the client network for EKS-dependent stacks; no vendor runtime | essential for G on any private-endpoint stack (conditional) | open (not designed) | Stage G; L-6; architecture line 390 | New. Vendor runner models: HCP agents outbound-only (earlier pass S6); Spacelift drift needs private workers (F6); env0 self-hosted runners (earlier pass S13). Our design keeps GitHub Actions with OIDC. |
| E-20 | State lock per stack, state version recorded at approval, documented recovery (no UI rollback; rollback is a new reviewed request) | essential for G | open (no lock code on head) | Stage G, with L7 | New. Vendor pattern: HCP state versions and UI rollback (F3). Cross-review with the architect on the locking mechanism (architecture line 687 names an S3 backend with locking). |

Stage gates: only essential items gate a stage. E-2, E-5, E-19 (conditional) and E-20 gate Stage G. E-3 gates Stage I. Everything else waits for its phase.

## 6. Decisions the owner needs

Each question is a decision, not a fact. Recommendations are the analyst's view, for the Tech Lead to cross-review with the architect.

- D-1 (E-3, audit export): Export only from the dashboard (CSV or JSON with filters) at Stage I; or also forward events to an external sink before the pilot. Recommendation: dashboard export at Stage I; forwarding only if a client requires it. Retention stays with no automatic deletion.
- D-2 (E-19, runner model): Which runner runs UAT plan and apply. Options: (a) GitHub-hosted runner, only if the UAT EKS endpoint is public and allowed by policy; (b) self-hosted runner in the client network. Recommendation: decide per target once the UAT endpoint is known. No vendor runtime is added.
- D-3 (E-18, drift): Is drift reporting wanted before the pilot, or at Stage I or J? Recommendation: report-only scheduled plan (L-4) at Stage I or J; no automatic remediation.
- D-4 (E-11, notifications): Which channel approvers use for the pilot: dashboard queue only, or one external channel (email or chat). Recommendation: dashboard queue plus one channel the owner picks; the choice is not made here.
- D-5 (E-20, state): Lock and recovery mechanism for the state backend. Options: S3 backend with native locking, or a lock table. Recommendation: lock per stack; rollback only by a new reviewed request. The architect decides the mechanism.
- D-6 (E-4, withdraw): Should a requester be able to withdraw a Pending request? Options: yes, at Stage C follow-up; or no, an approver rejects it. Recommendation: yes (optional, low cost). No vendor evidence is claimed.

## 7. Not verified

- HCP apply confirmation (run-states page returned 404 in the earlier pass; not re-read).
- HCP enforcement level definitions (on "Manage policy sets", not read).
- HCP RBAC roles beyond Read and Write (earlier pass S3).
- Spacelift: whether approval policies apply to every tracked run; the audit query API (none described); data residency.
- Scalr: self-hosted or agent model; the billing claim conflicts between the docs page and learning-center articles, so it is not used.
- env0: retention period; remediation trigger details beyond "automatic or manual"; approval policy interaction with custom RBAC (search excerpt only).
- Atlantis: state storage location (the backend is not named on the page).
- Price and plan tiers are out of scope and are not claimed.

## 8. Relation to other reviews

- The architect owns feasibility and security (H, M, L). E-19 and E-20 need the architect's cross-review before any stage starts.
- The architect's M12 covers SSO. This review adds only the HCP evidence (F4), which the architect may use.
- The Tech Lead owns the final gap analysis and the placement of E entries.
