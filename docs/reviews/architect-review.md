# Infrastructure Platform Architect review: technical feasibility, AWS and Terraform correctness, security

Status: review only. Written by the Infrastructure Platform Architect agent on branch `review/architect-review`, based on `tl/d10-base-merge` at `62656bc`.
Scope: planned and implemented dashboard functions, read against the code in this commit.
Not a gap analysis. The final consolidated gap analysis is a separate deliverable and is not written here. No roadmap file was changed.

## 1. Method and limits

- Read: `SBE_AI_Terraform_Platform_Architecture.md` (sections 3, 5, 7, 8, 10, 11, 17), `docs/decisions.md`, `status.md`, `docs/design/` (auth, secrets-and-credentials, database, dynamic-catalog, cursor-data-sharing, api-contract), phase files 01, 02b, 02d, 02e, 02f, 02h, the API routers under `api/app/routers/`, the services under `api/app/services/`, `api/app/integrations/`, `api/app/discovery/`, `api/app/auth/`, `api/app/mcp_server.py`, `api/app/db/`, `docker-compose.yml`, `api/Dockerfile`, and the relevant web proxy routes.
- Line numbers were taken from this commit. Citations use `path:line`; where a symbol is cited instead of a line, the symbol is named.
- No tests were run. No application code was built or executed. No live AWS, GitHub, Cursor or E2E stack calls were made. botocore is not installed on this machine, so SDK behaviour is read from code only.
- Anything not confirmed is listed in section 7 as unverified.

Status legend used below: **Implemented** (code exists and is wired), **Partial** (some of it exists), **Planned** (in an approved phase file, not built), **Missing** (approved or required, neither built nor planned), **Deviation** (the code contradicts an approved decision).

## 2. Summary

| Item | Count |
|---|---|
| Capabilities reviewed | 24 |
| Confirmed findings, High | 5 |
| Confirmed findings, Medium | 12 |
| Confirmed findings, Low | 7 |
| Unverified items | 11 (section 7) |

The most important point for a DevOps engineer: the platform can register accounts and run read-only discovery code, but **no real AWS discovery can run yet** (the read-role resolver always raises, `api/app/integrations/aws_discovery.py:174-176`, `api/app/services/inventory.py:151-157`). The reconciliation and modify rules are sound on paper, but with the current code a Terraform-declared resource can never reach `deployed`, so the direct modify path is unreachable in practice (finding H1).

The security controls that exist are real and well built: a deny-by-default AWS operation allowlist with a botocore hook, a read-only role reference taken from the database, fail-closed identity, target-level RBAC on most routes, an append-only audit table and a shared allowlisted audit payload. The gaps are concentrated in four places: AWS account identity (H2), agent credentials (H3), secret handling in stored diffs (H4) and multi-client source isolation (H5).

## 3. Capability review

For each capability: feasibility in our design, the requirement that applies, what exists, what is missing or risky, and the finding IDs in section 4.

### C01. AWS account and repository registration

- **Status:** Partial (implemented for registration only).
- **Feasible:** yes. Reference-only records are the right model.
- **Requirement:** references only, no 12-digit account ID, no ARN, no secret value (`docs/decisions.md` secrets section O-1; `docs/design/secrets-and-credentials.md` section 1); names must be unique per project.
- **Exists:** `POST /api/v1/projects/{slug}/aws-accounts` and `POST .../repositories` require `manage_project` (`api/app/routers/project_admin_api.py:368-372`, `408-412`). `_refuse_reference` refuses IDs, ARNs and secret-looking text (`project_admin_api.py:98-104`). Rows are written as `connection_status="unverified"` and nothing ever changes it (`project_admin_api.py:388-389`; no verify route in any router).
- **Missing or risky:** no account identity check (H2); no uniqueness of `account_ref` across projects (M7); `environment` is not checked against the target that uses it (M8); no update or delete route, so a rotated or revoked reference cannot be changed (Missing, planned in `docs/design/secrets-and-credentials.md` section 8, `POST /aws-accounts/{id}/verify`).

### C02. Read role resolution and AWS session

- **Status:** Missing in code, design only (intended).
- **Feasible:** yes, with AssumeRole from a trusted identity and an external ID. Design recommends it (`docs/decisions.md` O-4).
- **Exists:** `create_session` takes credentials from a `RoleResolver` (`api/app/integrations/aws_discovery.py:204-214`). The only resolver is `NotConfiguredRoleResolver`, used by `collect_aws` (`api/app/services/inventory.py:151-157`). So every discovery run ends `NotConfigured` (`inventory.py:319-322`). That is the correct fail-closed behaviour.
- **Risk:** when the resolver is built, the trust policy, the external ID and the session duration must be set in the design, not in code. The sample data has no role ARN, which is correct. Not reviewed further until O-4 is answered.

### C03. AWS account identity verification (STS GetCallerIdentity)

- **Status:** Missing. Planned in an early phase, then held.
- **Requirement:** before any discovery or deployment, confirm the account that the role actually reached is the account the target expects (`SBE_AI_Terraform_Platform_Architecture.md` section 8, "Preflight STS account verification"; `.claude/tasks/01-discovery.md:21`, T0-02 unchecked; `.claude/tasks/02h-architecture-gap-tasks.md` "held back").
- **Exists:** nothing. `sts` is not on the allowlist (`aws_discovery.py:41-53`). No code path reads an expected account ID. `execute_run` takes the role from the target's account row and starts collection without any account check (`inventory.py:271-291`, `319`).
- **Risk:** a run against the wrong account is stored under the target's label and reconciled as if it were that account. See H2.

### C04. AWS read-only discovery collectors and the operation allowlist

- **Status:** Implemented (code), not yet run against AWS.
- **Feasible:** yes. Describe and List calls, pagination, and partial-scan handling are the right design.
- **Exists:** the allowlist is an explicit dict of EC2 operations (DescribeVpcs, DescribeSubnets, DescribeSecurityGroups, DescribeRouteTables, DescribeImages, DescribeInstances) and IAM ListInstanceProfiles (`aws_discovery.py:41-53`). A botocore `before-call.*.*` hook refuses anything else before signing (`aws_discovery.py:184-189`, `219`). The attribute allowlist and the identifier regexes decide what may leave the module (`aws_discovery.py:89-108`, `120-141`). Names come from the Name tag only (`aws_discovery.py:223-230`). A failed collector after some pages gives `partial` and `unverified` items; no pages at all gives `failed` (`aws_discovery.py:408-423`).
- **Risks:** the AMI collector uses `Owners: ["self"]` and a name pattern `sbe-*` (`aws_discovery.py:320-328`), which is correct. `DescribeImages` may not have a paginator in botocore; if it does not, `get_paginator` raises and the AMI collector always fails (`aws_discovery.py:388-389`). This is unverified (section 7). EC2 instances are stored with no VPC or subnet link (`aws_discovery.py:281-283`, `attributes` empty), so dependency and impact views cannot be built from discovery (L1).
- **Test hook:** `collector_operations` exists so that a test can keep the allowlist exact (`aws_discovery.py:357-359`).

### C05. Discovery run lifecycle, scheduling and concurrency

- **Status:** Implemented.
- **Exists:** start is idempotent per project and key (`api/app/services/inventory.py:76-148`), needs `create_request` and target visibility (`inventory.py:78-96`, `inventory_api.py:189-200`), and the account comes from the target row (`inventory.py:108-120`). The run executes in a background path under a process-wide lock (`inventory.py:64-65`, `305`). The lock is held across the AWS calls, which can take up to the client timeout times retries per collector (`aws_discovery.py:67-71`).
- **Risks:** the lock is per process, which is the known limitation in `docs/decisions.md` (single API process, D16). The lock is also global across projects, so one slow account delays every project in the process (M9).

### C06. Regional instance-type reference catalog

- **Status:** Planned. Approved 29 Dec 2026 (`docs/decisions.md`, "Regional instance-type reference catalog"), not built.
- **Feasible:** yes. A separate table, a daily TTL, a stale cache kept on failed refresh, and paginated search.
- **Exists:** `DescribeInstanceTypes` is not on the allowlist (`aws_discovery.py:41-53`) and there is no catalog table (grep for `instance_type` in `api/app/db/` finds only the catalog form field). GAP-6 in `.claude/tasks/02h-architecture-gap-tasks.md` covers it.
- **Requirement met by design:** a catalog row must never create an inventory row. Nothing in the current code could create one, so this is safe to build as planned.
- **Note:** the allowlist test must refuse `DescribeInstanceTypes` until the operation is added on purpose.

### C07. Terraform source discovery (stacks, modules, resources)

- **Status:** Implemented.
- **Exists:** the source root must not be a symlink and must be a directory (`api/app/discovery/terraform_source.py:82-94`). The walk does not follow symlinks and refuses secret-looking names (`terraform_source.py:167-206`). Only `.tf` files are parsed (`terraform_source.py:194-200`); `.tfvars`, `.terraform/` and `.git/` are not read. Module depth is capped (`MAX_MODULE_DEPTH`, `terraform_source.py:22`). Module sources are resolved only inside the root and not through symlinks (`terraform_source.py:324-340`).
- **Risks:** there is no size or count limit before each file is parsed (`terraform_source.py:200`). The whole parsed tree is held in memory (M10). The source path is one global setting (H5).

### C08. Source revision binding

- **Status:** Partial.
- **Exists:** the revision is read from `.git` files without running git (`terraform_source.py:134-165`). The 40-hex format is enforced by the inventory column and check (`api/app/db/inventory.py`, `ck_inventory_items_source_revision`). Modify rules require a 40-hex revision (`inventory.py:833`, `954`).
- **Risks:** the revision is HEAD, not the content that was scanned. A dirty working tree gives a revision that does not describe the files that were read (M10). The branch is not stored (decision 4 of the 29 Dec owner confirmation). Stage E must re-check the base commit before a modify is executed.

### C09. Reconciliation and the three status fields

- **Status:** Implemented, correct in its rules, with one functional blocker.
- **Exists:** `reconcile` is a pure function (`api/app/discovery/reconcile.py:149-250`). Rules 1 to 5 in its docstring match the decision text: a verified identifier is needed for `deployed` and `not_deployed`; a Name tag gives at most `not_verified`; a partial scan never gives a definite answer; `unmanaged` needs a succeeded scan and an ok source.
- **Blocker:** every Terraform declaration is built with `identifier=None` (`api/app/services/inventory.py:229-236`). The verified branch therefore never runs (`reconcile.py:179-183`), and `deployed` and `not_deployed` can never be produced for a declared resource (`reconcile.py:129-138`, `194`). This is finding H1.
- **Ownership:** a declaration is marked `managed` even when nothing verified it (`reconcile.py:197`, `200`). This is a source fact, not a verified ownership fact (M11).

### C10. Inventory read, filters and target visibility

- **Status:** Implemented.
- **Exists:** list, detail, runs and import eligibility all filter by `visible_target_ids` (`api/app/services/inventory.py:543-551`, `565-573`, `588-595`, `639-651`). The inventory routes use `require_project("read")` (`api/app/routers/inventory_api.py:123-175`). The agent read path removes attributes, account references, regions and run ids (`inventory.py:729-743`, `746-788`).
- **Risk:** this is the one place where target visibility is applied correctly. Other read paths are not (M1, M2).

### C11. Resource selectors (D.6) and the subnet VPC source

- **Status:** Partial.
- **Exists:** `GET /targets/{target}/selectors/{kind}` returns only deployed items that are managed or unmanaged (`api/app/services/inventory.py:687-707`, `api/app/routers/inventory_api.py:247-262`). The route checks visibility of the target (`inventory_api.py:256-258`).
- **Missing or risky:** the subnet form does not use it. The web subnet page reads `/targets/{key}/vpcs` (`web/lib/api/subnets.ts:28`), which is answered from the mock registry (`api/app/routers/subnets.py:37-53`, `api/app/registry/mock_data.py:33-56`). A subnet can therefore be requested in a VPC that does not exist in AWS (M6).

### C12. Create request (generic catalog form and subnet)

- **Status:** Implemented.
- **Exists:** resource type must be enabled and not blocked (`api/app/services/requests_db.py:105-109`; policy in `api/app/registry/catalog_policy.py`, `ENABLED`, `BLOCKED_PREFIXES`). Configuration size is capped and secret-looking keys or values are refused (`requests_db.py:95-103`). The idempotency hash covers the payload (`requests_db.py:223`). Target-level create permission is checked and the denial is audited before the 403 (`api/app/routers/requests_api.py:146-185`).
- **Missing or risky:** configuration values are not checked against inventory, the target's account or the provider schema (M5). A 12-digit account ID or an ARN is accepted, including in the `role_arn` field of `aws_eks_cluster` (`catalog_policy.py`, `FORM_FIELDS`; M4). That breaks the rule that rows hold no account IDs. Blocked IAM and KMS types are refused by prefix, which is correct, but the EKS form still needs an IAM role that the platform cannot select or verify.

### C13. Modify from inventory (D.7, rule S4)

- **Status:** Partial. Config-only path implemented; direct path unreachable in practice.
- **Exists:** `resolve_modify_item` checks project, target, type, ownership and deployment in order, and refuses unmanaged and unverified items (`api/app/services/inventory.py:892-968`). The config-only path requires a complete source scan, an active repository connection for an active stack, a stored Terraform address and a 40-hex revision (`inventory.py:945-967`). The reference is written in the same transaction as the request (`inventory.py:971-1018`), and `resource_reference` is taken from the stored address (`api/app/services/requests_db.py:146-148`). The route maps not_found to 404 and no_observed_run to 409, never 500 (`requests_api.py:175-181`).
- **Missing or risky:** the direct path needs `deployed` (`inventory.py:929`), which cannot be produced for declared resources (H1). `not_deployed` is accepted for config-only, which is wider than the wording of decision 8 (L2). The branch is not stored (decision 4, 29 Dec). The base revision is not re-checked at execution (planned, Stage E and F).

### C14. Controlled import: eligibility and execution

- **Status:** Eligibility implemented (read only). Execution planned (Stage E22 and E23, G-IMP, H-IMP).
- **Exists:** `import_eligibility` returns `eligible`, `locked` or `unknown` with a reason, with no AWS call and no write (`api/app/services/inventory.py:616-655`). It locks Terraform-declared and managed items and refuses unclear ownership and unscanned sources.
- **Missing or risky:** ambiguity is counted only within the same project and only in targets the caller can see (`inventory.py:639-652`). The same account registered by two projects is not detected (M7). Duplicate import into another state is not checked because state is not read in Stage D (S4), which the decision says must be refused in Stage G (`docs/decisions.md`, owner decisions item 7). Execution must use an import plan that shows only imports, a human approval, a post-import state check and an audit trail; none of that exists yet, which is correct for Stage D.

### C15. Cursor workspace, diff capture and diff view

- **Status:** Implemented.
- **Exists:** per-request clone folder, path checks, git run without a shell (`api/app/services/workspace.py:42-60`). The clone is made with `--depth 1 --no-local --` (`workspace.py:88-90`). The diff is taken after `git add -A` (`workspace.py:115-123`), and the full patch, including binary content, is written to `_diffs/` (`workspace.py:125-131`) before any validation. The read path caps the size and redacts lines that match the value patterns (`api/app/routers/requests_api.py:117-143`).
- **Risk:** `git add -A` stages every file that is not ignored by the agent-controlled `.gitignore`. A `.env` or any other secret file inside the clone would be captured in the saved patch with no scan before storage (H4). The view-side redaction is line-based and uses value shapes only (M3).

### C16. Cursor MCP agent lifecycle (claim, lease, heartbeat, release, submit)

- **Status:** Partial. The lease store (fencing, digest-only storage, one winner for claim) is implemented and tested. Agent enrollment and per-agent sessions are planned (E.12, E.23).
- **Exists:** the MCP endpoint is behind one bearer token compared with `hmac.compare_digest` and fails closed when the token is unset (`api/app/mcp_server.py:408-436`). DNS-rebinding protection allows only localhost hosts (`mcp_server.py:156-160`). Lease tokens are stored as digests (`api/app/db/schema.py`, `ck_leases_digest_len`). The tools are `claim_request`, `get_request_configuration`, `heartbeat`, `report_progress`, `update_request_status`, `submit_code_diff` and the read tools.
- **Deviation (H3):** `claim_request` returns the lease token to the model (`mcp_server.py:194`), and every later tool takes it as an argument (`mcp_server.py:201`, `208`, `219`, `364`, `373`). Decision 3 forbids both. `holder` is a free-text argument on claim and on cursor-origin creation (`mcp_server.py:183`, `255`), so any caller with the shared token can claim as any agent name.
- **Planned fixes:** per-agent session credentials, enrollment codes and transport-header authentication (`.claude/tasks/02e-stage-e-cursor-integration.md` E1-1, E1-2, E12-1 to E12-4, E23-1). Those are approved in the phase file, but the current build already shows the pattern the phase file forbids.

### C17. Agent read tools (project context and inventory)

- **Status:** Implemented.
- **Exists:** scope is checked against `SBE_MCP_PROJECTS` (`mcp_server.py:166-168`; `api/app/settings.py:36`; `request_queue.py:81-82`). Inventory is refused for restricted targets (`mcp_server.py:318-340`, `_target_is_restricted` at `385-391`). Each read writes an `mcp.read` audit row (`mcp_server.py:226-250`).
- **Risks:** project scope is an environment list, not a check against the `projects` table on every call as `SBE_AI_Terraform_Platform_Architecture.md` section 17.6 states (L5). `get_project_context` lists restricted targets, marked as restricted (M1).

### C18. Approval gate and plan review

- **Status:** Planned (Stage G). Interfaces only.
- **Exists:** `ApprovalGate.is_approved(request_code, plan_sha256)` and `PlanReviewer.review(...)` with NotConfigured adapters (`api/app/integrations/interfaces.py`). There is no approval table (`api/app/db/schema.py` has no approval table; `ROLES` include `approver` but `PERMISSIONS` in `api/app/auth/rbac.py:30-35` has no `approve` permission).
- **Requirement:** decision 3 (owner confirmation, 29 Dec) requires an approval bound to code revision, plan, target, account, state version and expiry, and invalidated when any of them changes. The interface binds only the request code and the plan hash (L7). This is a design gap to fix before Stage G starts, not a current defect.

### C19. Apply path and GitHub Actions dispatch

- **Status:** Planned (Stage G and I). `WorkflowDispatcher` is NotConfigured (`interfaces.py`).
- **Feasible:** yes, following `SBE_AI_Terraform_Platform_Architecture.md` section 8: separate plan and apply OIDC roles, STS account verification before init and apply, a saved plan bound by hash, a protected workflow on the default branch, and a concurrency lock per state key. The GitHub Actions OIDC skill covers the sub-claim format.
- **Dependencies:** C03 (account verification) and the state-key uniqueness in GAP-4 must be in place first. Destructive changes need explicit approval even in UAT (decision 2, 29 Dec).
- **Note:** nothing in the code can reach AWS for writes. That is correct for this stage.

### C20. Secrets and credential handling

- **Status:** Partial. References and refusal rules are implemented. The broker, the secret provider and write-only input are planned (`docs/design/secrets-and-credentials.md`, sections 4 to 12) and are not built. The design is not yet approved (O-1 to O-7 open).
- **Exists:** reference-only account and repository rows (C01). The discovery code never logs values (`aws_discovery.py:162-165` redacts credential fields from repr). Lease tokens are digest-only. The secret check refuses secret-looking names and known value shapes (`api/app/domain/secret_check.py`, `SECRET_NAME`, `SECRET_VALUE`).
- **Risks:** the value patterns cover `AKIA`, `ghp_` and PEM headers only (`secret_check.py`, `SECRET_VALUE`). `ASIA` temporary keys and generic assignments such as `password = "..."` are not caught, and name checks apply only to dictionary keys (M3). The design (section 4.4) requires `ASIA` in the redaction filter as well, so this is a gap against the design, not only against best practice.
- **Compose:** the owner-role password is passed to the migrate container (`docker-compose.yml:35`), and the runtime role is used by the API (`docker-compose.yml:51`). Acceptable for local use; the secret must move to a file secret before any shared use (planned, Stage I).

### C21. RBAC (project and target)

- **Status:** Implemented for most routes, with one exception and one open design question.
- **Exists:** project membership and role permissions (`api/app/auth/rbac.py:30-35`, `125-167`). Non-members get 404 and the denial is audited (`rbac.py:150-165`). Target visibility is enforced in lists and details for requests and inventory (`rbac.py:99-122`; `api/tests/db/test_target_rbac.py:114-139`). Admin keeps access to every target (`rbac.py:55-56`).
- **Exception:** `GET /api/v1/projects/{slug}/targets` returns every target to any member with `read` (`api/app/routers/projects_api.py:98-119`). Restricted targets are listed. The existing test covers only an open target (`api/tests/db/test_auth_rbac.py:119-122`). `status.md` says hidden targets return 404 in lists, which is true for requests and inventory and not true for this route (M1).
- **Open question:** `target_role` returns the target membership role even when the project role is lower (`rbac.py:55-68`). So a project viewer with a target `requester` membership may create requests on that target. The architecture text says a target grant "can add a role on one target" (`SBE_AI_Terraform_Platform_Architecture.md` 17.6), which can be read either way. The owner must confirm (L6).
- **Missing (planned):** the approver permission that the design names (`docs/design/auth.md`, Roles table), and the membership-management UI rules (C7-2).

### C22. Audit logging

- **Status:** Implemented.
- **Exists:** append-only table with a trigger and no UPDATE or DELETE grant for the runtime role (`api/app/db/schema.py:540-559`; `docs/design/database.md` section 6). Detail keys are allowlisted and values truncated (`api/app/services/audit.py:17`, `21-37`). Writes that change state are in the same transaction (`api/app/services/inventory.py` discovery start and finish, `requests_db.py`). Denials are recorded, including unknown projects with a null project id (`rbac.py:150-160`; schema comment at `schema.py:542`).
- **Risks:** for an unknown project the raw slug is written as `target_id`, up to 128 characters, from the caller (`rbac.py:158`) (L4). There is no tamper evidence beyond the trigger; the database owner can alter rows. That is acceptable for the pilot and should be part of Stage I.

### C23. Multi-account, multi-target and multi-client isolation

- **Status:** Partial.
- **Exists:** composite foreign keys keep targets, stacks, requests and inventory inside one project (`api/app/db/schema.py:162-185`, `221-240`; `api/app/db/inventory.py`, `fk_inventory_items_target`). The discovery role comes from the target's account, never from the client (`inventory.py:271-291`). Inventory rows are unique per target, identifier and type (`api/app/db/inventory.py`, `uq_inventory_items_target_identifier`).
- **Missing or risky:**
  - Source is one global setting for all projects (H5).
  - `targets.aws_account_id` is nullable and nothing checks that the account's environment matches the target's environment (`schema.py:162-185`) (M8).
  - There is no API to create a target or stack (`api/app/routers/` has none; GAP-1 in `02h` covers it) (M8).
  - The same AWS account can be registered by two projects, and ambiguity is checked only within one project (M7).

### C24. Deployment exposure (local pilot)

- **Status:** Implemented for local pilot.
- **Exists:** API and web publish only on `127.0.0.1` (`docker-compose.yml:65`, `77`). The database has no host port (`docker-compose.yml:23`). API docs are on only when `APP_ENV=local` (`api/app/main.py:41-42`, `118-120`). The local identity refuses to start outside local mode (`api/app/auth/identity.py` header; `main.py:82`). The API image runs as a non-root user (`api/Dockerfile:30`) with one worker (`api/Dockerfile:39`). The source mount is read-only (`docker-compose.yml:58-63`).
- **Risks:** the web has no authentication and every visitor acts as the local dev identity (`docker-compose.yml:52`; `api/app/auth/identity.py`). The SSE proxy forwards without a login (`web/app/api/events/route.ts`). Pinned base image digests are not set (D14 in `status.md`). The MCP endpoint is plain HTTP on localhost with a bearer token (L5 in section 4 for the wider transport point). Acceptable for the pilot; none of this may leave the laptop without D2 and TLS (M12, L5).

## 4. Confirmed findings

Severity: High = blocks a planned capability or breaks an approved security rule for the current build. Medium = a real gap that must be closed before the stage that depends on it. Low = hardening or a design point to confirm.

### High

- **H1. Terraform-declared resources never reach `deployed`, so direct modify and the "verified deployed" view are unreachable.** `api/app/services/inventory.py:229-236` sets `identifier=None` for every declaration. `api/app/discovery/reconcile.py:179-183` then never matches, and `reconcile.py:129-138` never returns `not_deployed`. Direct modify requires `deployed` (`inventory.py:929-944`). Decision S4 (29 Dec) forbids tags and state reads in Stage D, so there is no current source of a verified cloud identifier for declared resources. Feasible fix: an owner decision on the identity source for Stage D (for example a tag convention, or sanitized state metadata in Stage G), or accept that only config-only modify works until Stage G. Test impact: D.7 direct-path acceptance cannot pass as written.

- **H2. No AWS account identity check before discovery or deployment.** `api/app/integrations/aws_discovery.py:41-53` has no `sts` operation. `api/app/services/inventory.py:271-291` and `319` run collection with the read role of the target's account, without comparing the account the role reached with the expected one. `api/app/routers/project_admin_api.py:388-389` stores `connection_status="unverified"` and no route changes it. The planned check is in `.claude/tasks/01-discovery.md:21` (T0-02, unchecked) and is held in `02h` pending owner decisions O-1 and O-4. Risk: wrong-account data stored under a production label. Required: `GetCallerIdentity` on the read role, compared with an expected account reference, before each run and before each plan or apply. The expected ID must stay out of rows (O-1).

- **H3. Lease tokens are model-visible and holder identity is self-declared (deviation from decision 3).** `api/app/mcp_server.py:194` returns `lease_token` to the model. `mcp_server.py:201`, `208`, `219`, `364` and `373` take it as a tool argument. `mcp_server.py:183` and `255` take `holder` as free text. `docs/decisions.md` (owner decisions, item 3, 29 Dec) forbids a session credential as a tool argument or in chat context. The planned fix is `.claude/tasks/02e-stage-e-cursor-integration.md` E23-1 and E12-1 to E12-4. Interim: stop returning the lease token in tool results, and never accept it as a plain argument once a transport header exists. The shared token alone is not an agent identity.

- **H4. Secret-shaped content is saved in the diff store before any scan.** `api/app/services/workspace.py:115-123` runs `git add -A` and captures the whole patch with `--binary`. `workspace.py:125-131` writes it to `_diffs/` with no content check. The view-side redaction (`api/app/routers/requests_api.py:127-133`) removes only lines matching the value patterns, so a secret written in a different shape is stored and served. A secret file in the clone that is not in the agent's `.gitignore` is captured in full. The planned Stage F checks (`.claude/tasks/02f-stage-f-validation-and-local-branch.md`) run after this point. Required: exclude secret-named files before staging, scan the patch before saving, and cap the stored size.

- **H5. One global Terraform source for every project (multi-client isolation).** `api/app/services/inventory.py:174-181` (`configured_source_root`) reads one path from `SBE_SOURCE_REPO`. `inventory.py:328` scans it for every run of every project and target, so the declarations of one client's source appear in another client's inventory. The source is per project in the decisions (`docs/decisions.md`, "sbe-terraform-source ... the source changes for every project"). Compose sets the variable once (`docker-compose.yml:58-63`). This is acceptable for one client on one laptop, and it blocks Stage K and any second client. Required: a source reference per project or repository connection, resolved per run.

### Medium

- **M1. Restricted targets are listed to any project member.** `api/app/routers/projects_api.py:98-119` returns all targets with no visibility filter; `api/app/services/project_context.py` (used by `get_project_context`, `mcp_server.py:226-250`) lists restricted targets with a marker. The test at `api/tests/db/test_auth_rbac.py:119-122` covers an open target only, and `api/tests/db/test_target_rbac.py:114-139` covers requests only. `status.md` states that hidden targets return 404 in lists, which is not true for this route. Fix: apply `visible_target_ids` and add a test with a restricted target.

- **M2. Live event stream reveals restricted-target activity.** `api/app/routers/events_api.py:47-70` filters by project only. `api/app/services/inventory.py:440-452` writes `inventory.updated` with the target key in the payload, and request events carry request codes and states. A viewer with no target membership sees those events. Fix: filter events by target visibility, or omit target fields from project-wide events.

- **M3. Secret detection is narrow.** The value patterns are `AKIA`, `ghp_` and PEM headers only (`api/app/domain/secret_check.py`, `SECRET_VALUE`). `ASIA` temporary keys are not matched, although `docs/design/secrets-and-credentials.md` section 4.4 requires them. The name pattern is checked only on dictionary keys (`contains_secret`), so a value such as `"password = hunter2"` in a string passes. Required: add `ASIA`, add generic assignment patterns and apply the scan to values and diff lines.

- **M4. Account IDs and ARNs are accepted in request configuration.** `api/app/services/requests_db.py:95-103` checks size and secret shape only. The reference rules refuse account IDs and ARNs in other places (`api/app/routers/project_admin_api.py:98-104`). The EKS form asks for `role_arn` (`api/app/registry/catalog_policy.py`, `FORM_FIELDS`), so an ARN with an account ID will be stored in `requests.configuration` and returned to Cursor (`mcp_server.py:201`). Conflicts with the rule that rows hold no account IDs. Fix: refuse account IDs and ARNs in configuration, or accept a role reference that the platform resolves to an ARN itself.

- **M5. Create requests do not check selector values against inventory or the target's account.** `api/app/services/requests_db.py:195-214` validates the resource type, size and secrets only. Fields such as `ami`, `subnet_id` (`aws_instance`) and `role_arn` (`aws_eks_cluster`) are free text on the generic form, so a request can name an AMI or subnet that does not exist in the target's account. Modify requests are checked (`inventory.py:892-968`); create requests are not.

- **M6. The subnet form reads the mock registry, not discovered inventory.** `web/lib/api/subnets.ts:28` calls `/targets/{key}/vpcs`, answered from `api/app/registry/mock_data.py:33-56` (`api/app/routers/subnets.py:37-53`). The discovered selector endpoint (`api/app/routers/inventory_api.py:247-262`) is not used by that form. Two sources of truth for VPCs. Acceptable only while the dashboard runs on mock data (`docs/decisions.md`, "Dashboard first, with mock data"); must change in Stage D before acceptance.

- **M7. Cross-project duplicates are not detected.** `aws_accounts` is unique only per project and label (`api/app/db/schema.py:155`); nothing prevents two projects registering the same account reference or the same AWS account. Import ambiguity counts only items in the same project (`api/app/services/inventory.py:639-652`). Two projects could then import or manage the same resource in two states. Required before Stage G: a check on the resource across projects and accounts, and a rule that one resource has one owning state.

- **M8. Targets are not checked against their account's environment, and there is no target API.** `api/app/db/schema.py:162-185` makes `targets.aws_account_id` nullable and has no check that `targets.environment` matches `aws_accounts.environment`. No route creates targets or stacks (`api/app/routers/` contains none; the gap is GAP-1 in `02h`). A production target could point at a development account, and the only way to set it is the seed.

- **M9. Discovery lock is process-wide and held across network calls.** `api/app/services/inventory.py:64-65` and `305-319`. One slow account blocks every project's discovery in the process. Limited by the single-process rule (`docs/decisions.md`, D16). Fix in Stage I with the advisory lock, and do not hold the lock during AWS calls.

- **M10. Source scan has no size limit, and the reported revision may not match the content.** `api/app/discovery/terraform_source.py:200` parses each `.tf` file with no size limit, and the whole tree is kept in memory. `terraform_source.py:134-165` reads the revision from HEAD without checking that the working tree is clean, so the stored `source_revision` may not describe the files that were scanned. Fix: a size and count cap, and refuse a dirty tree or record a dirty flag.

- **M11. Source declarations are shown as `managed` without verified ownership.** `api/app/discovery/reconcile.py:197` and `200` set `ownership_status="managed"` for every declaration, whether or not any identity was verified. The owner rule (Stage G import, `docs/decisions.md` owner decisions item 7) is that the dashboard shows ownership only after verification. The current behaviour is a source fact labelled as ownership. Fix: label the state as declared in source, or add a separate verified-ownership state.

- **M12. The web has no authentication and every visitor is the local dev identity.** `docker-compose.yml:52` sets `SBE_AUTH_MODE: local_test`, and `api/app/auth/identity.py` maps every call to `SBE_DEV_USER`. The web proxy (`web/app/api/events/route.ts`) forwards without login. Acceptable on 127.0.0.1 only (`docker-compose.yml:65`, `77`). Must be replaced before any other host can reach it (D2, decision of 28 Dec: local only until D2 is answered).

### Low

- **L1. Instance inventory has no VPC or subnet link.** `api/app/integrations/aws_discovery.py:281-283` store `attributes={}` for instances, so EC2 dependencies and the impact of a change cannot be shown. Required for C13 (modify impact view, architecture section 7.1). Planned in the EC2 modify work; no task ID found in `02d`.
- **L2. Config-only modify accepts `not_deployed`.** `api/app/services/inventory.py:835` and `945`. Decision 8 names `unknown` and `not_verified`. The code is wider. Confirm with the owner or remove.
- **L3. Discovery start needs `create_request`.** `api/app/routers/inventory_api.py:196`. A requester can trigger AWS calls. Acceptable with the role model in `docs/design/auth.md`, but a separate `run_discovery` permission would be clearer.
- **L4. Denied requests for unknown projects store the raw slug.** `api/app/auth/rbac.py:158`. Bounded to 128 characters and recorded with a null project. Low, but do not log raw input.
- **L5. MCP project scope comes from an environment list and the endpoint is plain HTTP.** `api/app/mcp_server.py:166-168`, `api/app/settings.py:36`, `api/app/services/request_queue.py:81-82`. `SBE_AI_Terraform_Platform_Architecture.md` section 17.6 says the scope is checked against the `projects` table on every call. TLS is needed before anything leaves localhost.
- **L6. Target grant can exceed the project role (owner to confirm).** `api/app/auth/rbac.py:55-68`. A viewer with a target `requester` grant can create requests on that target. Confirm the intent; if not intended, cap the target role at the project role.
- **L7. Approval gate binds only request code and plan hash.** `api/app/integrations/interfaces.py` (`ApprovalGate.is_approved`). Decision 3 (29 Dec) also requires the code revision, target, account, state version and expiry. Design fix before Stage G; no current defect.

## 5. Deviations from approved decisions

| Decision | Current code | Finding |
|---|---|---|
| Decision 3 (29 Dec): session credential never a tool argument or in chat context | `mcp_server.py:194`, `201`, `208`, `219`, `364`, `373` | H3 |
| Decision 6 and S4: a direct modify needs a verified deployed resource | Declared resources never reach `deployed` (`inventory.py:235`) | H1 |
| Decision 8 (S4): config-only deployment states are `unknown` or `not_verified` | `inventory.py:835` also allows `not_deployed` | L2 |
| Decision 7 (29 Dec): dashboard shows ownership only after verification | `reconcile.py:197`, `200` | M11 |
| Decision 7 and rule O-1: no 12-digit account IDs in rows | Accepted in configuration (`requests_db.py:95-103`) | M4 |
| Architecture 17.6: MCP principal checked against the projects table | Environment list only (`mcp_server.py:166-168`) | L5 |
| Architecture 8: STS account verification before init and apply | Not built (C03) | H2 |
| `status.md` B.2: hidden targets return 404 in lists | Not true for `GET /targets` | M1 |

## 6. Strengths to keep

- Deny-by-default AWS allowlist with a botocore hook and a test that keeps it exact (`aws_discovery.py:41-53`, `184-189`, `219`, `357-359`).
- Role reference read from the database by target, never from the client (`inventory.py:271-291`).
- Identity fails closed (`api/app/auth/identity.py`; `api/app/main.py:82`), and API docs are off outside local mode (`main.py:41-42`).
- Reconciliation rules that refuse to call a partial or unverified result definite (`reconcile.py:129-146`).
- Reference-only records with a refusal for IDs and ARNs on the account and repository routes (`project_admin_api.py:98-104`).
- Append-only audit with allowlisted detail (`api/app/services/audit.py`).
- Source scan that refuses symlinks, secret-named paths and paths outside the root (`terraform_source.py:88-92`, `167-206`, `212-217`).
- Diff reads confined to the diffs folder by file name with a size cap (`requests_api.py:117-126`).

## 7. Unverified

1. botocore paginators for `DescribeImages` and the other collector operations, and whether `PaginationConfig={"PageSize": n}` is accepted by each (`aws_discovery.py:386-389`). botocore is not installed here; not installed and not checked.
2. The provider snapshot 5.100.0 and its count of 1526 resource types (`api/app/registry/provider_schema/`). Not parsed.
3. Required arguments and nested blocks for `aws_eks_cluster` (for example `vpc_config`) and `aws_instance`, and whether the generic form renders nested blocks. Not checked against the schema.
4. Whether the before-call hook also covers retries and paginator internals in every botocore version. Read from code only.
5. Whether the Stage C and D test results recorded in `status.md` are accurate for this commit. No tests were run.
6. The web pages that read the mock `/vpcs` endpoint beyond `web/lib/api/subnets.ts:28`. Not exhaustively searched.
7. `docs/design/cursor-integration.md` (E.0 draft): referenced in `docs/decisions.md` but not in this commit (it is on `gent/dev-02/e0-design` per `status.md`). Not reviewed.
8. The HashiCorp Terraform MCP image pin: not in this commit. Not reviewed.
9. Sections 4 to 12 of `docs/design/secrets-and-credentials.md` and the body of `docs/design/database.md` were read by heading and selected lines only. Trigger and grant behaviour were not verified against the live schema.
10. Whether `read_source_revision` handles packed refs and worktrees correctly (`terraform_source.py:134-165`). Read from code only.
11. Whether the `RUN_LOCK` hold time reaches the client timeouts in practice. Estimated from `aws_discovery.py:67-71`, not measured.

## 8. Recommended order for the Tech Lead (inputs to the consolidated analysis)

These are review inputs, not the final gap list. The Benchmark Analyst and the consolidated analysis will deduplicate them against the approved GAP-1 to GAP-6 items.

1. Before Stage D acceptance: H1 (owner decision on the identity source), M6 (subnet form on discovered selectors), M1 and M2 (target visibility on targets and events), H4 (secret exclusion and scan before diff storage).
2. Before any real AWS call: H2 (account identity), M8 (environment match and target API, GAP-1), M11 (ownership labelling).
3. Before Stage E starts: H3 (session credentials and holder identity), L6 (owner decision on target role), M3 and M4 (secret and account-ID refusal in configuration).
4. Before Stage G: M7 (cross-project ownership), L7 (approval binding), L2.
5. Before Stage K or any second client: H5 (per-project source), M9 and M10.
6. Before any use outside the laptop: M12 (authentication), L5 (TLS and project table check).

## 9. Relationship to existing roadmap items

- GAP-1 (targets and stacks API), GAP-3 (role reference validation), GAP-4 (state key uniqueness) and GAP-6 (instance types and key pairs) are already planned in `.claude/tasks/02h-architecture-gap-tasks.md`. This review does not restate them except where they are the fix for a finding (M8 uses GAP-1).
- The "held back" items in `02h` (account identity, read role, state-based import check) are confirmed here as H2, C02 and C14.
- Nothing in this review changes an approved decision. Items marked "owner to confirm" (H1, L6, L2) need an owner entry in `docs/decisions.md` before any change.
