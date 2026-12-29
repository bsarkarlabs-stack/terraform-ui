# Decisions log

Each decision is recorded once, with the date and who decided. Changing one needs a new entry that supersedes the old one.

| Date | Decision | Decided by |
|---|---|---|
| 2026-12-28 | Browser portal first; Cursor extension later (PLAN_REVIEW Q1) | Owner |
| 2026-12-28 | Source repository on GitHub, if the Bitbucket migration is approved (Q2) | Owner |
| 2026-12-28 | UAT: policy-based auto-apply after clean plan. SBE client and production: mandatory human approval (Q3) | Owner |
| 2026-12-28 | GitHub Free plan. Branch protection and environment reviewers are not used now; the portal enforces approval and conflict checks (Q4) | Owner |
| 2026-12-28 | Initial workspace: separate disposable Git clone per request, on the owner's laptop (Q5) | Owner |
| 2026-12-28 | Stack: Next.js + FastAPI + PostgreSQL + Docker Compose (Q6) | Owner |
| 2026-12-28 | Dashboard first, with mock data. Live UAT data and account IDs deferred until the M0 inputs are provided | Owner |
| 2026-12-28 | Conflict check blocks and reports; it never overrides automatically (PLAN_REVIEW section 3, item 5) | Owner |
| 2026-12-28 | Apply workflow lives in a separate automation repository; the apply role trusts only its `main` branch | Owner |
| 2026-12-28 | Migrations use Alembic (SQLAlchemy 2.x), not hand-written SQL files | Owner |
| 2026-12-29 | `.terraform.lock.hcl` is required in each applicable Terraform root stack. Cursor must never modify or delete it. Provider upgrades are never automatic (F7-3, F1-1) | Owner |

## Provisional (easy defaults, reversible, owner may change)

| Date | Default | Why provisional |
|---|---|---|
| 2026-12-28 | Node 24 pinned in `web/.nvmrc` and Docker image | Owner has not chosen the Node line |
| 2026-12-28 | `CLAUDE.md` created as a short index to status.md and the rules | Owner did not ask for it explicitly; easy to remove |
| 2026-12-28 | Proxy-based 404 for unknown mock request IDs (`web/proxy.ts`) | Temporary; replaced by an API lookup later |

## Owner statements, recorded for the plan (not yet final decisions)

| Date | Statement | Status |
|---|---|---|
| 2026-12-28 | Terraform source clone lives in its own repo (`sbe-terraform-source`) because the source changes for every project | Repo created; import waits for I-1 |
| 2026-12-28 | The Cursor AI model is chosen by the owner inside Cursor's settings, not in this repo | Owner decision, recorded here only as a rule |
| 2026-12-28 | Flow: from the UI, Cursor generates the Terraform change automatically; the backend validates it and pushes it to the SBE source repo (`sbe-terraform-source`) | Owner statement |
| 2026-12-28 | Changes go to a request branch (not straight to a PR for now; no direct push to `main`). Target sequence later: plan, approval, apply | Owner, refined |
| 2026-12-28 | Merge rule: UAT automatic, SBE and production by a person. Set up later together with CI/CD, not now | Owner |
| 2026-12-28 | Testing mode for now: direct flow (request branch, no PR, no merge automation). The application is being tested first | Owner |
| 2026-12-28 | Next build order: MCP server for Cursor first (with its own tests), then Cursor features | Owner |

## Deferred (not decided on purpose; see status.md section "Deferred")

- Python lock file format (pip-tools or uv). Current exact pins are used.
- Login method and project membership for the API (D2).
- ~~Database models (D3).~~ Done (29 Dec 2026 check): migrations `0001` to `0006` on PostgreSQL; see status.md, Done table.

## MCP servers: one server, no separate AWS MCP (owner decision, 28 Dec 2026)

- One MCP server only: the platform's own `sbe-infrastructure`. Cursor talks to it and to nothing else for this flow.
- No separate AWS MCP server. AWS reads ("what is built, what is not") go through the backend's read-only discovery, and the AI gets sanitized results through `get_aws_inventory`. The AI never holds AWS access.
- Owner principle: if one MCP can do the job, use one. Keep it simple; apply enterprise practices in a simple form, without over-engineering.
- Superseded 29 Dec 2026 (see the section at the end of this file): HashiCorp's Terraform MCP server is adopted as the second MCP server, with a pinned official image. The pin is not yet verified.

## Dynamic catalog (PROPOSED, owner review pending; see docs/design/dynamic-catalog.md)

- The resource catalog comes from the pinned Terraform AWS provider schema, not from hardcoded pages. New AWS resources appear as `discovered`; the owner enables each one before it gets a form.
- Blocked list (IAM, KMS, and more) is owner input (O-4). Provider version pin is owner input (O-2).

## Open (owner input needed)

- Automation repository name (S2)
- M0 inputs: Terraform source location, UAT account and VPC details (read-only), Cursor plan and data-sharing permission (S3)

## MCP test loop: local work folder, mock source, token location (provisional, 28 Dec 2026)

- Disposable clones live in ./work/<request-id> on the laptop (bind-mounted into the api container). Cursor opens that folder. Git-ignored.
- The Terraform source for the test loop is a LOCAL MOCK repo built from the fixture by scripts/make-mock-source.sh (.mock-source/, git-ignored). The real SBE source (I-1, Q-C) replaces it by changing SBE_SOURCE_REPO.
- SBE_MCP_TOKEN lives in the git-ignored .env for now (owner: rotate and move later). Cursor needs it in the Windows user environment, because ${env:...} in .cursor/mcp.json reads Cursor's environment.
- The request store was in memory with two MOCK requests (SBE_SEED_DEMO=1). Superseded: the store is PostgreSQL (D3 done, `PostgresRequestStore`); memory is used only without a database.
- Project scope for the agent: SBE_MCP_PROJECTS (proj-demo). Real per-user identity waits for D2.
## Dynamic catalog: provisional choices taken so the catalog can be built (28 Dec 2026)

The owner asked for every pending item that does not need the owner's input to be done. These are the defaults taken, all PROVISIONAL. Each one is a one-line change in api/app/registry/catalog_policy.py. The owner can change any of them.

- O-1 (show all types as discovered): taken. All 1526 types show as discovered; only the enabled list is requestable.
- O-2 (provider pin): 5.100.0, the latest 5.x that ~> 5.0 resolves to, matching the subnet fixture.
- O-3 (EKS cluster only): taken. aws_eks_cluster is enabled; node groups and IAM are not.
- O-4 (extra blocked prefixes): taken as aws_organizations_ and aws_sts_, on top of IAM and KMS. Owner to confirm.
- O-5 (exists-in-AWS check): deferred until UAT details arrive (I-2). Not built.
- Enabled for proof: aws_subnet (existing page), aws_instance (EC2), aws_eks_cluster (EKS).
- Blocked types return 403 on the form API, not 400, because the policy refused them, not the input.
- The web reads the catalog from the API without login. This is an exception to D4 and is local-only until D2 is answered.
## Cursor use with SBE code: owner statement (28 Dec 2026)

The owner states that the personal Cursor setup is approved for this use, and that all company approvals (client contract and company sign-off) are in place. Claude has not seen those documents. This statement is recorded as the owner's decision; the documents stay with the owner. The real SBE Terraform source is still not imported (I-1 open).
## Login during the test phase: owner decision (28 Dec 2026)

- No identity provider is needed now. Set up company SSO later, when the whole flow is done.
- During testing, one identity is used: the owner's GitHub account (bsarkarlabs-stack). Other people get their own accounts later.
- Code default (checked 29 Dec 2026): the test login is set by `SBE_DEV_USER` (`api/app/config.py:10`, read at line 103; `docker-compose.yml:53`). It defaults to `local-owner`, not to the GitHub login above. To use the GitHub login, set `SBE_DEV_USER=bsarkarlabs-stack` in the git-ignored `.env`. It applies only when `APP_ENV=local`.
- Scope: local only (APP_ENV=local, 127.0.0.1). Nothing is exposed outside the laptop until a real login (D2 option B or A) is built and tested (T1-07).
- Not yet built: the dev identity code (current_user) and the T1-07 tests. They come next when the owner says go.
- Update 28 Dec 2026: superseded by the Stage B decisions below (local test identity is now built in Stage B.2).

## Roadmap A to J and Stage F flow (owner, 28 Dec 2026)

| Date | Decision | Decided by |
|---|---|---|
| 28 Dec 2026 | Full sequence A → B → C → D → E → F → G → H → J. Stage E (Cursor integration) added. Stage F's complete acceptance requires Stage E real Cursor tests. Gate I (release hardening) before any real AWS or GitHub use | Owner |
| 28 Dec 2026 | Acceptance rule: a stage is accepted only when its real tests pass; connection-dependent work is "built, awaiting real test" | Owner |
| 28 Dec 2026 | Stage F flow follows the owner's diagram (`docs/design/stage-f-flow.png`). Failures return to Cursor as structured MCP errors; the platform never rewrites Terraform | Owner |

## Stage F technical choices (provisional, reversible)

| Date | Choice | Why provisional |
|---|---|---|
| 28 Dec 2026 | One linter (`tflint`) and one IaC scanner (`trivy config`). Checkov is the alternative | Avoid duplicate tools; owner asked for one scanner |
| 28 Dec 2026 | Validator runs with network disabled; providers come from an offline mirror verified by SHA-256 at image build | Owner asked for restricted network and trusted sources |
| 28 Dec 2026 | ~~Retry defaults: 5 attempts per request~~ **Superseded by decision 5 of the 29 Dec owner list: 3 coding attempts** (`SBE_MAX_ATTEMPTS`, default 3 in `api/app/config.py:74`). The 30 s minimum interval and 120 s step limit are unchanged. The Stage F validation retry limit (F10-2) is a separate setting and stays open | Tunable by owner |
| 28 Dec 2026 | Stage schemas in one migration each: D `0003_discovery`, E `0004_stage_e_cursor`, F `0005_stage_f_validation` | Matches the one-revision-per-stage rule. Superseded on 29 Dec, see next row |
| 29 Dec 2026 | Renumbered because `0003_stage_c_settings` is already the Alembic head: D `0004_discovery`, E `0005_stage_e_cursor`. Stage E's second revision is `0006_stage_e_cursor` (head on main), so `0006` is not free for F. F is `0009 (working name, confirm when Stage F starts)`: the next free number after `0008_db_composite_fks` (branch `agent/dev-11/db-composite-fks`). `0007_grants_hardening` is on `agent/dev-05/mustfix-enrollment-grants`. Each stage stays one migration per stage, with down_revision set to the previous head | Leader correction; no applied migration is edited. F number corrected in docs review (docs/decision-conflicts) |
| 29 Dec 2026 | Stage D needs one extra revision, `0004a_inventory_event_type`, to add `inventory.updated` to the platform event CHECK constraint. `0004_discovery` is already applied locally and is not edited. E stays `0005`; F is `0009 (working name, confirm when Stage F starts)` (see the row above) | Leader decision on the D.8 blocker; event type only, no other schema change |
| 28 Dec 2026 | Stage E pilot access: shared MCP token plus admin-issued, single-use, project-bound enrollment codes; agent sessions expire after 12 h and can be revoked | Owner correction; per-agent tokens are more setup work and can come later |
| 28 Dec 2026 | Lease renewal only by `renew_lease` with the current token and fencing epoch; cap 2 h. Idle Cursor is not assumed to send heartbeats | Owner correction |
| 28 Dec 2026 | Lint and scan are static (run before `terraform init`); the decision gate collects all results | Reading of the owner diagram; owner may correct |

## Stage B decisions (owner, 28 Dec 2026)

| Decision | Decided by |
|---|---|
| Stage A accepted. Stage B (backend foundation) starts, following the 7 mandatory requirements in architecture section 17.1 | Owner |
| Requests come from both the web portal and Cursor IDE (MCP `create_request`); both use one service | Owner |
| All Terraform generation and modification is done by the Cursor Agent, including subnet, EC2 and security-group port changes. No deterministic Terraform writer and no separate OpenAI API integration | Owner |
| Manual Cursor IDE execution now; execution mode is recorded per job and a background mode is prepared but not built. MCP does not start the Cursor IDE Agent | Owner |
| Live updates by authenticated, project-scoped SSE with replay after reconnect | Owner |
| Services restart automatically; background lease recovery and startup reconciliation | Owner |
| Database hosting: local Docker PostgreSQL | Owner (pilot) |
| Authentication: local test identity only, fail closed outside local development | Owner (pilot) |
| Audit retention: no automatic deletion during the pilot | Owner (pilot) |
| Audit access: project admins and auditors | Owner (pilot) |
| Existing EC2 sample and the Terraform source repository stay unchanged in Stage B | Owner |
| No live AWS calls, no `terraform apply`, no GitHub Actions deployment in Stage B | Owner |
| Do not push until the Stage B review is complete | Owner |

## Stage B technical choices (provisional, reversible)

| Date | Choice | Why provisional |
|---|---|---|
| 2026-12-28 | Two PostgreSQL roles: owner (migrations, via the `migrate` job) and `sbe_app` (runtime, no DDL) | Standard practice; exact grants may be tightened in review |
| 2026-12-28 | Recovery loop runs inside the API process (background task every 15 s), plus reconciliation at API startup. No separate worker service (owner: keep it simple, no extra microservices) | Supersedes the earlier "separate worker" choice |
| 2026-12-28 | Row-Level Security not used in Stage B (application checks and composite foreign keys only). Evaluated in docs/design/database.md section 5 | Owner asked for simplicity; can be added later if owner asks |
| 2026-12-28 | One Stage B schema revision (`0002_stage_b_schema`). `project_settings` and `secret_references` are added when their API is built | Owner: add tables only when a sub-stage needs them |
| 2026-12-28 | Two database roles only: `sbe_owner` (migrations) and `sbe_app` (API) | Owner: separate roles from local development onward; worker role removed with the worker service |
| 2026-12-28 | SSE uses polling of `event_history` (1 second) | LISTEN/NOTIFY can replace it without changing the event contract |
| 2026-12-28 | Legacy mock-registry endpoints require authentication and stay until the registry moves into the database | Keeps Stage B small |
| 2026-12-29 | Stage D backend and web development runs in parallel with Stage C closure (owner instruction: keep both developers on Stage D). Stage D acceptance and the Stage E start stay gated on Stage C acceptance passing (T-C4, T-C5, T-C7, T-C8, T-C9, T-C11/T-C12, and the 10 skipped e2e tests on the sbe-e2e stack) | Confirmed by the owner on 29 Dec (credential-independent Stage D work may run before Stage C acceptance closes). Stage D acceptance and Stage E still wait for Stage C acceptance. Recorded after the 03:41 audit flagged the gate |

## Single API process and the multi-process limitation (owner, 29 Dec 2026)

- The API runs with one worker (`--workers 1` in `api/Dockerfile`). The in-process lock, the sweep loop and the clone folder logic assume one process.
- Known limitation: with more than one API process, a clone can still be removed by one process while another process claims the same request. The store compare-and-set and lease fencing protect state, but not the clone folder across processes.
- Mandatory Stage I task before any production or multi-instance use: move clone removal and claim into a store-owned fencing step, or serialize with a database advisory lock per request, and add a two-process test. Stage I may not close without it.

## Stage C provisional choices (29 Dec 2026, reversible)

- API error shape stays FastAPI's `{"detail"}`. The plan suggested `{error, message}`. The web maps errors by status code and never shows `detail`, so the UI does not depend on it. Change in one place: `api/app` error handling and `web/lib/api/client.ts`.
- The web calls the API only from the server. No browser-side API address.
- Request detail now returns `configuration` and `lease_holder` (the agent name holding the active lease, never the token). This reverses the Stage B choice "stored configuration is not echoed back". Stage C plan item C4-4 requires the configuration in the detail view, and the owner approved that plan. Secrets are refused on input, so only references and plain values are stored. Test `test_t_b3_01` is updated to match.
- Validation errors return 400 (the global handler), not 422. Tests follow this.
- Project creator becomes that project's admin. Decided by the assistant with no explicit sign-off; the owner will confirm at Stage C review.
- Any project member can read the members list. Decided by the assistant with no explicit sign-off; the owner will confirm at Stage C review.

## Lease lifecycle and inventory reconciliation rules (owner direction, 29 Dec 2026, provisional)

Lease rules (detail in `docs/design/database.md`, section "Request and lease lifecycle"):
- Request state and agent lease are separate. A lease is an agent's right to work on a request now. It is not a request state.
- Submitted code revisions and their history are never deleted by expiry, release, retry or cleanup.
- Target behaviour: the coding lease is closed when the diff is persisted and the request reaches `CodeReady`. Current code does not do this yet (the lease stays open after submit). Implementation is assigned to developer-01 after the Stage C bug fixes.
- An expired lease on a `CodeReady` request never rolls it back to `Pending`. The request stays `CodeReady`, and the revision stays.
- A correction (`NeedsCorrection` to `Claimed`) always gets a fresh authorized lease with a higher fencing epoch. An old token is refused.

Inventory rules (detail in `.claude/tasks/02d-stage-d-aws-discovery-inventory.md`, section D.4):
- Three status fields per item, kept separate: source status, deployment status, Terraform ownership status.
- Identity is the verified cloud resource id plus the Terraform stack and address, within the project, target, account, region and stack scope. Names and tags are hints only.
- Ambiguous or incomplete evidence gives `unknown` or `not_verified`. `not_deployed` needs a successful scan and no verified match. A failed scan is never proof of absence.

## Owner decisions: HashiCorp MCP, data sharing, agent lifecycle, modify rules and Terraform import (29 Dec 2026)

These decisions come from the owner's direction of 29 Dec 2026. They supersede the open items above where they conflict.

1. **HashiCorp Terraform MCP is adopted.** It is the official HashiCorp server, run from a pinned official Docker image. Only public registry tools are enabled. HCP Terraform operations are disabled. GitHub Actions stays the deployment mechanism. The image tag and digest are not yet pinned. The candidate is the v1.x line (v1.2.0 in the GitHub releases page, read 29 Dec 2026). It is verified and pinned at Stage E setup (E21-3), and the owner approves the image before any real use.
2. **Cursor data sharing.** The conflicting statements in docs/design/cursor-data-sharing.md and in "Cursor use with SBE code" above must be reconciled in writing. Until company and client authorization is verified, only sanitized sample source is used with Cursor.
3. **Session credentials never appear in model-visible content.** A session credential, token or secret must not be a tool argument or part of the chat context. Authentication uses a trusted transport: an MCP HTTP header set by the client configuration, or a trusted integration layer. Project-level and target-level authorization still applies on every tool.
4. **Lost sessions follow the existing lease and fencing rules.** A CodeReady revision and the request history are preserved. A stale agent action is refused by fencing, and a duplicate execution is prevented. Details are in docs/design/cursor-integration.md (E.0 draft).
5. **Coding attempts.** The default is three total coding attempts per request, configurable (SBE_MAX_ATTEMPTS). This replaces the earlier default of five. The validation retry limit in Stage F (F10-2) is a separate setting and is still open.
6. **Modify rules (Stage D, D.7).**
   - A direct modify request is allowed for a Terraform-managed resource that is verified and deployed.
   - A configuration-only change is allowed for a Git-defined, Terraform-managed resource whose source identity is verified, whatever its deployment status (rule 8 below).
   - An unmanaged or unverified AWS resource is never treated as Terraform-managed, so it cannot be a modify target.
   - A missing observed_run_id returns a controlled 400 or 409 response, never HTTP 500.
7. **Terraform import (new capability).** The inventory gets a controlled import option. Its stages:
   - Stage D: import eligibility, inventory status, and the request interface (D.12).
   - Stage E: Cursor generates the resource configuration and the declarative import blocks, with HashiCorp MCP for provider documentation.
   - Stage F: validation, security checks, and Git integration.
   - Stage G: the import plan, human approval, and execution through GitHub Actions.
   - Stage H: the end-to-end import pilot.
   - Import rules: exact identity and state ownership must be verified. A duplicate import into the same or another state is refused. Ambiguous ownership blocks execution. Configuration-driven imports are used where the project's Terraform version supports them. The plan must show only the import, with no create, update, destroy or replace. Human approval is required before execution. State is verified after import. The dashboard shows ownership only after verification. Audit history, plan references and commit tracking are kept.
   - No real AWS import runs in Stage D or E. No separate import service, configuration engine or AI provider is added.
8. **Deployment identity and configuration-only modify (S4, owner decision, 29 Dec 2026).** Source identity is kept separate from AWS deployment and Terraform ownership verification. Stage D adds no mandatory Terraform tags and reads no Terraform state.
   - A configuration-only modify request is allowed for a Git-defined resource when the project, the repository (active connection), the source revision (40-hex), the stack and the Terraform resource address are verified. The deployment status may be `unknown` or `not_verified`. A cloud resource ID, an observed AWS run ID and a confirmed `not_deployed` status are not required.
   - Deployment classification stays conservative. Never report `deployed`, `managed` or `not_deployed` without sufficient verified evidence. Names and tags are matching hints only. `unknown` and `not_verified` are kept when the evidence is incomplete.
   - Unmanaged AWS resources remain eligible only for the controlled Import workflow (D.12).
   - A configuration-only request creates a Cursor coding request. It does not bypass Stage F validation or the Stage G plan, approval and apply controls.
   - Stage G may use authorized, sanitized Terraform state metadata for stronger deployment and ownership reconciliation. Raw state is never exposed to the Cursor Agent and never stored in the application database.
## Owner confirmation: resource modification and source discovery policies (29 Dec 2026)

1. **Modification and plan impact.** A modification request follows Cursor → Validation → GitHub → Terraform Plan → Approval Policy → Apply. Cursor inspects the existing configuration and its dependencies, and lists the Terraform files it adds, changes or removes. The actual code diff is shown before deployment. Validation and a real plan run through the approved pipeline. The plan shows creates, in-place updates, destroys, replacements, affected dependents and unchanged resources. Replacements, destructive operations and possible service disruption are highlighted. Before and after values are shown with sensitive values redacted.
   - Stage mapping: the Cursor inspection, file list and diff are Stage E and F. Validation is Stage F. The plan impact view, the approval gate and apply are Stage G.
2. **Destructive changes need explicit approval, even in UAT.** Automatic apply applies only to non-destructive changes. Any destroy or unexpected replacement needs explicit approval. This tightens the UAT policy-based auto-apply rule from the initial owner decision Q3. It does not change the client and production approval rule.
3. **Apply the exact reviewed plan only.** Approval is invalidated when the code, the plan, the target or the relevant state changes. Plan history, code revisions, approval records and deployment results are kept.
4. **Source discovery, pilot rules.**
   - A modification needs a verified repository, branch, source revision (40-hex), Terraform stack and resource address. The branch is not stored yet, so it is a Stage E or F gap to close.
   - The conservative `source_status = ok` requirement stays for the pilot. This confirms the partial-scan refusal that was raised in QA and open in decision 8, which the owner now accepts for the pilot.
   - A modification is blocked when the relevant source files or dependencies cannot be verified.
   - Deployment status and Terraform ownership are never inferred from names or tags alone.
5. **After the pilot.** Resource-level and dependency-level verification, so that an unrelated partial discovery failure does not block a valid request. Not in scope now.
6. **Open.** The owner's message ended at "Keep deployment status". The last rule is incomplete and is not recorded. The owner should resend it.

## Stage C and D closure: routine engineering decisions (owner approved, 29 Dec 2026)

The owner approved these and delegated routine SSE and test decisions to the Tech Lead. Each one keeps the approved architecture, security rules and acceptance criteria.

1. **SSE late-commit delivery (C6-5, B.7).** The stream keeps the approved replay contract. T-B7-05 is unchanged. A newly visible event is held while any transaction that was running when the event was first seen is still open. Events go out in id order, and a held event holds back the later ones. There is no lookback window, and no new infrastructure.
   - Trade-off accepted for the pilot: a long open transaction delays live events for its project until it ends.
   - Revisit in Stage I if discovery or import transactions become long.
2. **Selector test data (Stage C and D acceptance).** The seeded inventory has a managed, deployed test VPC `vpc-mock-01` in `unified-uat`. The Stage C subnet specs choose their VPC through the real selector. A separate target with no VPC covers the empty and disabled state. T-D10-03's exact VPC list includes `vpc-mock-01`. No app bypass was added.
3. **Modify identity is enforced by the backend** (the approved rule for dashboard, REST and MCP). The caller's `existing_item_id` is authoritative. `resource_reference` is derived from the item's stored Terraform address, and a caller-supplied value is accepted only on an exact match.
4. **T-D10-02 is repeatable.** Its `beforeAll` resets only the test-only `client-sandbox` discovery runs of `proj-demo` that nothing references. No assertion changed.

## Centralized secrets and credentials (PROPOSED, owner review pending, 29 Dec 2026)

Not locked. The owner has not decided these items. Design: [docs/design/secrets-and-credentials.md](../design/secrets-and-credentials.md). Stage C and D closure is not delayed, and no code is written for this.

Proposed rules, to be confirmed by the owner:
1. Metadata and secret values are stored apart. Rows hold references and status only. No secret value, access key, session token or private key is returned by any API, MCP tool, log, audit event or Cursor workspace.
2. Credential methods in order of preference: AssumeRole from an existing identity; local AWS profile (laptop, UAT only); GitHub OIDC (CI); GitHub App installation token (GitHub connection); static access key as a fallback only.
3. Secrets are resolved inside the backend broker, for one purpose, in memory. Missing, expired, revoked or mismatched credentials fail closed.
4. Pilot secret provider: Compose file secrets (read-only, owner-only). Stage I adds AWS Secrets Manager with KMS or the company vault. No separate secret service.
5. The dashboard can add, verify, rotate, revoke and disconnect references. Nobody can reveal a stored value.

Open owner decisions (recommendation in brackets):
- O-1 Expected AWS account ID: keep in the provider file, shown masked, not in rows [recommended].
- O-2 Static access key fallback: UAT and local only, 90-day rotation, blocked for SBE and client production [recommended].
- O-3 Enterprise secret store: AWS Secrets Manager if the platform runs in AWS, otherwise the company vault [recommended, decide before Stage I].
- O-4 Read role: AssumeRole with external ID, read-only actions [recommended].
- O-5 GitHub connection: GitHub App (works on Free) [recommended]; fine-grained token as fallback.
- O-6 Two-person rule for replacing or revoking production credentials [recommended].
- O-7 Pilot value entry: owner places values in the provider file until Stage I [recommended].

## Regional instance-type reference catalog (APPROVED, 29 Dec 2026)

Owner approval: regional instance-type discovery is approved, but instance types are a searchable, paginated reference
catalog. They are not deployed resource inventory.

1. Instance types are stored in a reference catalog table, separate from `inventory_items`. A catalog row never counts as
   deployed, managed or unmanaged, and it never creates an inventory row.
2. Defaults: current-generation families only; refresh at most once per 24 hours per region; results cached in
   PostgreSQL; page size 25 (maximum 100); search by type name and family.
3. Discovery uses the read-only `DescribeInstanceTypes` operation only, added explicitly to the EC2 allowlist with a test.
4. A failed refresh keeps the last good cache and marks it stale. It never empties the catalog.
5. Acceptance: paginated and searchable catalog query; no inventory rows are created for instance types; TTL respected;
   failed refresh keeps the stale cache; the dashboard labels the catalog as reference data.

## Architect review findings: owner direction (29 Dec 2026)

Source: docs/reviews/architect-review.md (review/architect-review, commit 4afd284).

1. H1 (Terraform ownership): names and tags are never proof of Terraform ownership. Stage D keeps Unknown and Not Verified
   deployment status, and keeps configuration-only modification eligible when source identity is verified. Stage G adds a
   trusted, read-only state metadata adapter that verifies Terraform address to AWS identity. Raw state is never exposed to
   the AI and never stored in ordinary application storage.
2. H4 (secret scan before store) and the confirmed target and SSE authorization leaks are security defects. Fix now,
   with targeted security regression tests.
3. H5 (global source repository, multi-client isolation) and H3 (MCP lease token exposed to the model) must be fixed
   before real Cursor or multi-project operation.
4. H2 (no AWS account identity check) must be fixed before real AWS discovery or deployment.
5. Account IDs and role references may be stored as restricted configuration metadata, under the approved policy.
6. Acceptance claims are corrected to match the review. The B.2 claim on target visibility and the B.8 claim on secrets
   are not accepted until the fixes above are verified.
7. Progress auditor (owner direction, 29 Dec 2026). This replaces the earlier rule that the progress-auditor runs only
   on alerts. The progress-auditor runs a timed, read-only review every four minutes over every project member
   (Project Manager, Tech Lead, Phase Team Leads, developers, senior developers, QA, architect and benchmark analyst).
   Its report goes to the owner through the Project Manager, who relays it unchanged. Alert generation is stopped.
   Cost: about 15 review runs an hour. The owner may lower the cadence later.
   **OWNER-NEEDED (cadence conflict):** this item says every four minutes. `.claude/tasks/ORCHESTRATION.md` line 36 says
   two minutes ("the two-minute cycle the owner requested"). Owner to confirm one value; not decided here.
   Recorded in .claude/tasks/ORCHESTRATION.md and .claude/agents/progress-auditor.md.
8. Progress auditor (confirms item 7). A read-only auditor reviews the whole team every four minutes and reports to the
   owner through the Project Manager. No alert-based invocation.
9. The 29 Dec GitHub checkpoint push was authorised. This is not production acceptance. Stage C and Stage D acceptance
   stay open until their tests and QA verdicts pass.
10. Development continues in parallel across all phases. Worktree isolation and branch ownership stay in force.
11. Expert reviews (Infrastructure Platform Architect and Enterprise Platform Benchmark Analyst) run after significant
    merges and at milestones, not on a timer.
12. Transient-error retries: up to five, with bounded backoff. This covers transient infrastructure errors only.
    Coding attempts stay at three (29 Dec rule 5). The validation retry limit (F10-2) is still open: owner to confirm.
13. HashiCorp Terraform MCP approved. Image hashicorp/terraform-mcp-server:1.2.0, digest
    sha256:bd095e2b442a2cb61255fe4db52f9e824f35d307a2044784c95d37a93f18d324. Verified 29 Dec 2026: server 1.2.0, only the
    registry toolset enabled, nine registry tools, and no plan, apply, workspace or run tool. Run with
    `--toolsets registry`. No TFE token is passed. ENABLE_TF_OPERATIONS stays unset.
    **Status (checked 29 Dec 2026): the digest is verified but NOT yet pinned.** `docker-compose.hashicorp-mcp.yml:17` still reads `image: hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP`. Writing the verified digest there is open (Stage E21-3).
14. Stage K approved for self-service onboarding and configuration. Plan: docs/planning/02k-stage-k-onboarding.md.
15. Estimates and deadline: the Project Manager collects estimates from every Phase Lead, then sets a realistic delivery
    deadline. Until then, no date is recorded.
16. Architect recommendations accepted (docs/reviews/architecture-29dec.md):
    - D1 (M4): account IDs and ARNs are refused in request configuration. They may be stored only in the verified AWS
      account configuration, as restricted metadata.
    - D2 (L2): config-only modify keeps `not_deployed` under the approved S4 rules.
    - D3 (L6): a target role is capped at the project role.
    - D4 (H2, H6): AssumeRole with an external ID before Stage I.
    - D5 (M12): company SSO through OIDC for the first non-local use.
    - D6 (H5): repository connections are project-scoped (repo_ref schema).
17. Benchmark recommendations accepted (docs/reviews/enterprise-benchmark-29dec.md):
    - E-3: audit export from the dashboard at Stage I.
    - E-19: runner per target, decided once the UAT endpoint is known.
    - E-18: drift reporting is report-only, at Stage I or J.
    - E-11: the dashboard approval queue plus one notification channel, which the owner picks.
    - E-20: a state lock per stack. Rollback only by a new request.
    - E-4: the requester can withdraw a Pending request.
18. Lease tokens are sensitive credentials. They never enter model-visible content (tool arguments, tool outputs, chat
    context, logs or audit rows). Session-bound authentication must be enforced before any real Cursor integration.
    This is a gate for Stage E (H3, essential).
    **Status (checked 29 Dec 2026): NOT MET. Item 18 stays NOT MET until H3 closes.** The lease token is still returned to the model: `claim_request` returns `lease_token` (`api/app/mcp_server.py:246-257`, the return at :257). It is still taken as a tool argument by `get_request_configuration` (:264), `heartbeat` (:271), `report_progress` (:282), `update_request_status` (:427-431) and `submit_code_diff` (:436), and by the stack-directory tool (:460).
19. Stage E development may proceed before Stage C acceptance. Verified, reviewed and compatible changes merge into
    int/project. Mandatory security and dependency gates still apply (decisions.md items 13, 18; H3 and L5 before real
    Cursor use).
20. senior/d10-consolidate (269754d) is the canonical D.10 branch. Checked 29 Dec 2026: it is already an ancestor of
    int/project, with no missing commit. Other D.10 lines are superseded and kept, not deleted.
21. Reassignment: Senior-03, Senior-04 and every available developer take independent pending tasks. Waiting for QA on
    earlier work is not a reason to stay idle. Final; no further approval is needed for these assignments.

## 2026-12-29 owner-delegated decisions (TL, provisional)

Source: the owner delegated these decisions to the Tech Lead on 2026-12-29. Each row is PROVISIONAL-TL. The owner reviews them later and may change any of them with a new entry. Rows above are not changed.

| Date | Decision | Decided by |
|---|---|---|
| 2026-12-29 | P-3 Approver rule: the requester cannot approve their own request. Destroy or replace needs two different approvers. Approvers come from the project admin group (separation of duties) | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | P-4 Approval expiry: 24 hours | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | E23-1 Lease token transport: Option B (trusted local bridge). The token is not sent in the client header | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | S-8 Stage C and D acceptance: NOT ACCEPTED for now. Closing condition: web Playwright and DB tests pass, then owner sign-off. Acceptance is the owner's decision | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | P-2 Automation repository name: default `sbe-terraform-automation`. Placeholder until the owner confirms the name | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | P-8 Plan file retention: 90 days. Plan JSON is not stored in the portal; only its hash is kept | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | P-11 Post-apply verification scope: subnet only, for the pilot | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | GAP-3 Web display of API errors: fixed copy only ("Check this value." and "The platform did not accept these values."). The raw API reason is not shown | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | Full-stack Lead team model: keep the current TEAMS.md roster, no change. The docs-teams branch stays KEEP-PENDING | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | Cursor data sharing: no production data. Only dev and mock data until the written conditions are met | PROVISIONAL-TL. Owner reviews later |
| 2026-12-29 | GitHub commit identity: `bsarkarlabs-stack` (in use now) | PROVISIONAL-TL. Owner reviews later |

Not decided. These stay placeholders and are not written as facts:

- IdP name, GitHub usernames, membership list, approver names (at least two), and whether the Bitbucket source exists. These need owner facts.
- Push to `main`: not authorized. Nothing is pushed to `main` on this basis.
- Stage K OWN-1 to OWN-9: the Stage K owner decides these.
- Stage G P-2, P-3, P-4, P-8 and P-11 are listed above with their provisional values. Their final values need owner review.
- Full-stack Lead model and GAP-3 display: provisional only until the owner reviews them.
