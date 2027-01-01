# Tenant isolation: revised technical proposal (v2, for review)

Status: proposal reviewed by the main developer against the code on dev (`3c5b1ae`, migration head `0038_plan_artifacts`).
Nothing here is implemented. No migration, role, policy or API change is made by this document. Schema work starts only
after the owner approves this document.

Owner direction (approved): one codebase for single-customer self-hosted installs and multi-customer MSP installs. Single-customer
installs use one default tenant. Hierarchy: Tenant → Project → Environment (target) → Stack. Tenant admins manage tenant membership and
project lifecycle. Project content and Terraform approvals need explicit project-level roles. Platform admin is separate from tenant admin.
Cross-tenant operations are explicit and audited. GAP-20 and the cross-tenant acceptance requirement are not reduced to project isolation.

## 1. What the code does today (verified by reading, not assumed)

- Global tables: `users`, `projects`. Project-scoped by `project_id` (FK to `projects.id`): `project_memberships`, `aws_accounts`,
  `targets`, `target_memberships`, `repository_connections`, `stacks`, `agents`, `agent_sessions`, `agent_enrollments`, `requests`,
  `request_events`, `jobs`, `job_attempts`, `leases`, `code_revisions`, `idempotency_records`, `simulated_runs`, `platform_events`,
  `audit_events` (19 tables).
- Project-scoped only through a request (no `project_id` column): `validation_results`, `local_commits`, `plan_records`, `approvals`,
  `plan_artifacts`, `apply_operations`, `apply_events` (7 tables). These must get `tenant_id` too, otherwise a tenant filter cannot be applied
  without a join in every policy.
- Owner-scoped, not project-scoped: `project_drafts` (`owner_user_id`). Drafts are read and written only by their owner (`_owned()` in
  `api/app/routers/project_drafts_api.py`). Not tenant-aware today.
- API enforcement: `require_project(permission)` resolves the slug to an active project, checks membership and the role permission. Non-member
  or unknown project: 404. Member without permission: 403. Denials are audited.
- Database enforcement: none. No `ENABLE ROW LEVEL SECURITY`, no `CREATE POLICY` in migrations or code. Runtime role `sbe_app` has table grants
  only. Isolation is convention plus the API check.
- Worker path: `BackgroundRuns._claim` (`api/app/services/background_runs.py`) selects the project by request id. The caller (router) has already
  checked the project. The worker has no independent tenant check.
- Existing proof: GAP-20 PostgreSQL suite proves project-level isolation for one user who is admin of two projects. It does not prove cross-tenant
  isolation because the model has no tenant.

Verified by read in this review (route audit, 80 routes): 60 project-scoped routes all call `require_project` (or router-level). Projects
list is filtered by membership (`list_projects`). `get_project` uses `require_project("read")`. Background run routes use `require_project`.

## 2. Target model

### 2.1 Entities

| Entity | Change | Notes |
|---|---|---|
| `tenants` | new: `id`, `slug` (unique), `name`, `status`, `created_at` | One row `default` for single-customer installs. |
| `tenant_memberships` | new: `tenant_id`, `user_id`, `role` in `tenant_admin`, `tenant_member`; unique `(tenant_id, user_id)` | Tenant roles do not grant project content access. |
| `platform_admins` (or existing `users.platform_admin`) | keep existing flag; no new table in this milestone | Platform admin can act across tenants only through audited platform operations. |
| `projects` | add `tenant_id` (not null after backfill); unique `(tenant_id, slug)` replaces global unique `slug`; composite unique `(tenant_id, id)` | Routes keep the slug (see 2.3). |
| all 19 project-scoped tables | add `tenant_id` (not null after backfill); composite FK `(tenant_id, project_id)` → `projects(tenant_id, id)` | Child rows cannot point at a project of another tenant. |
| all 7 request-scoped tables | add `tenant_id`; composite FK `(tenant_id, request_id)` → `requests(tenant_id, id)` | |
| `project_drafts` | add nullable `tenant_id`; owner check stays | A draft belongs to its owner's tenant. |

### 2.2 Hierarchy

Tenant → Project → Environment (`targets`) → Stack (`stacks`). Stacks already reference a target. Target and stack rows carry `tenant_id` and
`project_id`, so a policy on `tenant_id` covers every level, and the composite keys keep the chain consistent.

### 2.3 Routing and identifiers (API compatibility)

- Existing paths stay: `/api/v1/projects/{slug}/...`. No client breaks.
- Resolution order for `{slug}`:
  1. Single-tenant install: the caller resolves to the default tenant; `{slug}` is looked up there. Behaviour is unchanged.
  2. Multi-tenant install: the caller's tenant memberships are checked first. If the caller belongs to exactly one tenant, that tenant is used.
     If the caller belongs to several tenants, the request must name one with header `X-SBE-Tenant: <tenant slug>`. Missing or unknown tenant: 404
     (no existence leak).
- The tenant is never taken from the body or the query without a membership check.
- Request codes (`req-xxxxxxxx`) stay unique per install; they are random, so no tenant prefix is needed.

### 2.4 Authorization paths

| Path | Rule after the change |
|---|---|
| `require_project` | Resolve tenant (2.3), then project within tenant, then project membership and role. Non-member of tenant: 404. Tenant member without project role: 404 for content, 403 for a known project only if the role exists but lacks the permission (unchanged rule). |
| Tenant admin actions (tenant members, create/archive project) | Need `tenant_admin` in that tenant. Cannot read project content or approve. |
| Project content, requests, plans, approvals, stacks | Need explicit project role (`viewer`, `requester`, `approver`, `auditor`, `admin`). A tenant admin gets no implicit project role. |
| Platform admin, cross-tenant | Separate operation set (for example tenant creation, cross-tenant support read). Each call is audited with actor, tenant, reason. Not available through tenant admin. |
| SSE / event replay | Re-check tenant and project membership for every delivered event, not only at connect. Revoked membership stops delivery. |
| Background jobs | Each job row stores `tenant_id`. The worker sets `app.tenant_id` from the job row in its own transaction before any read. A claim for another tenant's job matches no row. |
| Git, AWS, repository connections | Already project-scoped; gain `tenant_id`. Credentials stay local references; no secret is stored in the database. |
| Cursor / MCP sessions | Session belongs to one project and its tenant. A session token for tenant A never resolves in tenant B context. |
| Drafts (wizard) | Owner check stays. Draft carries `tenant_id`; creating a project from a draft requires tenant admin in that tenant. |

### 2.5 Database enforcement

- Row-level security on every tenant-scoped table, with `FORCE ROW LEVEL SECURITY`.
- Policy: `tenant_id = current_setting('app.tenant_id', true)::uuid`. If the setting is missing or empty, the cast yields no row: fail closed.
- The API sets the tenant per transaction with `set_config('app.tenant_id', <id>, true)` (transaction-local). It is set in an engine
  `begin` hook, so every path (routes, workers, SSE, migrations excluded) gets it. A request with no resolved tenant never reaches the database.
- Runtime role `sbe_app`: owns no tables, no `BYPASSRLS`, table grants as today.
- Migrations run with a separate owner role; the owner role is not used by the API.
- Feature flags never switch RLS off in a multi-tenant deployment. A flag may only control rollout order inside a release.

### 2.6 Cross-cutting areas

- Caches: keys include tenant id. No cache entry is shared across tenants.
- Logs and audit: `tenant_id` on every audit event and structured log line. A tenant audit view filters on it.
- Artifacts and workspaces: paths include tenant and project (for example `workspaces/<tenant>/<project>/<request>`). Validator job folders use the same prefix.
- Stack state: only a reference name is stored (`stacks.state_key_ref`). The state key naming includes the tenant slug. No state content is in the database.
- Terraform approvals: approval rows keep project scope and now also tenant scope. Approval by a user in one tenant has no effect in another.

## 3. Migration sequence (all additive, none renumbers or edits an applied migration)

1. **A (additive, online):** create `tenants`, `tenant_memberships`. Add nullable `tenant_id` to all 26 tables and `project_drafts`. Insert the `default`
   tenant. Backfill in batches (by primary key ranges, for example 5000 rows each), then verify with counts: rows with null `tenant_id` must be 0 per
   table. Add indexes on `(tenant_id)` and `(tenant_id, project_id)`. Grant `sbe_app` only existing table grants.
2. **B (tightening):** set `tenant_id` not null, create the composite unique keys `(tenant_id, id)` on parents and composite FKs on children, and
   replace unique `projects.slug` with `(tenant_id, slug)`. Runs only when step A's zero-null check passes.
3. **C (RLS, enable):** `ENABLE` and `FORCE ROW LEVEL SECURITY` and policies on all tenant tables. Runs only after the application sets
   `app.tenant_id` on every connection path and the test suite in section 5 passes on that build. Rollback of C is `DISABLE ROW LEVEL SECURITY`
   on the same tables; it drops nothing.
4. **Down-migrations:** A and B may be reversed only when every row is in the default tenant (otherwise refuse, with the count). Data is never deleted.

Order of release: ship the application that sets `app.tenant_id` (no RLS yet) first, verify in production-like PostgreSQL, then ship A, B, C.

## 4. Compatibility

- Single-customer installs: one `default` tenant, all projects move into it. Slugs and paths do not change. API responses do not change.
- Existing API clients (MCP agents, dashboard) need no change. `X-SBE-Tenant` is only needed when a user belongs to several tenants.
- Existing tests keep running against the default tenant. GAP-20 keeps its project-level cases and gains the cross-tenant cases in section 5.

## 5. Acceptance tests (required before RLS is enabled in a multi-tenant release)

Run on disposable PostgreSQL 16 with the restricted role `sbe_app`, two tenants (T1, T2), two projects in each tenant (P1, P2 in T1; P3 in T2).

| # | Case | Expected |
|---|---|---|
| 1 | T1 user calls any project route of P3 (API) | 404 |
| 2 | T1 user with admin role in P1 reads P3 by slug | 404 |
| 3 | Same slug in T1 and T2 (`shared-slug`) | Two projects, each resolves only in its tenant |
| 4 | Multi-tenant user without `X-SBE-Tenant` on a slug that exists in two tenants | 404 or explicit tenant required; never the wrong tenant |
| 5 | Tenant member without project role on P1 | 404 for content, no data in body |
| 6 | Tenant admin of T1 reads P1 requests or approves a plan | Refused (no implicit project role); approval needs approver role in P1 |
| 7 | Privilege escalation: tenant member tries to grant self a project role or a platform role | Refused, audited |
| 8 | Missing tenant context: query on a tenant table with `app.tenant_id` unset | Zero rows (RLS) and API refuses before the DB |
| 9 | Connection reuse: T1 request, then T2 request on the same pooled connection | T2 sees no T1 row; the setting is transaction-local |
| 10 | Failed transaction then reuse | Tenant setting reset; no leak |
| 11 | Revoked tenant or project membership, open SSE stream | Delivery stops at the next event; no further rows |
| 12 | Background job for T1 claimed under T2 context | No claim; job stays queued |
| 13 | Audit view for T1 | No T2 audit rows |
| 14 | Platform cross-tenant operation | Allowed only for platform admin; audit row with actor, tenant, reason |
| 15 | Migration A on empty DB; A on DB with data from prior version | All rows in default tenant; counts equal before and after |
| 16 | Migration B with one null `tenant_id` | Refused, no partial change |
| 17 | Rollback of C (disable RLS) | Data intact; application still refuses missing tenant context |
| 18 | Full GAP-20 suite (project-level, existing) | Still passes |

Cross-tenant cases 1–4, 6, 9, 11, 12 are the proof required by B02 and GAP-20. Project-level pass does not count as cross-tenant proof.

## 6. Security implications

- 404 for other tenants' resources, so existence is not revealed.
- Tenant ids are identifiers, not credentials. They are never trusted from the client without a membership check.
- No secret, raw plan or state content is added to any table by this change.
- The runtime role cannot disable RLS and cannot bypass it (`BYPASSRLS` absent, not owner).
- Every cross-tenant platform action is audited with a reason.

## 7. Known gaps found in this review (to fix in the tenant work)

1. No RLS anywhere (section 2.5).
2. Seven request-scoped tables have no `project_id`; they need `tenant_id` directly.
3. `project_drafts` has no tenant column.
4. `BackgroundRuns._claim` relies on the caller's project check; needs a tenant-bound claim and a cross-tenant test (case 12).
5. Drafts have no automated cross-owner test (case: other user gets 404 on a draft). Add it now, independent of tenants.

## 8. Owner decisions (answered by this direction)

1. One installation serves several customers: yes, MSP support in this codebase. Single-customer installs use the default tenant.
2. Tenant admins see project content: no. They manage membership and project lifecycle only.
3. Tenant identifiers visible to end users: only to that tenant's members. The default tenant name `Default` is used for existing data; the
   owner may rename it before migration A.

## 9. What stays outside this milestone

Dedicated tenant databases, billing, enterprise SSO, advanced tenant customization.

## 10. Status for the milestone

Proposal v2 reviewed: done (this document). Schema work: not started, waiting for owner approval. GAP-20: stays open for cross-tenant proof.
Project-level proof exists and is not reported as cross-tenant proof.
