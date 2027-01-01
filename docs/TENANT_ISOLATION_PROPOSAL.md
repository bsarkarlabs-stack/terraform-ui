# Tenant isolation: technical proposal v3 (for owner approval)

Status: revised after the independent review (Naina, read-only, v2 verdict NOT READY). Nothing here is implemented. No migration, role,
policy or API change is made by this document. Schema steps A, B and C need owner approval of this document, and step C also needs the
PostgreSQL 16 run in section 6 (cases 8–10 and 12, as `sbe_app`).

Basis: dev code at `64bf334`, migration head `0038_plan_artifacts`.

Owner direction (approved): one codebase for single-customer installs (one default tenant) and MSP installs (many tenants). Hierarchy:
Tenant → Project → Environment (target) → Stack. Tenant admins manage tenant membership and project lifecycle. Project content and Terraform
approvals need explicit project-level roles. Platform admin is separate from tenant admin. Cross-tenant operations are explicit and audited.
GAP-20 and the cross-tenant requirement are not reduced to project isolation.

## 1. Table inventory (generated from `api/app/db/schema.py` and `api/app/db/inventory.py`)

Classification: **D** = direct `tenant_id` column with composite FK `(tenant_id, project_id)`; **P** = derived through a parent that has a
composite FK; **G** = global, no tenant; **X** = needs a change before it can be classified.

| Table | Class | Parent path / note |
|---|---|---|
| `projects` | D (root) | `tenant_id` not null; unique `(tenant_id, slug)`; unique `(tenant_id, id)` |
| `project_memberships` | D | `(tenant_id, project_id)` |
| `target_memberships` | D | `(tenant_id, project_id)` |
| `aws_accounts` | D | |
| `targets` | D | environment level |
| `repository_connections` | D | |
| `stacks` | D | stack level; `state_key_ref` kept as stored (see 2.6) |
| `agents` | D | |
| `agent_sessions` | D | |
| `agent_enrollments` | D | |
| `requests` | D | `(tenant_id, project_id)`; unique `(tenant_id, id)` |
| `request_events` | D | |
| `jobs` | D | |
| `job_attempts` | D | |
| `leases` | D | |
| `code_revisions` | D | |
| `idempotency_records` | D | |
| `simulated_runs` | D | |
| `platform_events` | D | |
| `audit_events` | D, nullable | `tenant_id` nullable; NULL rows are platform rows (see 2.6) |
| `discovery_runs` | D | **missing from v2**, in `inventory.py` |
| `inventory_items` | D | **missing from v2**, in `inventory.py` |
| `request_inventory_refs` | D | **missing from v2**, in `inventory.py` |
| `terraform_roots` | D | **missing from v2**, in `inventory.py` |
| `validation_results` | P | via `requests` (already has `project_id`; add `tenant_id` too, for a direct policy) |
| `local_commits` | P | via `requests` |
| `plan_records` | P | via `requests` |
| `approvals` | P | via `plan_records` |
| `plan_artifacts` | P | via `requests` |
| `apply_operations` | X | `project_slug` is a string and `request_id` has no FK. Add `project_id` and `request_id` FK in step A |
| `apply_events` | X | FK to `apply_operations` only. Gets `tenant_id` through the operation after step A |
| `project_drafts` | D, nullable | owner-scoped today; `tenant_id` nullable, set from the creator's tenant |
| `users` | G | global login |
| `instance_type_catalog` | G | global catalogue, read-only |
| `instance_type_refresh_state` | G | global |

Rule for step A: every table above is listed in the migration file with its class. A table that is not in this list cannot be added without
being classified first. The inventory is regenerated from the two schema files before step A is approved.

## 2. Target model

### 2.1 Entities

| Entity | Change |
|---|---|
| `tenants` | new: `id`, `slug` (unique), `name`, `status`, `created_at`. One row `default` for single-customer installs. |
| `tenant_memberships` | new: `tenant_id`, `user_id`, `role` in `tenant_admin`, `tenant_member`; unique `(tenant_id, user_id)` |
| `projects` | `tenant_id` not null after backfill. Unique `(tenant_id, slug)` replaces the global unique `projects_slug_key`. |
| child tables | per table in section 1 |

Global slug uniqueness is used in three places that must change together with migration B: `_slug_in_use` (`project_drafts_api.py:121-126`,
check at 456), the 409 mapping on `PROJECTS_SLUG_CONSTRAINT = "projects_slug_key"` (`project_drafts_api.py:58`, used at 61-64), and the
create path. Each needs a test that a duplicate slug inside one tenant still gives 409, and the same slug in another tenant succeeds.

### 2.2 Hierarchy

Tenant → Project → Target → Stack. Target and stack rows carry `tenant_id` and `project_id`, so a policy on `tenant_id` covers every level, and
composite keys keep the chain consistent.

### 2.3 Routing and identifiers (API compatibility)

- Paths stay `/api/v1/projects/{slug}/...`. No client breaks.
- Tenant resolution for `{slug}`:
  1. Single-tenant install: the caller resolves to the default tenant. Behaviour is unchanged.
  2. Multi-tenant install: the caller's tenant memberships decide. One membership: that tenant is used. Several memberships: the request must
     send `X-SBE-Tenant: <tenant slug>`.
- **Outcome for an unknown tenant, an unknown slug, or a slug in a tenant the caller does not belong to: always 404 with the same body.**
  There is no "explicit tenant required" error that reveals existence. Several memberships with no header: 400 with error code
  `tenant_required`, which names no project and no tenant.
- The tenant is never taken from the body or the query without a membership check.

### 2.4 Bootstrap: resolving the tenant before RLS can answer (finding 1)

Under RLS, a lookup of `projects` by slug needs the tenant, and the tenant needs a membership lookup. Without a fix, every project route returns
404. The fix is a pre-tenant resolver that reads only what the caller may see:

- A `SECURITY DEFINER` function `resolve_project_for_user(user_id uuid, slug text, tenant_slug text)` owned by a non-runtime role. It returns
  `(tenant_id, project_id, tenant_role)` only when the user has a membership in that tenant and an active project with that slug. Otherwise it
  returns no row. It is the only RLS-bypassing path, it is narrow, and its output is validated by the API.
- `tenant_memberships` is readable by the runtime role through a policy on `user_id = current_setting('app.user_id')` set in the same bootstrap
  transaction. The function is used only in that transaction, before `app.tenant_id` is set.
- After resolution, the API sets `app.tenant_id` and `app.project_id` (both transaction-local) and every other query runs under RLS.

Acceptance case B-0: a member of one project, with the pre-tenant resolver, gets the project; with the resolver disabled, the same call
returns 404 (proves the resolver is required and not accidental).

### 2.5 Authorization paths

| Path | Rule after the change |
|---|---|
| Project routes (`require_project`) | Resolve tenant and project (2.4), then project membership and role. Non-member, unknown slug, or other tenant: 404. Known member without the permission: 403, unchanged. |
| Target-level rules | `target_memberships` keep applying inside the tenant. A restricted target is hidden from users without a target role, on detail, list, events and replay (GAP-20 cases g20_04, g20_05, g20_07 are the project-level form; the tenant form is section 6 cases 19–21). Tenant admins get no implicit target access. |
| Tenant admin | Manages tenant membership and project lifecycle in its tenant. No project content, no approvals, no target access. |
| Project create (`POST /api/v1/projects`, draft create) | **Authority change, owner decision (see 8.4).** Today: platform admin only (`project_drafts_api.py:413`, `project_admin_api.py:237`). Proposed: tenant admin of the target tenant. Until the owner decides, platform admin keeps the right and tenant admins do not get it. |
| Platform admin | Cross-tenant reads and operations only through an explicit platform scope (2.6). Each call writes an audit row with actor, tenant, reason. A tenant admin request cannot set the platform scope. |
| SSE and event replay | Membership re-checked per delivered event, and target visibility re-checked. A revoked membership stops delivery at the next event. |
| Background jobs | The tenant and project come from the verified `ProjectContext` passed into `BackgroundRuns.start()`, which runs in the caller's request (`background_runs.py:224-225`). The claim (`_claim`, lines 249-268) adds `tenant_id` and `project_id` to its WHERE. The job row is never read first to learn the tenant. |
| MCP and agent sessions | A session belongs to one project and its tenant. A session token from tenant A resolves to nothing in tenant B. |
| Drafts | Owner check stays. Create needs the authority in 2.5 (project create row). |
| Git, AWS, repository connections | Project-scoped, gain `tenant_id`. Credentials stay local references. |

### 2.6 Database enforcement, platform scope, and audit

- RLS with `FORCE ROW LEVEL SECURITY` on every table in section 1 that is class D or P.
- Policy: `tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid`. A missing or empty setting gives NULL, so no row matches, and no
  error is raised. (After a transaction-local setting ends on a pooled session, PostgreSQL returns `''`, not NULL, so a plain cast would raise.)
- Runtime role `sbe_app`: owns no tables, no `BYPASSRLS`, table grants as today.
- Migrations run as a separate owner role; the API never uses it.
- **Platform scope:** a `SECURITY DEFINER` function `platform_read(tenant_id, …)` owned by the non-runtime role. It requires the caller's
  `users.platform_admin` flag, writes an audit row (actor, tenant, reason), and returns rows for that one tenant only. The runtime role cannot set
  a platform scope GUC; it is not a client-settable value.
- **Audit rows:** `audit_events.tenant_id` is nullable. A denial on an unknown slug has no tenant; such rows have `tenant_id` NULL and are
  visible only to platform admins. A denial on a known project writes the row with that project's tenant. The same rule covers the wizard
  refusal (`project_drafts_api.py:416-426`).
- Feature flags never switch RLS off in a multi-tenant deployment.

### 2.7 Cross-cutting areas

- Caches: keys include tenant id.
- Logs: `tenant_id` on structured log lines.
- Artifacts and workspaces: **new rows only.** Existing `stacks.state_key_ref` values and existing workspace paths are never recomputed.
  New workspaces use `workspaces/<tenant>/<project>/<request>`. Acceptance case 22 checks that an upgrade keeps every `state_key_ref` and every
  existing path byte-identical.
- Stack state: only a reference name is stored (`stacks.state_key_ref`). New refs follow the tenant naming; old refs are kept.
- Approvals keep project scope and gain tenant scope.

## 3. Migration sequence (additive; no applied migration is renumbered or edited)

1. **A (additive, online):** create `tenants` and `tenant_memberships`. Add nullable `tenant_id` to every class D and P table in section 1, and to
   `project_drafts`. Add `project_id` and `request_id` FK to `apply_operations` (X). Insert the `default` tenant. Backfill in batches of 5000 by
   primary key range, then verify: null `tenant_id` count is 0 per table. Add indexes on `(tenant_id)` and `(tenant_id, project_id)`.
2. **B (tightening):** set `tenant_id` not null; composite unique keys on parents; composite FKs on children; replace `projects_slug_key` with
   `(tenant_id, slug)` and update the constraint name in `project_drafts_api.py:58`. Runs only when A's zero-null check passes.
3. **C (RLS):** `ENABLE` and `FORCE` RLS and policies on the section 1 tables; the resolver function (2.4) and platform function (2.6). Runs only
   after the application sets `app.tenant_id` on every path and section 6 cases 8–10 and 12 pass on PostgreSQL 16 as `sbe_app`.
   Rollback of C: `DISABLE ROW LEVEL SECURITY` on the same tables; drops nothing.
4. **Down-migrations:** A and B reverse only when every row is in the default tenant (otherwise refuse, with the count). No data is deleted.

Release order: ship the application that sets `app.tenant_id` (and the resolver) without RLS; verify; then ship A, B, C.

## 4. Compatibility

- Single-customer installs: one `default` tenant, all projects move into it. Slugs and API paths do not change.
- Existing `state_key_ref` values and existing workspace paths are **not** recomputed (2.7). Only new rows use the new naming.
- Existing clients need no change. `X-SBE-Tenant` is needed only for users in several tenants.
- Existing tests run against the default tenant.

## 5. Owner decisions

1. One installation serves several customers: **yes** (MSP support in this codebase). Single-customer installs use the default tenant.
2. Tenant admins see project content: **no**. They manage membership and project lifecycle.
3. Tenant identifiers visible to end users: only to that tenant's members. Existing data goes to a tenant named `Default`; the owner may rename it
   before step A.
4. **Open (new):** project create authority. Today platform admin only. Proposed tenant admin of that tenant. Owner decides: keep platform admin
   only, or add tenant admin. Until decided, the code does not change.

## 6. Acceptance tests (PostgreSQL 16, restricted role `sbe_app`, tenants T1 and T2, projects P1 and P2 in T1, P3 in T2)

| # | Case | Expected |
|---|---|---|
| B-0 | Bootstrap: member calls a project route with the resolver; same call with the resolver disabled | Project returned with resolver; 404 without |
| 1 | T1 user calls any project route of P3 | 404 |
| 2 | T1 admin of P1 reads P3 by slug | 404 |
| 3 | Same slug in T1 and T2; create the second one in T2 | Both succeed; the create inside T1 of a duplicate slug gives 409 with `projects_slug_key` mapping kept |
| 4 | Several memberships, no `X-SBE-Tenant` | 400 `tenant_required`, no project or tenant named |
| 5 | Tenant member without project role on P1 | 404 for content |
| 6 | Tenant admin of T1 reads P1 requests or approves a plan | Refused; approval needs approver role in P1 |
| 7 | Tenant member tries to grant self a project or platform role | Refused, audited |
| 8 | Missing tenant context: query a class D table with `app.tenant_id` unset | Zero rows, no error (NULLIF cast) |
| 9 | Connection reuse: T1 request, then T2 request on the same pooled connection | T2 sees no T1 row; setting is transaction-local |
| 10 | Failed transaction then reuse | Setting gone; T2 gets no T1 row; no error |
| 11 | Revoked membership, open SSE stream | Delivery stops at the next event |
| 12 | Background job for T1 claimed under T2 context | No claim; job stays queued |
| 13 | Audit view for T1 | No T2 rows; NULL-tenant rows not shown |
| 14 | Platform cross-tenant read | Allowed for platform admin only; audit row with actor, tenant, reason |
| 15 | Tenant-admin request tries to set the platform scope | Refused |
| 16 | Migration A on an empty DB; A on a DB with data from the prior version | All rows in default tenant; counts equal |
| 17 | Migration B with one null `tenant_id` | Refused, no partial change |
| 18 | Rollback of C | Data intact; application still refuses missing tenant context |
| 19 | Restricted target in T1 hidden from a project member without target role: detail, list | 404 / absent |
| 20 | Same, on events and replay | Event not delivered, not replayed |
| 21 | Same target name in T1 and T2 | No cross-tenant target match |
| 22 | Upgrade keeps every `state_key_ref` and existing workspace path byte-identical | Equal before and after |
| 23 | Cache entry written under T1 read under T2 | Miss |
| 24 | MCP session token from T1 used against P3 | 404 |
| 25 | Draft created by T1 owner, create attempted by T2 user | 404 |
| 26 | Background run API for P1's request code through P3's slug | 404, no job row change |
| 27 | Full GAP-20 suite (project level, existing) | Still passes |

Cases 1–4, 6, 9, 11, 12, 13 and 19–21 are the cross-tenant proof required by B02. Project-level passes (27) do not count as cross-tenant proof.

## 7. Security implications

- 404 for other tenants' resources, so existence is not revealed.
- Tenant ids are identifiers, not credentials. They are never trusted from the client without a membership check.
- No secret, raw plan or state content is added to any table by this change.
- The runtime role cannot disable or bypass RLS.
- Every platform-scope action is audited with a reason.
- The resolver and platform functions are the only RLS-bypassing paths. Both are narrow and tested (B-0, 14, 15).

## 8. Review disposition (v2 → v3)

| Naina finding | Status in v3 |
|---|---|
| 1 bootstrap ordering (HIGH) | Fixed: section 2.4, case B-0 |
| 2 inventory wrong, four tables missing (HIGH) | Fixed: section 1 regenerated, step A lists every table |
| 3 empty GUC cast (HIGH) | Fixed: NULLIF in 2.6, case 8 asserts zero rows and no error |
| 4 background tenant source (HIGH) | Fixed: 2.5 background row, from `ProjectContext` |
| 5 slugs and paths change (HIGH) | Fixed: 2.7 and 4, no recompute, case 22 |
| 6 audit NULL tenant rows (MED-HIGH) | Fixed: 2.6, case 13 |
| 7 platform cross-tenant mechanism (MED-HIGH) | Fixed: 2.6, case 14, 15 |
| 8 project create authority change (MED) | Recorded as open decision 5.4, code unchanged |
| 9 global slug uniqueness (MED) | Fixed: 2.1, migration B, case 3 |
| 10 target authorization absent (MED) | Fixed: 2.5, cases 19–21 |
| 11 GAP-20 mapping (MED) | Stated: GAP-20 is kept as written; cases 19–21 map the target and event part of g20 to the tenant level. The g20_00–g20_10 mapping table is added in v4 before B02 closes. |
| 12 drafts cross-owner test "missing" (MED) | Corrected: `test_project_drafts.py:61-86` already covers list, read, save, validate. The real gap is cross-owner create, case 25 |
| 13 case 4 outcome, missing cases (MED) | Fixed: case 4 is `400 tenant_required`; cases 21–26 added |
| 14 route list not reproducible (LOW) | Open: the generated route appendix is added in v4 with the non-project routes (catalog, features, identity-fake, me, owner-config) |

## 9. Status

- v3 written. Not approved. Owner decisions in 5.4 are open.
- Step A may be approved after v3 is reviewed again and the section 1 inventory is regenerated by script.
- Steps B and C wait for the PostgreSQL 16 run of cases 8–10 and 12 as `sbe_app`.
- GAP-20 stays open for cross-tenant proof. Project-level passes are not reported as cross-tenant.
- Outside this milestone: dedicated tenant databases, billing, enterprise SSO, advanced customization.
