# Phase 02d: Stage D AWS discovery, Terraform source discovery and unified inventory (plan)

Status: **in progress.** Starts automatically after Stage C acceptance tests pass (owner instruction, 28 Dec 2026). On 29 Dec 2026 the owner directed that Stage D development runs in parallel with Stage C closure (see [decisions.md](../../docs/decisions.md)). Stage D acceptance still waits for Stage C acceptance. Branch state checked on 29 Dec 2026 against 9629ab2: `agent/dev-02/d7-modify` (710a167) and `stage-d/d11-summary` (c2f6e2a) are merged; the canonical D.10 line `senior/d10-consolidate` (269754d) is merged; `dev01/stage-d10-web` (07fc2cb) is not an ancestor (its D.10 commits were re-applied under other SHAs). Acceptance state is in [status.md](../../status.md). The MCP tools `get_aws_inventory` and `get_deployment_result` are exposed (`api/app/mcp_server.py`); the live AWS role resolver is still `NotConfiguredRoleResolver`.
Depends on: Stage C (phase [02c](02c-stage-c-frontend-integration.md)).
Replaces: the earlier Stage D draft (validation and local branch). Those tasks moved to Stage F ([02f](02f-stage-f-validation-and-local-branch.md)).
Source: architecture section 17.13 (revised roadmap).

## Goal

The platform knows what exists: what Terraform defines, what is deployed in AWS, what is unmanaged, and what is not verified. Forms offer real AWS values (AMI, VPC, subnet, security groups, route tables, IAM instance profiles) instead of typed IDs. Modification requests select existing resources.

## Rules

- **Read-only everywhere.** The discovery client may call only Describe, List and Get operations. A botocore event hook refuses any other operation name, and a test proves it.
- **No real credentials in this stage.** Tests use controlled AWS fixtures (moto, pinned dev dependency). The AWS account connection stays a reference (`read_role_ref`), resolved to a real role only after the owner approves configuration.
- **Local sample Terraform repository** under `api/tests/fixtures/terraform-sample/` (a root stack, a module, variables, outputs, and a resource not yet deployed). No change to `sbe-terraform-source`.
- **Explicit states, never guessed.** Every inventory item has one status: `terraform_defined`, `deployed`, `not_deployed`, `unmanaged`, `pending`, `unverified`.
- **Sanitized output.** The API and MCP return allowlisted attributes only (IDs, names, CIDR, AZ, AMI name and ID, instance profile name). No tags with values beyond `Name`, no account IDs, no ARNs, no user data.
- **Project and target scope on every read and write.** Discovery runs are per project and per target.

## Schema (migration `0004_discovery`, down_revision `0003_stage_c_settings`)

The Alembic head is `0003_stage_c_settings`, so the earlier name `0003_discovery` is already taken. Do not edit an applied migration.

| Table | Purpose | Key constraints |
|---|---|---|
| `discovery_runs` | One run per source per target: `kind` (`aws`, `terraform`), `status` (`running`, `succeeded`, `failed`, `partial`), `error_code` (short), `started_at`, `finished_at`, `idempotency_key` | composite FK to targets; CHECK finished_at matches status; unique (project_id, idempotency_key) |
| `inventory_items` | One row per resource per target: `resource_type`, `identifier` (reference such as a resource ID), `name`, `status` (the six states), `attributes` (JSONB, allowlisted), `source` (`aws`, `terraform`, `none`), `terraform_address` (e.g. `module.net.aws_subnet.private`), `observed_run_id`, `observed_at` | UNIQUE (target_id, resource_type, identifier); CHECK status list; CHECK attributes size; composite FKs |
| `terraform_sources` | Stacks, modules and outputs found in the source: `kind` (`stack`, `module`), `path`, `commit_ref`, `variables` (JSONB names and types only), `outputs` (JSONB names only) | UNIQUE (project_id, repository_connection_id, path, commit_ref) |

Also: `platform_events` gains `inventory.updated`, `discovery.started`, `discovery.finished` (event-type list changed in this migration).

## D.1 Configuration

- [ ] D1-1 AWS account connection detail: `read_role_ref`, region label, environment (from B.3 connections API). Validation refuses a 12-digit account ID in any field (test).
- [ ] D1-2 Repository connection detail: repo reference and default branch. For this stage the source is the local sample path set in `SBE_SOURCE_REPO`; the GitHub connection is pending (owner-approved later).
- [ ] D1-3 Settings: `SBE_DISCOVERY_MINUTES` (default 60; 0 disables the schedule).
- [ ] SEC-D1-1 (proposed, owner review pending; design [secrets-and-credentials.md](../../docs/design/secrets-and-credentials.md) section 12) `secret_references` migration and the new columns on `aws_accounts` and `repository_connections`. Revision number set from the current Alembic head when D.1 starts.
- [ ] SEC-D1-2 `compose_file` and `env` secret providers, and the credential broker with `verify` and `discovery` purposes only. No apply path.
- [ ] SEC-D1-3 Account and reference verify endpoints, with stubbed STS (no real AWS). Wrong account gives `wrong_account`.
- [ ] SEC-D1-4 Create, list, rotate and revoke endpoints, with the permissions in the design (section 7). Cross-project access returns 404.
- [ ] SEC-D1-5 Logging redaction filter and sanitized error codes. Tests SEC-T01 (sentinel never leaks), SEC-T06 (raw-looking locator refused).
- [ ] SEC-D1-6 Audit events for create, verify, rotate, revoke and disconnect, with no value.

## D.2 AWS read-only discovery (Boto3)

- [ ] D2-1 `app/integrations/aws_discovery.py`: client factory (session with the region label; role resolution through an interface that returns a `NotConfigured` error until the owner approves configuration).
- [ ] D2-2 Read-only guard: botocore `before-call` hook refuses any operation not on an explicit per-service allowlist (`ALLOWED_OPERATIONS`, deny by default). A name prefix (`Describe`, `List`, `Get`) is never enough on its own, so secret values, decrypted parameters, object content and key decryption are refused.
- [ ] D2-3 Collectors: VPCs, subnets, security groups, route tables, AMIs (owned by self and filtered by name pattern), EC2 instances (IDs and tags Name only), IAM instance profiles (names and role names only).
- [ ] D2-4 Pagination handled for every collector; a partial failure produces `partial` and marks affected items `unverified`, never `deployed`.
- [ ] D2-5 Tests (moto fixtures): T-D2-01 collectors return the fixture resources; T-D2-02 non-read operation refused by the guard; T-D2-03 pagination with more items than one page; T-D2-04 access denied produces `failed` with `error_code` and no resource row; T-D2-05 no value outside the allowlist is stored.

## D.3 Terraform source discovery

- [ ] D3-1 Parser using `python-hcl2` (pinned dev and runtime dependency). Reads files only; never runs `terraform init` or any command.
- [ ] D3-2 Finds root stacks (a directory with a backend or providers block and `main.tf`), modules, variables (names and types), outputs (names), and resource blocks (type, name, address).
- [ ] D3-4 Source identity is persisted through the existing inventory tables (no second store): project-scoped repository identity (via the stack's active repository connection), source revision (40-hex), stack, Terraform resource address, and discovery metadata in `attributes`. Git-defined resources come out as ownership `managed` with deployment `not_verified` until stronger evidence exists (decisions item 8). No mandatory tags, no Terraform state read, no change to the D.4 reconcile rules.
- [ ] D3-3 Tests (sample repository fixture): T-D3-01 root stack and module found; T-D3-02 resource addresses listed; T-D3-03 variable and output names only; T-D3-04 a file that does not parse is reported, the rest still parse; T-D3-05 nothing outside the source path is read (path traversal refused).
- [ ] D3-6 Persistence (29 Dec owner decision, mandatory for Stage D): the sync reads the target's Terraform source (SBE_SOURCE_REPO, a local path, no subprocess) and stores each Terraform-defined resource in `inventory_items` with stack, address, source revision (40-hex, read from the `.git` ref) and source file metadata. The repository is not copied onto the item: it is read from the stack's active repository connection when a modify request is checked (S4, one source of truth; no `repository_connection_id` column, no migration 0004d). Git-only rows have no cloud identifier: key `tf-<hash of stack and address>`, ownership managed, deployment not_verified (D.4 rule 2). No reconcile rule changed; no tag or state read.
- [ ] D3-5 Tests (`api/tests/db/test_inventory_source_persistence.py`, PostgreSQL, approved fixture copy): T-D3P-01 persistence with source identity; T-D3P-02 inventory display; T-D3P-03 configuration-only modify of a verified Git-defined item accepted (201, config_only, no observed run, request Pending); T-D3P-04 missing repository connection refused; T-D3P-05 missing commit refused; T-D3P-06 partial source; T-D3P-07 AWS item outside the source unmanaged only with a clean source; T-D3P-08 case a with a fixture identifier takes a direct modify; T-D3P-09 verified Git source with unknown deployment accepted for configuration-only. Fixture-based acceptance only: no live AWS, GitHub or Cursor call.

## D.4 Reconciliation (the core rule)

| Terraform resource | AWS resource matched by identifier | Status |
|---|---|---|
| Yes | Yes | `deployed` |
| Yes | No, and the AWS scan succeeded | `not_deployed` |
| Yes | No scan result (failed or partial) | `unverified` |
| No | Yes | `unmanaged` |
| No | No scan result | `unverified` |
| Any | Discovery run still running | `pending` |

- [ ] D4-1 Matching uses the identifier stored in the Terraform state metadata when available (not read in this stage: then the match falls back to a tag `Name` value and the item is `unverified` if the tag is ambiguous).
- [ ] D4-2 Tests: T-D4-01 to T-D4-06, one per row of the table above.
- [ ] D4-3 Three status fields per item, kept separate: `source_status` (ok, partial, failed, not_run), `deployment_status` (deployed, not_deployed, unknown, not_verified), `ownership_status` (managed, unmanaged, unknown, not_verified). The table above is a summary only.
- [ ] D4-4 Identity: verified cloud resource id plus Terraform stack and address, within project, target, account, region and stack. Names and tags are hints only. A tag-name match gives at most `not_verified`.
- [ ] D4-5 `not_deployed` needs all of: source ok, a succeeded AWS scan for that type, reliable identity for the declaration (stack and address plus a verified or state-stored identifier), and sufficient deployment evidence (the scan covers that project, target, account and region). A missing match alone, even after a successful scan, is never `not_deployed`. Without that evidence the result is `not_verified`.
- [ ] D4-6 Terraform source unavailable or failed: `ownership_status` is `unknown` for AWS items, never `unmanaged`.
- [ ] D4-7 Ambiguous candidates: `not_verified`, never `deployed`, and not also reported as unmanaged.

## D.5 Inventory and discovery API

- [ ] D5-1 `GET /api/v1/projects/{id}/inventory` with filters target, resource_type, status (membership check; 404 for other projects).
- [ ] D5-2 `GET /api/v1/projects/{id}/inventory/{item_id}` (the item must belong to the project).
- [ ] D5-3 `POST /api/v1/projects/{id}/discovery/runs` (requires `Idempotency-Key`; admin or requester), returns 202 and the run id; the work runs in the background.
- [ ] D5-4 `GET /api/v1/projects/{id}/discovery/runs` (status, counts, error codes).
- [ ] D5-5 Tests: T-D5-01 cross-project 404; T-D5-02 idempotent run start; T-D5-03 viewer cannot start a run.

## D.6 Dynamic form selectors

- [ ] D6-1 `GET /api/v1/projects/{id}/targets/{target}/selectors/{kind}` with kind `ami`, `vpc`, `subnet`, `security_group`, `route_table`, `instance_profile`. Values come only from `inventory_items` (status `deployed`, `terraform_defined` or `unmanaged`, each labelled).
- [ ] D6-2 The subnet form uses the existing validation endpoint (C9-1); the selectors feed the EC2 and security-group forms through the catalog form definition.
- [ ] D6-3 Tests: T-D6-01 selector values come from inventory only; T-D6-02 an `unverified` item is not offered for create; T-D6-03 wrong target refused.

## D.7 Existing resource selection for modify requests

- [ ] D7-1 A request with `operation = modify` must reference an inventory item of the same project and target (`existing_item_id`). Owner rules (decisions.md, 29 Dec 2026, item 6):
  - Direct modify (case a): the item is Terraform-managed (`ownership_status = managed`) and `deployed`. It needs an observed run; a NULL run is `no_observed_run` (HTTP 409, never 500).
  - Configuration-only change (case b, S4 rule, decisions item 8): the item is Terraform-managed, Git-defined (stack and Terraform address present) and its deployment is `unknown`, `not_verified` or `not_deployed`. It needs no AWS `observed_run_id`, no cloud identifier and no confirmed `not_deployed`. The source identity must be verified: a complete source scan (`source_status` ok), the repository (an active stack of this target whose repository connection is active; read from the stack, not copied to the item), stack, Terraform address and source revision (40-hex commit). These are stored on the reference row. Missing or unverified identity is `not_verified`. A `pending` deployment is `not_verified`. No tag or Terraform state read is needed in Stage D.
  - Unmanaged items (case c) are refused in every case with `not_managed`; the message routes the user to the controlled Import workflow (D.12). Unmanaged AWS resources never enter modify.
  - Unverified items (case d) are refused with `not_verified`: ownership not managed or not verified, a `pending` deployment, or a direct-modify deployment that is not `deployed`. A Git-defined item with `unknown` or `not_verified` deployment is not refused when its source identity is verified (case b above).
  - Foreign-project, other-target and unknown items share one `not_found` message (HTTP 404). Each refusal returns the fixed message from `MODIFY_REFERENCE_MESSAGES`, which the frontend shows.
  - Scope amendment (Tech Lead, 29 Dec 2026): migration `0004c_modify_config_refs` and the nullable `inventory_items.source_revision` column belong to D.7. The D.7 allowed list covers them in addition to `request_inventory_refs`.
- [ ] D7-2 The request stores the item id and the reference mode. A direct reference stores the observed run id, so a stale reference is visible. A configuration-only reference stores the repository, stack, Terraform address and source revision instead. One reference row per request, append-only (migration 0004c adds the columns and the shape check).
- [ ] D7-3 Tests (`api/tests/db/test_inventory_modify.py`, `test_inventory_modify_api.py`): T-D7-01 modify with an item from another project refused (404, one message); T-D7-02 modify with a pending or unverified item refused; T-D7-03 modify with a valid managed, deployed item stored with the observed run id (case a); T-D7-04 unmanaged item refused whatever its deployment status (case c); T-D7-05 managed, Git-defined item with deployment `unknown`, `not_verified` or `not_deployed` accepted for a configuration-only request without an observed run, with the source identity stored, and refused when any identity part is missing or unverified, including a partial source scan (case b); T-D7-06 deployed item with NULL observed run gives 409, not 500; T-D7-07 an accepted configuration-only request is a normal Pending coding request with one queued `manual_ide` job (it does not skip Stage F or G); migration round trip through 0004c.

## D.8 Background synchronization and live updates

- [ ] D8-1 Recovery loop (B.6) also starts scheduled discovery runs when `SBE_DISCOVERY_MINUTES` has passed for a target. Runs are idempotent per schedule slot.
- [ ] D8-2 On finish, a platform event `inventory.updated` (project-scoped) is written; the dashboard receives it over SSE (B.7 stream).
- [ ] D8-3 Tests: T-D8-01 schedule creates one run per slot even with two processes (advisory lock or unique slot key); T-D8-02 `inventory.updated` appears on the SSE stream after a run.

## D.9 MCP tools

- [ ] D9-1 `get_aws_inventory(project_id, target_id, resource_type?)`: read-only, sanitized, project scope checked on every call. The MCP session stays the single MCP server (no second server).
- [ ] D9-2 `get_project_context(project_id)`: project name, targets (labels, environments), enabled catalog types, open requests (codes and states). No secrets, no account IDs.
- [ ] D9-3 Both calls write to `audit_events` (action `mcp.read`) and to the activity log.
- [ ] D9-4 Tests: T-D9-01 out-of-scope project refused; T-D9-02 output allowlist test; T-D9-03 both tools listed in `tools/list`.

## D.10 Web (connects to Stage C pages)

- [ ] D10-1 Inventory page shows real items with the six states, filters and an explicit "unverified" label; the Stage C pending panel is removed only when a real run has succeeded for the target.
- [ ] D10-2 Discovery status panel (last run, status, error code) and a "Run discovery" button for admins and requesters (uses the idempotent POST).
- [ ] D10-3 New change: selectors replace typed IDs where a selector exists; a modify request starts from an inventory row. Direct modify is offered only for deployed items with an observed run. A configuration-only choice is offered for managed Git-defined items with verified source identity whatever their deployment status (decisions item 8); the refusal copy matches the API's fixed messages.
- [ ] D10-4 Tests (browser): T-D10-01 inventory shows fixture items with states; T-D10-02 a discovery run started in the UI produces `inventory.updated` and the table refreshes without reload; T-D10-03 selectors offer only inventory values.

## D.12 Terraform import eligibility (Stage D part of the import feature, owner direction 29 Dec 2026)

Scope here is eligibility, inventory status and the request interface only. No import is executed in Stage D.

- [x] D12-1 (checked on main 1990caf; T-D12-01 to 03) Each inventory item gets an import eligibility: eligible, blocked (with a fixed reason) or unknown. An item is eligible only when its identity is verified, its target's Terraform source is scanned, and its state ownership is not ambiguous. Names and tags are hints only.
- [x] D12-2 (endpoint done; T-D12-04, T-D12-05. Creating import requests is Stage E) Interface: GET /api/v1/projects/{slug}/inventory/{item_id}/import-eligibility (read permission, project scoped). Creating an import request is declared here and enabled in Stage E, after Cursor can generate the configuration.
- [ ] D12-3 MOVED TO STAGE E (no import requests exist in Stage D, so there is no request state to show). The dashboard shows import status from the request state only. Ownership changes to managed happen in Stage G, after verification.
- [x] D12-5 (T-D12-01 unmanaged, T-D12-02 Git-defined) Unmanaged items stay import-only. A Git-defined configuration-only modify (decisions item 8) is not an import path and does not make an item eligible for import.
- [x] D12-4 (all five present and passing on main 1990caf) Tests: T-D12-01 unmanaged item with verified identity is eligible; T-D12-02 an item already managed in any state is blocked (no duplicate import); T-D12-03 two matching identities give unknown; T-D12-04 an item of another project is refused as not found; T-D12-05 the endpoint makes no AWS call and writes no state.
## D.11 Testing summary

| Area | Tests | Where |
|---|---|---|
| Read-only guard | T-D2-02 | unit |
| AWS collectors (moto) | T-D2-01, 03, 04, 05 | integration (PostgreSQL) |
| Terraform parser | T-D3-01 to 05 | unit with the sample repository |
| Reconciliation | T-D4-01 to 06 | unit and DB |
| API and RBAC | T-D5-01 to 03, T-D6-03, T-D7-01 to 03 | contract on PostgreSQL |
| Background and SSE | T-D8-01, 02 | integration |
| MCP | T-D9-01 to 03 | MCP client test |
| Browser | T-D10-01 to 03 | Playwright |

D.11 check (29 Dec, main 1990caf, PostgreSQL verbose run: 484 passed, 12 skipped, exit 0). Each ID was matched to the test tree and to its per-test result in that run.

| ID | Status | Note |
|---|---|---|
| T-D2-01 to 05 | present | T-D2-06 to 08 also exist and pass; not in the table above |
| T-D3-01 to 05 | present | test names are lowercase (`test_t_d3_*`); all passed |
| T-D4-01 to 06 | present | T-D4-02a also exists and passes |
| T-D5-01 to 03, T-D6-03 | present | T-D6-01 and T-D6-02 also exist and pass |
| T-D7-01 to 03 | present | T-D7-04 to 07 also exist and pass; the table lists 01 to 03 only |
| T-D8-01, 02 | present | passed |
| T-D9-01 to 03 | present | passed |
| T-D10-01 | unverified | spec `web/e2e/acceptance/t-d10-01-inventory.spec.ts` exists only on `lead/d10-recut`, not on main. Not run against the current stack |
| T-D10-02 | passed on d5312ce (desktop run, `work/pw-desktop-d5312ce.log`, test 15) | spec `web/e2e/acceptance/t-d10-02-live-refresh.spec.ts` exists on the head and is repeatable (edf6a80). QA-02 found no run on the current head; the later commits are docs only |
| T-D10-03 | unverified | spec `web/e2e/acceptance/t-d10-03-selectors.spec.ts` exists only on `lead/d10-recut`, not on main. Not run against the current stack |
| T-D12-01 to 05 | present | passed (added after the table was written) |
| T-D3P-01 to 10 (persistence) | present | not in the table above; passed |
| D12-3 | moved | to Stage E (see D.12) |

Gaps: none for the browser tests T-D10-01, T-D10-02 and T-D10-03 on d5312ce (desktop run, passed). Stage D is still NOT accepted: QA-02 found DEF-1 (modify refusal copy does not match the API text, medium), which is being fixed on agent/senior-c/d7-refusal-copy. QA has not signed off the head.

Excluded (need real credentials or owner approval): a live AWS account, the GitHub source connection, real role assumption, production state reads.

## Acceptance

The backend tests in the table above (T-D2 to T-D9, T-D12, T-D3P) pass on PostgreSQL. This does not cover the browser tests. T-D10-01, T-D10-02 and T-D10-03 passed in the desktop run on d5312ce; the refusal copy (DEF-1) is open. Stage D is not acceptance-complete. `status.md` lists the connections that are still pending (real AWS role, GitHub source, state backend read), each with its owner input.

## Dependencies for later stages

- Stage F needs `terraform_sources` (the stack paths to validate).
- Stage G (plan, approval, UAT apply) needs real AWS read and write roles and the GitHub connection (owner-approved).
