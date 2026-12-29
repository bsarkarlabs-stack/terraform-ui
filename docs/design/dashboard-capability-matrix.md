# Dashboard capability matrix

Status: analyst review, 29 Dec 2026, branch `review/enterprise-benchmark`. Read-only review of the code at `62656bc`. No application code was changed.
Companion: [enterprise-platform-benchmark.md](../reviews/enterprise-platform-benchmark.md). The Tech Lead owns the final gap analysis.

## Status key

- **Implemented**: works end to end with the API and the local test identity.
- **Partial**: visible in the UI or API, but a required part is missing or read-only.
- **Planned**: a phase file or the architecture defines it, and the code does not do it yet. Named stage is given.
- **Gap**: not in any phase file or decision, or the architecture asks for it and no task exists. These are the new gaps, numbered N1 to N13 in section 4.

Permission names are from `api/app/auth/rbac.py`: `read`, `create_request`, `read_audit`, `manage_project`. Roles: viewer, requester, approver, auditor, admin. The approver role has no approve permission yet (Stage G).

Evidence paths are relative to the worktree root.

## 1. Navigation and shell

| Area | Menu or option | Required inputs | Actions | Filters or selectors | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Shell | Project switcher (header) | Project (select) | Switch project (`?project=` slug) | Projects you belong to | Member | Unknown project: not-found page (same as unauthorized) | Selected project | Implemented | `web/components/ProjectSwitcher.tsx`, `web/lib/project-session.ts` |
| Shell | Live updates indicator | none | Automatic SSE reconnect with replay | per project | Member (read) | Reconnect with `Last-Event-ID` | connecting, live, reconnecting | Implemented | `web/components/LiveUpdates.tsx`, `api/app/routers/events_api.py` |
| Shell | Error and not-found pages | none | Retry | none | any | API unreachable: error state with retry; no raw error text | error, not-found | Implemented | `web/app/error.tsx`, `web/components/ApiStates.tsx` |
| Shell | Navigation: 14 menu items in 4 groups (Overview, Infrastructure, Changes, Admin) | none | Links | none | Items are shown to everyone; the API refuses what the role cannot do | none | active item | Partial | `web/components/Nav.tsx`. Menu hides nothing by role; disabled or forbidden states are shown on the page instead |

## 2. Overview

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Dashboard `/` | KPI cards: Targets, Open requests, Needs correction, Failed, Agents with fresh heartbeat | none | none | per project | read | API failure shows "-" | counts | Implemented | `web/app/page.tsx` |
| Dashboard | Targets table (top) | none | link to AWS accounts when empty | none | read | error state | target status | Implemented | `web/app/page.tsx` |
| Dashboard | Recent requests (last 5) | none | link to request | none | read | error state | state badge | Implemented | `web/app/page.tsx` |
| Dashboard | Connections summary | none | link to Integrations | none | read | error state | reference counts | Implemented | `web/app/page.tsx` |
| Dashboard | Deployment runs | none | none | none | read | placeholder | "not connected" | Planned (Stage G) | `web/app/page.tsx` |
| Dashboard | All projects cards | none | open project | none | member | error state | role | Implemented | `web/app/page.tsx` |
| Dashboard | Dashboard-level alerts for failed or stuck work | none | none | none | read | none | counts only, no list | Gap (N9) | none |
| Projects `/projects` | Projects you belong to (table: name, your role, description) | none | open project | none | member | error state | role | Implemented | `web/app/projects/page.tsx` |
| Projects | Create project button | none | opens `/projects/new` (platform admin only) | none | platform admin (`me`) | API refuses for non-admin (403) | none | Implemented | `web/app/projects/page.tsx` |
| Create project `/projects/new` | Name, slug, description | Name (required), slug (unique), description (optional) | Create; creator becomes project admin | none | platform admin | field errors (400); duplicate slug 409 | field errors | Implemented | `web/components/ProjectForms.tsx`, `api/app/routers/project_admin_api.py` |
| Project overview `/projects/[id]` | Name, short name (slug), your role, policy label | none | New change, Project settings | none | member | not found: 404 page | policy label (text) | Partial: policy label is text only; approval policies are Stage G | `web/app/projects/[id]/page.tsx` |
| Project overview | Targets and environments table | none | Open AWS accounts when empty | none | read | error state | target status | Implemented | same |
| Project settings `/projects/[id]/settings` | Name, policy label, description | Name required; policy label names the approval policy set | Save (PATCH) | none | `manage_project` (admin) | field errors 400; "No settings to change" | field errors | Partial: no Git URL, workflow repo, backend or account role mapping on this page (architecture 4.2) | `web/app/projects/[id]/settings/page.tsx`, `web/components/ProjectForms.tsx` |

## 3. Infrastructure

| Page | Option | Required inputs | Actions | Filters or selectors | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| AWS accounts `/accounts` | AWS account references table | none | none | none | read | error state | connection status, status | Implemented | `web/app/accounts/page.tsx` |
| AWS accounts | Add account reference form | Label (unique), environment (uat, staging, production, other), account reference (required, no 12-digit ID, no ARN), read role reference (optional, no ARN) | Add | none | `manage_project` (admin) | Refused: 12-digit ID or ARN, secret-like value (400 with field). Duplicate label 409 | field errors | Implemented (reference only; no AWS check) | `web/components/ManageForms.tsx`, `api/app/routers/project_admin_api.py` |
| AWS accounts | Connection test (verify role, STS identity) | none | Test connection | none | admin | none | none | Gap (N7). Architecture 10.2 lists `POST /connections/{id}/test`; no task | `SBE_AI_Terraform_Platform_Architecture.md` 10.2 |
| AWS accounts | Repository references table | none | none | none | read | error state | status | Implemented | `web/app/accounts/page.tsx` |
| AWS accounts | Add repository reference form | Label, repository (owner/name), default branch | Add | none | admin | 400 with field reason; duplicate label 409 | field errors | Implemented (stored by name; no GitHub call) | `web/components/ManageForms.tsx` |
| Environments `/environments` | Targets table (target, environment, region, status) | none | none (read-only) | none | read | error state | status | Partial: no create or edit. Planned GAP-1 and GAP-3 | `web/app/environments/page.tsx`, `.claude/tasks/02h-architecture-gap-tasks.md` |
| Environments | Target health: last discovery run, source status | none | none | none | read | none | none | Gap (N8) | target list does not show discovery status |
| Inventory `/inventory` | Filters: target, resource type, source status, deployment status, ownership status | Selects | Apply filters | the five filters above | read | invalid value dropped server-side; target not visible: 404 | filter values | Implemented | `web/app/inventory/page.tsx`, `web/lib/inventory-view.ts` |
| Inventory | Inventory table: type, name, identifier, target, Terraform address, state, deployment, ownership, source, observed time | none | Request a change (for eligible modify rows) | filters | read | "No inventory items match" empty state | three status fields kept separate; state badge | Implemented | same |
| Inventory | Discovery run per target (Run discovery button, pending panel) | none | Start discovery run (202, with `Idempotency-Key`) | target | `create_request` to start; `read` to list runs | disabled while a run is running for that target | "running", pending reason | Implemented | `web/components/DiscoveryRunButton.tsx`, `api/app/routers/inventory_api.py` |
| Inventory | Discovery run history | none | none | none | read | none | run status | Partial: API `GET /discovery/runs` exists; no run list on the page | `api/app/routers/inventory_api.py` |
| Inventory | Import eligibility (per item) | none | none | none | read | none | eligible, locked, unknown (API only) | Partial: API done (D12-2); no UI, D12-3 moved to Stage E | `api/app/routers/inventory_api.py`, `.claude/tasks/02d-stage-d-aws-discovery-inventory.md` |
| Inventory | Pagination | none | none | none | read | list is unbounded (no limit or offset) | none | Gap (N1) | `api/app/routers/inventory_api.py`, `api/app/services/inventory.py` |
| Inventory | State meanings legend | none | none | none | read | none | legend | Implemented | `web/app/inventory/page.tsx` |
| Resource catalog `/catalog` | Views: Enabled (default), Discovered, Blocked, with counts | none | switch view | state; search on Discovered | read | API unreachable message | counts, provider version | Implemented | `web/app/catalog/page.tsx` |
| Resource catalog | Discovered search (type name) | Search text | search | name contains | read | "Showing N of M. Narrow the search" | count | Partial | same |
| Resource catalog | Discovered list paging | none | none | none | read | list silently capped at 100 with message only; no next page | none | Gap (N2). Note the approved reference catalog for instance types (decisions.md) is separate and planned, GAP-6 | `web/app/catalog/page.tsx` |
| Resource catalog | Resource type detail: generic form (preview) | per field (catalog-driven) | Copy prompt; Create request disabled on this page | none | read | unsupported nested required fields listed; blocked: 404 | "Temporary" notice | Partial: form submission not connected here; redirected to New change | `web/app/catalog/[type]/page.tsx`, `web/components/ResourceRequestForm.tsx` |
| Subnet form `/catalog/subnet` | Target, VPC (selector), subnet name, CIDR, AZ, route table | Target (select); VPC (required); name; CIDR; AZ; route table | Check (server action); preview Terraform files; no write | VPC, AZ and route table selectors | read | CIDR format and overlap checked on server; unavailable notice | valid or errors; check status | Implemented (preview, checks only) | `web/components/SubnetForm.tsx`, `web/app/catalog/subnet/actions.ts`, `api/app/routers/subnets.py` |
| Selectors (API) | AMI, VPC, subnet, security group, route table, instance profile | none | none | target and kind | read | none | none | Partial: no instance type selector; unbounded results (N1) | `api/app/routers/inventory_api.py` |

## 4. Changes (requests)

| Page | Option | Required inputs | Actions | Filters or selectors | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| New change `/requests/new` | Target and resource type (enabled only) | Target (select), type (select, enabled types) | Show form | none | read | catalog unreachable: error state; no enabled type: empty state | none | Implemented | `web/app/requests/new/page.tsx` |
| New change | Operation: create or modify | Operation (radio) | switch | none | `create_request` | none | none | Implemented | `web/components/NewChangeForm.tsx` |
| New change | Summary | Summary (required, max 200) | none | none | `create_request` | field error | none | Implemented | `web/components/NewChangeForm.tsx` |
| New change | Existing resource (modify) | Item from inventory (only managed, verified rows) | none | list from server | `create_request` | Unmanaged refused; server re-checks item | none | Implemented (D.10-3) | `web/components/NewChangeForm.tsx`, `web/lib/selector-fields.ts` |
| New change | Typed reference (modify fallback) | free text | none | none | `create_request` | disabled when an item is chosen | labelled "unverified" | Partial: fallback is unverified; the owner decision on whether a modify must always carry an item is open (status.md) | `web/components/NewChangeForm.tsx` |
| New change | Resource fields (catalog-driven) and selectors | Per form field; selectors replace typed IDs | Create change request (`Idempotency-Key`) | selector options from API | `create_request` | 400 with field errors; 409 conflict; sending state | busy state | Implemented | `web/components/NewChangeForm.tsx`, `web/app/requests/new/actions.ts` |
| Change requests `/requests` | State filter (8 states) | State (select) | Apply | state | read | invalid state dropped | state badge | Implemented | `web/app/requests/page.tsx` |
| Change requests | Table: ID, summary, target, operation, origin, state, created | none | open request | state | read | error or not-found | state badge, origin | Implemented | same |
| Change requests | Pagination | none | Previous, Next | page size 25 | read | "No more requests" | page number | Implemented | same |
| Change requests | Filter by origin, operation or date range | none | none | none | read | none | none | Gap (N4) | none |
| Change requests | Withdraw or cancel a Pending request | none | Cancel | none | requester | none | none | Gap (N3) | none |
| Change requests | Retry a Failed request | none | Retry (`POST .../retry`) | none | requester or admin | none | none | Planned: 02b B.6 (unchecked); no endpoint, no button | `.claude/tasks/02b-stage-b-backend.md` line 45 |
| Request detail `/requests/[id]` | Progress timeline | none | none | none | read | off-path states shown separately | current step | Implemented | `web/app/requests/[id]/page.tsx` |
| Request detail | Lease holder (agent name) | none | none | none | read | none | "Claimed by" or "No agent" | Implemented | same |
| Request detail | Request fields and configuration | none | none | none | read | none | none | Implemented (configuration echoed; secrets refused on input) | same |
| Request detail | Link to inventory item modified | none | open item | none | read | none | none | Gap (N11). `request_inventory_refs` is stored (D.7 migration), not shown | `.claude/tasks/02d-stage-d-aws-discovery-inventory.md` |
| Request detail | Cost-impact warning before submit or plan | none | none | none | read | none | none | Gap (N12) | `SBE_AI_Terraform_Platform_Architecture.md` 4.3 |
| Request detail | Checks (validation) | none | none | none | read | placeholder | "not built yet" | Planned: Stage F | same |
| Request detail | Plan (summary) | none | none | none | read | placeholder | "No plan yet" | Planned: Stage G | same |
| Request detail | History table (from, to, actor, reason, time) | none | none | none | read | "No events recorded" | none | Implemented | same |
| Request code diff `/requests/[id]/diff` | Changed files list | none | none | none | read | "No code yet" empty state | none | Implemented | `web/app/requests/[id]/diff/page.tsx` |
| Request code diff | Diff view | none | none | none | read | truncated alert; redaction count alert | none | Implemented | same, `web/components/DiffView.tsx` |
| Request code diff | Before and after per resource, sensitive values redacted | none | none | none | read | none | none | Planned: Stage F or G (owner decision, 29 Dec: plan impact view in G) | `docs/decisions.md` |
| Request plan review `/requests/[id]/plan` | Plan summary, creates, updates, destroys, replacements | none | none | none | read | placeholder | "not connected yet" | Planned: Stage G | `web/app/requests/[id]/plan/page.tsx` |
| Request plan review | Approve and reject buttons | Reason (planned) | Approve, Reject | none | `approve` | none | none | Planned: Stage G (06-approval-apply) | `web/app/requests/[id]/plan/page.tsx` |

## 5. Deployments and approvals

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Deployments `/deployments` | Run list (plan and apply history, approver) | none | none | target, state | read | placeholder | "not connected" | Planned: Stage G | `web/app/deployments/page.tsx` |
| Deployments | GitHub run link, step state, sanitized log, retry | none | retry eligible step | none | admin | none | none | Planned: Stage G, H | `.claude/tasks/06-approval-apply.md` |
| Approvals | Approval queue | none | approve, reject | target | `approve` | rule: approver is not the requester (planned) | pending | Planned: Stage G | `.claude/tasks/06-approval-apply.md` |
| Approval policy per target | Policy label | Label (text) | none | none | admin | none | label | Partial: label is text; rules are Stage G | `web/components/ProjectForms.tsx` |

## 6. Integrations, agents and MCP

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Integrations `/integrations` | Cursor agents: active sessions table (name, execution mode, status, last heartbeat) | none | none | page (25 per page) | read | page past the end: link to last page | active, disconnected, ended | Implemented | `web/app/integrations/page.tsx`, `api/app/routers/platform_api.py` |
| Integrations | Session history table | none | none | page | read | same | status | Implemented | same |
| Integrations | Background execution | none | none | none | read | "not configured" | status text | Implemented (shown as not configured) | same |
| Integrations | Systems table: AWS accounts, source repositories, GitHub Actions, HashiCorp Terraform MCP | none | none | none | read | none | "Not connected" for GitHub Actions and HashiCorp MCP | Implemented as status only | same |
| Integrations | Enrollment code for a Cursor agent (single use, project bound) | none | issue, revoke | none | admin | none | none | Planned: Stage E (02e) | `.claude/tasks/02e-stage-e-cursor-integration.md` |
| Integrations | Test connections | none | test | none | admin | none | none | Gap (N7) | none |
| MCP (API) | Tools: server_status, list_pending_requests, claim_request, get_request_configuration, heartbeat, report_progress, get_project_context, create_request_from_cursor, get_aws_inventory, get_deployment_result, get_terraform_schema, update_request_status, submit_code_diff | none | none | none | scoped by `SBE_MCP_PROJECTS` and project role | refused calls audited | none | Implemented (get_deployment_result returns not-configured) | `api/app/mcp_server.py` |
| MCP | HashiCorp Terraform MCP (registry tools only) | none | none | none | admin | none | "Not connected" | Planned: Stage E.21 | `docs/decisions.md` |

## 7. Secrets

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Secrets `/secrets` | Secret references list (name, location) | none | none | none | read | placeholder | "Not built yet" | Planned: design in `docs/design/secrets-and-credentials.md`; tasks in phases E.24, F, G, H, I | `web/app/secrets/page.tsx` |
| Secrets | Add, verify, rotate, revoke, disconnect reference | Name, provider, reference (never a value) | as listed | none | admin; two-person rule for production (owner decision open) | refuse values that look like secrets (exists for connections) | none | Planned (open owner decisions O-1 to O-7) | `docs/decisions.md` |
| Secrets | Secret values | never shown | none | none | none | none | none | Out of scope by design | `docs/design/secrets-and-credentials.md` |

## 8. Users, teams and RBAC

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Users and roles `/users` | Members table (login, name, role) | none | none | none | read | error or not-found state | role | Implemented | `web/app/users/page.tsx` |
| Users | Add existing user | Login (must be an active user), role (select) | Add | none | `manage_project` (admin) | 400 field "No active user has this login"; 409 when last admin | field errors | Implemented | `web/components/ManageForms.tsx`, `api/app/routers/project_admin_api.py` |
| Users | Change role | Role (select) | Change | none | admin | You cannot change your own membership (403); last admin protected (409) | per-row notice | Implemented | same |
| Users | Remove member | none | Remove (with confirm-less one click) | none | admin | last admin protected (409); self refused | per-row notice | Partial: no confirmation step | same |
| Users | Role reference (what each role may do) | none | none | none | read | none | none | Gap (N13) | none |
| Users | Create or invite a user, deactivate a user, SSO | none | none | none | platform admin | none | none | Planned: D2 and Stage I (owner decision: company SSO later) | `docs/design/auth.md`, `docs/decisions.md` |
| Users | Teams | none | none | none | none | none | none | Planned: auth design (team concept not in the role model); unverified need | `docs/design/auth.md` |
| Platform admin | Settings page (global settings, MCP token status) | none | none | none | platform admin | none | none | Gap (N14). No page exists; MCP token rotation is planned in Stage I | `docs/decisions.md` |

## 9. Audit and monitoring

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Audit log `/audit` | Filters: outcome (all, allowed, denied), action (free text), request code, from date, to date | Form fields with max length | Apply | the five filters | `read_audit` (auditor, admin); others 403 | invalid filters dropped; denied actions kept | outcome | Implemented | `web/app/audit/page.tsx`, `web/lib/audit-filters.ts` |
| Audit log | Table: when, who, action, item (link to request), outcome | none | open request | filters | `read_audit` | "No event matches this filter" | outcome | Implemented | same |
| Audit log | Pagination (50 per page) | none | Previous, Next | page | `read_audit` | none | page number | Implemented | same |
| Audit log | Export (CSV or JSON) | none | Export | filters | `read_audit` | none | none | Gap (N5). Architecture 4.2 says "Filter and export"; no task | `SBE_AI_Terraform_Platform_Architecture.md` 4.2 |
| Audit log | Plan ID and workflow run ID columns | none | none | none | `read_audit` | none | none | Planned: Stage G (architecture 4.2) | same |
| Monitoring | Stuck, lost or expired work (expired leases, lost sessions, retries) | none | none | none | read | none | none | Gap (N9). Recovery exists in the API (B.6); no operator view | `.claude/tasks/02b-stage-b-backend.md` |
| Notifications | Notification centre or channel (approval requests, failures) | none | none | none | read | none | none | Gap (N6). Notification policies exist in other products (benchmark S8); not planned in phase files | none |

## 10. Multi-client and onboarding

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Projects (multi-client) | Projects switcher, per-project data isolation | none | switch | none | member | 404 for unknown or unauthorized | none | Implemented | `web/components/ProjectSwitcher.tsx`, `api/app/auth/rbac.py` |
| Onboarding wizard | New client: register identity, connect repo, AWS accounts, stacks, backend, test plan | multi-step | none | none | platform admin | none | none | Planned: Stage J (architecture 13); "Stage K" referenced by agent definitions but not in the roadmap | `.claude/tasks/08-later.md`, section 8 of the benchmark |
| Dashboard cross-project overview | Health of all projects | none | none | none | platform admin | none | none | Gap (N15); optional | none |

## 11. Stacks, modules and variables (Terraform source views)

| Page | Option | Required inputs | Actions | Filters | Permission | Validation and errors | Status indicators | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| Stacks | Stack list (source directory, backend key, enabled) | none | none | target | read | none | enabled or disabled | Partial: `stacks` table exists; no API list, no page | `api/app/db/schema.py` |
| Stacks | Create or edit a stack | source directory (must exist in verified source), state key (unique per project) | Create | none | admin | GAP-1 and GAP-4 rules | none | Planned: GAP-1, GAP-2, GAP-4 (02h) | `.claude/tasks/02h-architecture-gap-tasks.md` |
| Terraform repositories | Repository, branch, source revision, scan status | none | none | none | read | source status shown in inventory only | source status | Partial: inventory shows source status; no repository or revision view | `web/app/inventory/page.tsx` |
| Modules and variables | Module and variable list from Terraform source discovery | none | none | none | read | none | none | Gap (N10). Source discovery (D.3) stores root metadata only; GAP-5 adds root metadata | `.claude/tasks/02h-architecture-gap-tasks.md` |

## 12. Summary counts

Counted by script over the status column of the tables in sections 1 to 11 (rows, not distinct items):

| Status | Rows |
|---|---|
| Implemented | 48 |
| Partial | 14 |
| Planned | 19 |
| Gap (rows; see section 14 for the 15 distinct gap IDs) | 17 |
| Other (out of scope by design) | 1 |
| Total | 99 |

Rows that say "Implemented" with a limitation are counted as implemented; the limitation is stated in the row. Items in the catalog and inventory are counted once per row, not per AWS resource.

## 13. Notes on evidence quality

- Discovery start (`POST /discovery/runs`) requires `create_request`, read in `api/app/routers/inventory_api.py`.
- Stage C and D status is taken from `status.md` and the code at `62656bc`. The status table in `status.md` is partly out of date (it says so).
- Stage K appears only in the agent definitions and is undefined in the roadmap (section 8 of the benchmark).

## 14. Section 4: the genuine new gaps

These are not in any phase file, decision or task. Each one lists its dashboard location, the reason users need it, the evidence and a suggested stage. The Tech Lead decides placement after cross-review.

| ID | Dashboard location | Missing functionality and why users need it | Evidence | Suggested priority | Suggested stage |
|---|---|---|---|---|---|
| N1 | Inventory, selectors, discovery runs (API and UI) | List endpoints have no limit or offset. Large AWS accounts would load every row. Approved catalog design (decisions.md) requires paging and search | `api/app/services/inventory.py` `list_items`; `inventory_api.py` | Recommended | D follow-up (before approved instance catalog, GAP-6) |
| N2 | Resource catalog, Discovered view | Results are capped at 100 with a message to narrow the search. No page control. A user cannot reach the rest | `web/app/catalog/page.tsx` | Recommended | C or D follow-up |
| N3 | Change requests | A requester cannot withdraw a Pending request. A wrong request stays in the queue until an agent claims it | none in phase files; common in reviewed tools (benchmark sec. 5, general practice) | Recommended | C follow-up |
| N4 | Change requests | No filter by origin, operation or date range. The list shows state only | `web/app/requests/page.tsx` | Optional | C follow-up |
| N5 | Audit log | Export (CSV or JSON) is in the architecture (4.2 "Filter and export") and not scheduled | architecture 4.2 | Recommended | Stage I or C, scheduled |
| N6 | Notifications | No notification for approval requests, failures or lease loss. Benchmark products provide notification policies (S8) | none in phase files | Optional | G (with approvals) |
| N7 | AWS accounts, Integrations | Architecture 10.2 requires `POST /connections/{id}/test` (authorized connection test). No task exists | architecture 10.2 | Recommended | D (read-only connectivity) |
| N8 | Environments | Target health and last discovery run are not shown on the target list | `web/app/environments/page.tsx` | Recommended | D follow-up |
| N9 | Dashboard and Monitoring | No operator view of expired leases, lost sessions or retries. Only counts appear | `.claude/tasks/02b-stage-b-backend.md` B.6 | Recommended | E or F |
| N10 | Terraform source views | No list of modules and variables from discovered source. Users cannot see what a stack contains before a change | `.claude/tasks/02d-stage-d-aws-discovery-inventory.md` D.3 | Optional | D or E follow-up |
| N11 | Request detail | The inventory item a modify request changes is stored (`request_inventory_refs`) but not shown on the request | `.claude/tasks/02d-stage-d-aws-discovery-inventory.md` D.7 | Recommended | D.7 follow-up |
| N12 | New change, request review | Cost-impact warning (architecture 4.3 "Cost-impact warning where available") has no task. Needs an external estimator | architecture 4.3, benchmark S11 and env0 cost step (S12) | Optional | G or later |
| N13 | Users and roles | Roles are shown as names only. No permission reference for viewer, requester, approver, auditor and admin | `api/app/auth/rbac.py` docstring | Optional | C follow-up (small) |
| N14 | Platform admin settings | No page for platform-level settings (global configuration, MCP token status, connection health). Only project settings exist | `web/components/Nav.tsx` (no such item) | Optional | I (with secrets and hardening) |
| N15 | Dashboard, cross-project | A platform admin cannot see health across all projects (last discovery, open requests, stuck work). Needed when more than one client is onboarded | `web/app/page.tsx` (per-project only) | Optional | J (multi-client) |

Gap count: **15 distinct gaps** (N1 to N15). Items marked "Planned" in sections 1 to 11 are not counted as gaps. N7 and N9 each appear in two rows because the same gap shows on two pages.

## 15. Items the Tech Lead should decide (not gaps)

- Whether a modify request must carry an inventory item (the typed fallback is open, status.md "Owner direction" item).
- Whether an approver role has any function before Stage G.
- Stage K: the agent definitions use it; the roadmap does not define it.
