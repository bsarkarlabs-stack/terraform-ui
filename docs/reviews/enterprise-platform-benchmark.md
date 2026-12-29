# Enterprise platform benchmark: IaC management platforms

Status: analyst draft for Tech Lead cross-review. Not an approved roadmap. No application code, configuration, task file or secret was changed.
Branch: `review/enterprise-benchmark` (from `tl/d10-base-merge` at `62656bc`).
Date of research: 29 Dec 2026 (every source below was read on that date unless marked otherwise).
Companion files: [dashboard-capability-matrix.md](../design/dashboard-capability-matrix.md). The final gap analysis is the Tech Lead's job after the architecture cross-review with `infrastructure-platform-architect`.

## 1. Method and limits

- Official vendor documentation was read with WebFetch and WebSearch. Where a page did not answer the question, the claim is marked **unverified**. Where a claim comes only from a search-result excerpt and the full page was not read, it is marked **search excerpt**.
- Some documentation pages returned 404 or did not contain the detail asked for. Those gaps are listed in section 9. Nothing was inferred from marketing pages or from competitor UIs. No proprietary interface was copied.
- Atlantis is open source. Its documentation is the project's own site, not a vendor product page.
- Products are compared on capabilities that matter to our design: approvals, policy, RBAC, audit, self-hosting and the execution boundary. Features that only suit large multi-tenant SaaS are listed and then marked out of scope.

## 2. Products covered (5 products, plus the SBE platform as baseline)

| # | Product | Deployment model researched | Sources read |
|---|---|---|---|
| 1 | HCP Terraform (Terraform Enterprise is the self-managed edition) | SaaS, plus HCP Terraform agents for private networks | S1 to S7 |
| 2 | Spacelift | SaaS, plus Self-Hosted (Enterprise tier) | S8 to S11 |
| 3 | env0 | SaaS, plus Self-Hosted Runners (Enterprise only) | S12 to S14 |
| 4 | Scalr | SaaS (self-hosted and agent details not verified) | S15 to S18 |
| 5 | Atlantis | Self-hosted, open source, PR-comment driven | S19 to S21 |

Products covered: **5** (plus the SBE platform as the comparison baseline).

## 3. Sources (URL, date read, what was used)

| ID | URL | Read | Used for |
|---|---|---|---|
| S1 | https://developer.hashicorp.com/terraform/cloud-docs/workspaces/settings/run-triggers | 29 Dec 2026 | Run triggers: up to 20 source workspaces; triggered runs do not auto-apply by default; admin needed |
| S2 | https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement | 29 Dec 2026 | Policy frameworks (Terraform, Sentinel, OPA); policy sets; enforcement levels; override by permitted users |
| S3 | https://developer.hashicorp.com/terraform/cloud-docs/users-teams-organizations/permissions | 29 Dec 2026 | Workspace Read and Write roles; permissions combined across organization, project and workspace scope; least privilege |
| S4 | https://developer.hashicorp.com/terraform/cloud-docs/api-docs/audit-trails (found by search) | 29 Dec 2026, search excerpt, page not read in full | Audit events retained 14 days; org-level audit token; API returns events from the past 14 days |
| S5 | https://developer.hashicorp.com/terraform/cloud-docs/workspaces/settings/run-tasks | 29 Dec 2026 | Run tasks at pre-plan, post-plan, pre-apply and post-apply; advisory versus mandatory |
| S6 | https://developer.hashicorp.com/terraform/cloud-docs/agents | 29 Dec 2026 | HCP Terraform agents: outbound-only connectivity to HCP Terraform |
| S7 | https://developer.hashicorp.com/terraform/cloud-docs/workspaces/run-states | 29 Dec 2026, **404, not read** | Intended for run-state and apply confirmation. Unverified (section 9) |
| S8 | https://docs.spacelift.io/concepts/policy/ | 29 Dec 2026 | Policy types: approval, plan, push, trigger, access, notification, task (deprecated). Approve and reject rules. Evaluation timeouts |
| S9 | https://docs.spacelift.io/concepts/spaces/ | 29 Dec 2026 | Spaces as a tree with per-space RBAC and inheritance; teams mapped to spaces |
| S10 | https://docs.spacelift.io/concepts/stack/stack-dependencies | 29 Dec 2026 | Dependency DAG; downstream runs wait for upstream; output sharing only from successful tracked runs; chain breaks on failure |
| S11 | https://docs.spacelift.io/self-hosted/ | 29 Dec 2026 | Self-Hosted includes the Enterprise tier features; customer runs the install; public worker pool not available |
| S12 | https://docs.envzero.com/guides/policies-governance/approval-policies (also docs.env0.com) | 29 Dec 2026 | Approval step after plan and cost estimate; Rego, `package env0`; outcomes allow, pending, warn, deny; deny wins; pending is the default |
| S13 | https://docs.envzero.com/guides/admin-guide/self-hosted-kubernetes-agent/overview | 29 Dec 2026 | Self-Hosted Runners run on the customer's infrastructure; secrets stay local; outbound-only network; Enterprise only |
| S14 | https://env0.com/blog/custom-rbac-roles (search excerpt) | 29 Dec 2026, search excerpt | Custom RBAC roles at organization, project and environment level. Interaction with approvals not verified |
| S15 | https://docs.scalr.io/docs/policy-as-code | 29 Dec 2026 | Enforcement levels hard-mandatory, soft-mandatory, advisory; Rego package `terraform`; `policy-checks:override` permission |
| S16 | https://docs.scalr.io/docs/workspaces-runs | 29 Dec 2026 | Run stages in order; OPA Approval stage for soft-mandatory policies; Apply Approval needs `runs:apply` |
| S17 | https://docs.scalr.io/docs/policy-checks (navigation only) and search excerpt of Scalr policy pages | 29 Dec 2026, partial | Post-plan hard and soft behaviour; PR approve and decline commands (`/scalr approve`) |
| S18 | Scalr self-hosted or agent model | not found | Unverified |
| S19 | https://www.runatlantis.io/docs/command-requirements.html | 29 Dec 2026 | Apply requirements: approved, mergeable, undiverged; approval not tied to a specific plan; any commenter can run apply once requirements pass |
| S20 | https://www.runatlantis.io/docs/security.html | 29 Dec 2026 | Threats from PR-supplied Terraform and `atlantis.yaml`; webhook secret; repo allowlist; fork PRs off by default; web basic auth; TLS |
| S21 | https://www.runatlantis.io/docs/ | 29 Dec 2026 | Landing page only: install, configure and use areas |

Note on S4 and S14: they are excerpts from search results. Treat them as leads to be checked before any decision.

## 4. Product findings

### 4.1 HCP Terraform / Terraform Enterprise

- **Access model.** Permissions are granted to teams at three scopes (organization, project, workspace). A team gets the highest level it holds from any scope. A narrower workspace role still applies even when an organization permission is broader (S3). Workspace roles named on the page are Read and Write. Plan, admin and custom levels exist per the product but were not read on the fetched page (S3 names only two).
- **Policy.** Policies are written in Terraform policy (HCL, v1.17+), Sentinel or OPA. A policy set holds one framework only. Sets apply globally or to projects, workspaces or stacks. Results are checked against the plan during each run. Failed policies stop the run depending on enforcement level, and users with permission can override (S2).
- **Run tasks.** Third-party checks run at pre-plan, post-plan, pre-apply or post-apply. Advisory tasks cannot block; mandatory tasks stop the run on failure, timeout or remote error. With several tasks, the most restrictive level wins (S5).
- **Run triggers.** A successful apply in a source workspace queues runs in connected workspaces. Trigger-initiated runs do not auto-apply by default (S1).
- **Audit.** HCP Terraform keeps audit events for 14 days, retrieved through the organization audit API. Audit trails are not available for Terraform Enterprise (S4, search excerpt). This is a short retention window, and a self-hosted platform can do better by default.
- **Agents.** HCP Terraform agents are lightweight and need only outbound connectivity to HCP Terraform (S6). Agent count depends on plan (S6).
- **Apply confirmation.** The exact manual confirmation step for applies was not verified (S7 returned 404). Do not rely on this claim.

### 4.2 Spacelift

- **Policies.** Approval policies return allow or reject through `approve` and `reject` rules. Plan policies use `deny` and `warn` after planning. Push policies decide how a Git push is handled. Notification policies route alerts. Evaluation timeouts are 45 s for plan and 5 to 10 s for others (S8).
- **Approval gating.** Multiple approval policies combine results, so one denial can override an approval (S8). Policy flags set earlier can be read by later approval policies (S8).
- **Spaces.** Spaces form a tree with delegated admin rights per space and inheritance from parent to child. Identity-provider groups map to spaces (S9). This is more structure than a small self-hosted platform needs.
- **Dependencies.** Stacks form a DAG. Downstream runs wait for an upstream tracked run. Outputs flow only from successful tracked runs with an apply phase. A failed run cancels the rest of the chain (S10). Useful later for our "module and stack dependency" view, not needed for the pilot.
- **Self-hosted.** Installed in the customer's own infrastructure; the customer runs workers. Self-Hosted includes Enterprise features, but the public worker pool is unavailable (S11). Data residency statements were not on the page (unverified).

### 4.3 env0

- **Approval policies.** Approval runs after plan and cost estimation and can allow, wait or cancel (S12). Policies are Rego files in a repository, with `package env0`. Outcomes are allow, pending, warn and deny. Missing rules default to pending. Any deny cancels the deployment (S12).
- **Enforcement points.** Policies are enforced on deploy and destroy and on PR plans. On a PR plan, a deny fails the check and pending is treated as allow, with approval deferred to deploy time (S12).
- **Input.** Policy input includes the plan, deployer, approvers, cost estimate and optional custom data (S12). This is useful: the plan and the approver identity are both available to policy.
- **RBAC.** Custom roles at organization, project and environment level (S14, search excerpt). How they interact with approvals was not verified.
- **Self-hosted runners.** Run on the customer's infrastructure; secrets stay local; logs can stay local; runners need outbound internet only; Enterprise only (S13).

### 4.4 Scalr

- **Enforcement.** Hard-mandatory errors the run. Soft-mandatory pauses for an override by a user with `policy-checks:override`. Advisory warns and continues (S15). Post-plan soft-mandatory policies enter an approval state (S15, S16).
- **Run lifecycle.** Pre-init, init, pre-plan (fmt, validate, OPA, Checkov), plan, post-plan (cost and OPA against plan JSON), OPA approval, apply approval (needs `runs:apply`), pre-apply, apply, post-apply (S16).
- **Auto-apply.** Manual confirmation is used when auto-apply is off; all runs wait for approval (S16). The behaviour with auto-apply on was not fully stated.
- **Self-hosted or agent model.** Not verified (S18).

### 4.5 Atlantis

- **Apply requirements.** Three optional conditions: approved (at least one reviewer other than the author), mergeable (provider-dependent) and undiverged (for the merge checkout strategy) (S19).
- **Weakness we should avoid.** Approvals are not tied to a specific plan. Atlantis checks approval at apply time, so an earlier approval can satisfy a later, different plan. The `--discard-approval-on-plan` flag only clears approvals on a new plan (S19). Our design (plan hash binding, section 8 of the architecture) is stronger.
- **Weakness two.** Once requirements pass, anyone who can comment on the PR can run `atlantis apply` (S19). Our design needs an authorized approver recorded on the platform.
- **Security guidance.** Atlantis runs with credentials that can reach infrastructure. PR-supplied Terraform can run providers, external data sources and local-exec, and `atlantis.yaml` comes from the PR branch. Use webhook secrets, a repo allowlist, TLS, web authentication, fork PRs off and a controlled provider source (S20). Our design already keeps Cursor away from deployment credentials and validates before plan, which addresses the same class of risk.

## 5. Common enterprise capabilities (cross-product)

| Capability | Seen in | Relevance to SBE platform |
|---|---|---|
| Policy as code at plan time (OPA, Rego, Sentinel) | HCP, Spacelift, env0, Scalr | Medium. We already plan static checks (Stage F: tflint, trivy). An OPA layer is optional later. Do not add a second policy language now |
| Advisory versus mandatory levels for checks | HCP run tasks and policies, Scalr, env0 | **High and cheap.** Stage F can record each check as advisory or blocking, consistent with decisions.md |
| Approval gate after plan, bound to the exact plan | Spacelift, env0, Scalr; Atlantis (not bound) | **Essential.** Already in the architecture (approval bound to plan hash and expiry) |
| Role per scope, least privilege | HCP, Spacelift | Partly in place: project roles plus target roles. Keep simple |
| Audit trail with retention and export | HCP (14 days), others | **Essential:** no automatic deletion (decisions.md). Export is a gap (see matrix) |
| Self-hosted runner with outbound-only network | HCP agents, env0 runners, Spacelift self-hosted | Matches the architecture (GitHub Actions executes plan and apply, with OIDC) |
| Dependency graph and output sharing between stacks | HCP run triggers, Spacelift | Later. Needed for the pilot only if a stack reads another stack's output (already done by `terraform_remote_state` in SBE code) |
| Spaces or nested organizations | Spacelift | Out of scope for now (small team, one project per client) |
| Notification policies and routing | Spacelift | Optional. Useful for approval requests |
| Drift detection | Spacelift (page links only, not read) | Later (Stage J or I). Unverified detail |
| Cost estimation before apply | env0 (cost step before approval), Scalr (Infracost) | Optional. Needs an external estimator; not in scope now |
| Custom RBAC roles | env0 (search excerpt) | Out of scope. Fixed roles are enough for the pilot |
| Private module registry | Scalr | Out of scope. Pinned provider and module sources cover the need |

## 6. Differentiating features and limits

- **Plan-bound approval with a 2-person or designated-approver rule.** Atlantis binds nothing; Spacelift and env0 approve per run. Our design binds to request, plan hash, source commit and expiry. Keep this difference.
- **Policy input includes approver identity (env0).** Useful: our approval record already includes the approver. Use it in the approval rule, not in a policy language.
- **Destroy and replacement rules.** Not found as a first-class feature in the researched pages. Our decisions.md rule (destructive changes need explicit approval even in UAT) is stricter than the reviewed products' defaults. Keep it.
- **Atlantis web and PR model.** Not appropriate for us: the platform is the approval surface, not PR comments.
- **Self-hosting limits.** Spacelift Self-Hosted reserves some features to SaaS. Vendor SaaS features such as the public worker pool are not available to self-hosted users. Our platform has no such constraint because it is self-built.

## 7. Fit with our self-hosted, Cursor-integrated design

Rules we keep (from SBE_AI_Terraform_Platform_Architecture.md, decisions.md and the owner's direction):

1. Self-hosted: FastAPI, PostgreSQL, Next.js, Docker Compose. No SaaS control plane is added.
2. Cursor generates all Terraform. The platform never writes Terraform. A benchmark feature that writes HCL in the platform is **out of scope**.
3. GitHub Actions is the only execution engine. No HCP Terraform, Spacelift, env0, Scalr or Atlantis runtime is added. Their approval or policy ideas can be copied as design only.
4. The portal enforces approval and conflict checks itself (decisions.md, GitHub Free plan). Native GitHub environment reviewers are not used.
5. UAT may auto-apply after a clean plan. Any destroy or replacement needs explicit approval. SBE and production need a person.
6. Session credentials never appear in model-visible content.
7. Audit has no automatic deletion during the pilot.

### 7.1 Appropriate for us (recommended, planned or to verify)

| Idea | Source | Fit | Stage suggestion |
|---|---|---|---|
| Advisory and mandatory levels per validation check | S2, S5, S15 | High | Stage F (F.10), as data in the check result |
| Approval recorded with approver identity and plan hash, shown in the UI | S12, S19 | High | Stage G (already planned) |
| Audit export (CSV or JSON) with filters | Architecture 4.2 "Filter and export" | High | Stage C or I, scheduled; not yet in a task |
| Requester can withdraw a Pending request | Common in all reviewed tools (general practice; not verified in the researched pages) | Medium | Stage C or B follow-up |
| Designated approver rule per target (UAT auto, SBE and production manual) | decisions.md Q3 | High | Stage G |
| Per-target status and last discovery run on the environment page | Operational need | Medium | Stage D follow-up |
| Monitoring view for expired leases, lost agent sessions and retries | Stage B recovery design | Medium | Stage E or F |
| Connection test action (architecture 10.2, `POST /connections/{id}/test`) | Architecture 10.2 | Medium | Stage D read-only connectivity |

### 7.2 Not appropriate now (out of scope or later)

- Sentinel and OPA authoring in the UI; a second policy language. Out of scope for the pilot.
- Spaces tree, nested organizations and custom RBAC roles. Out of scope for a small self-hosted team.
- Drift detection and scheduled plans. Later (Stage J); needs read-only state access and is an owner decision.
- Private module registry and a vendor marketplace of templates. Out of scope; reviewed templates come from the resource catalog.
- Cost estimation. Optional; needs an external estimator and owner approval.
- Vendor run tasks and agents. Out of scope; GitHub Actions is the execution engine.
- Auto-approval of anything that changes data in SBE or production. Forbidden by decisions.md.

## 8. Relationship to the Infrastructure Platform Architect

- Benchmark owns: enterprise functionality, workflow expectations and which features users need.
- Architect owns: technical feasibility, AWS and Terraform correctness and security validation (for example, the `DescribeInstanceTypes` allowlist and discovery limits).
- The cross-review and the single deduplicated gap list are the Tech Lead's step. This analyst has not written the final gap analysis or edited `.claude/tasks/INFRASTRUCTURE_GAP_TASKS.md`.
- The architecture document lists Stages A to J, with I as a gate. The enterprise analyst definition and `infrastructure-platform-architect.md` refer to a **Stage K** (onboarding wizard). Stage K is not defined in the roadmap. This needs a Tech Lead decision (flagged, not resolved).

## 9. What could not be verified

| Item | Why | Impact |
|---|---|---|
| HCP Terraform apply confirmation details | Run-states page returned 404 (S7) | Do not cite the apply step for HCP |
| HCP Terraform full audit trail page | Only a search excerpt (S4) | Retention (14 days) is repeated from search; verify before use in documentation |
| HCP Terraform workspace roles beyond Read and Write | Permissions page names only two (S3) | Limit claims to Read and Write |
| Scalr self-hosted or agent model | Not found in fetched pages (S18) | Do not claim Scalr self-hosting features |
| Scalr full policy-checks page | Navigation only (S17) | Use S15 and S16 for claims |
| env0 custom RBAC interaction with approvals | Search excerpt only (S14) | Unverified |
| env0 data sent to the control plane | Page did not list all data (S13) | Unverified |
| Atlantis full plan locking mechanism | Command-requirements page did not describe it (S19) | Unverified |
| Spacelift drift detection and data residency | Pages did not contain the details (S10, S11) | Unverified |
| Price and plan tiers | Not researched (out of scope) | Not claimed |
| Public demonstrations (videos) | Not reviewed | Not used |

## 10. Summary for the Tech Lead

- 5 benchmark products covered. Of 21 listed sources, 16 were read directly, 2 are search excerpts (S4, S14), 1 is navigation only (S17), 1 returned 404 (S7) and 1 was not found (S18). Section 9 lists what remains unverified.
- Most useful for us: mandatory versus advisory checks, approval bound to the plan and approver identity, audit retention and export, and outbound-only self-hosted runners.
- Biggest differences from competitors that we should keep: approval bound to plan hash and source commit (Atlantis does not bind approval to a plan, S19; the Spacelift, env0 and Scalr pages read do not show binding to plan hash and source commit, which is not the same as proving they lack it), no vendor control plane, and destructive-change approval even in UAT.
- Not to copy: policy DSLs in the UI, nested spaces, vendor run tasks and agents, cost estimation before pilot.
- Stage K is undefined in the roadmap (section 8).
