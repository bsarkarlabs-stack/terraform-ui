# Final plan: SBE AI Terraform Platform (owner decisions applied)

Reviewed document: `SBE_AI_Terraform_Platform_Architecture.md` (v1.0, proposed design)
Status: this file records the plan as reviewed on 28 Dec 2026. Its "no code yet" wording is historical. For the current state (checkpoint, stages, acceptance, open decisions), read [status.md](status.md). Where this file and status.md differ, status.md and [docs/decisions.md](docs/decisions.md) are current.

Written for: the project owner (engineering plan, to confirm before M0 starts).

---

## 1. Goal (restated)

1. No hand-written Terraform. The user fills a form; the platform produces the Terraform change.
2. The form is dynamic: AWS choices (AMI, VPC, subnet, SG, IAM, KMS) come from live AWS data.
3. The AI work happens in Cursor (the owner has a Cursor subscription), driven by the platform through MCP.
4. Git push creates a PR; GitHub Actions plans it; approved changes are applied.

## 2. Decisions taken

| # | Question | Decision |
|---|---|---|
| Q1 | Form location | Browser portal first; Cursor extension later (same backend API) |
| Q2 | Source repository | GitHub (migrate Terraform source from Bitbucket, if the migration is approved) |
| Q3 | Deployment policy | Unified AWS UAT: policy-based auto-apply after clean plan. SBE client and production: mandatory human approval |
| Q4 | GitHub plan | **Free** (GitHub Actions on Free). Consequences in section 3 |
| Q5 | Workspace | Initially a separate, disposable Git clone on the owner's laptop, created per request |
| Q6 | Technology | Next.js + FastAPI + PostgreSQL + Docker Compose |

Still open (not blocking M0): exact Cursor plan and whether source code may be sent to the model (needed before phase 2); GitHub repo names and the Terraform repo location.

## 3. What GitHub Free changes (important)

Verified in search results; check the GitHub pricing page before final design.

| Feature on Free + private repo | Available? | Consequence |
|---|---|---|
| Branch protection / rulesets | No (for private repos on Free) | GitHub cannot force PR review or required checks before merge. The backend must enforce them. |
| Environment required reviewers | No (private repos need Enterprise) | Human approval for SBE/prod is enforced by the portal and checked by the apply job, not by GitHub. |
| Environment secrets / deployment branch rules | Not assumed | Do not rely on them. Use OIDC trust conditions instead. |
| Actions minutes | 2,000 min/month, standard Linux runners | Enough for the pilot. Validation runs on every push must be kept short. |
| OIDC to AWS | Yes | Used for plan and apply roles. |

Resulting controls (because GitHub will not enforce them):

1. **Apply workflow lives in a dedicated automation repository** that only the owner can write to. The apply role trusts only that repo's default branch (`ref:refs/heads/main`). Developers cannot change the apply workflow through the source repo.
2. **The apply job checks with the portal API** that an approval record exists, matches the plan hash, the target account, the source commit and has not expired, before it assumes the apply role. For UAT (auto-apply by policy), the same checks run, but without a human approval record.
3. **Branch protection and environment reviewers are not used now** (owner decision: not needed at this stage). Direct pushes remain a risk. Mitigation: the portal pushes through a GitHub App or fine-grained token that only the backend holds; the owner keeps personal write access minimal. Upgrading to GitHub Team or Enterprise is a later decision, only if SBE/production needs it.
4. **OIDC `sub` claim format** must be verified with a test workflow before writing trust policies (immutable owner/repo IDs apply to repos created after 15 July 2026).
5. **Conflict check before every new request, PR and apply.** The portal checks the same target and stack/state key before it proceeds. It reports the conflict and does not override it automatically. A conflict exists when any of these is true:
   - An open PR or unmerged branch already changes the same stack directory.
   - A request for the same key is in Pending, Claimed, CodeReady, AwaitingApproval or Applying state.
   - A saved plan's base commit is no longer the head of the branch (stale plan: re-plan required).
   - A Terraform state lock is active (S3 native lock).
   - Live inventory already has a resource with the same name, CIDR or ID.
   Requests for the same key run one at a time (queued). The conflict message shows the existing request, PR or run ID, and the next step: wait, cancel, or re-plan.

## 4. Target architecture (phase 1–2)

```text
Browser (Next.js portal)  ──HTTPS──▶  FastAPI (REST + MCP endpoint)  ──▶  PostgreSQL
                                        │
                                        ├─ AWS discovery (read-only role, STS checked)
                                        ├─ Request queue + leases + audit
                                        ├─ Disposable clone per request (laptop)
                                        │        ▲
                                        │        │ MCP tools (token from env var)
                                        │   Cursor IDE (operator-started session)
                                        ├─ Validation (fmt, validate, tflint, policy)
                                        ├─ Git push via GitHub App/fine-grained token (backend-owned)
                                        └─ GitHub API: dispatch plan / apply workflows
GitHub Actions (Free, private repos):
   plan workflow  → OIDC plan role  → saved plan → summary back to portal
   apply workflow (automation repo, main only) → checks portal approval → OIDC apply role → apply saved plan
```

Docker Compose services: `web` (Next.js), `api` (FastAPI, includes MCP endpoint), `db` (PostgreSQL). A `worker` service is added only in phase 7.

Rules carried from the document (kept):
- Browser never sends account IDs, role ARNs, repo paths or branch names that the backend does not resolve.
- AI workspace has no deployment credentials; apply role is never exposed to Cursor.
- Secrets are references only; plan files are encrypted and never committed.
- No use of `create-cluster.sh` / `destroy-cluster.sh` as the deployment engine.

## 5. Milestones

| Step | Content | Exit check |
|---|---|---|
| M0 | Locate Terraform source (not in this folder). Read-only inventory of UAT VPC, subnets, route tables, AMIs (no writes). Create GitHub repos (source; automation). Verify OIDC `sub` claim with a test workflow. Confirm Cursor plan and that code may be sent to the model. | Written inventory; test OIDC run passes or fails with a known reason |
| M1 | Project scaffolding: Docker Compose (web, api, db); Postgres schema for projects, targets, requests, approvals, audit; project config for SBE (targets: unified-uat, client-staging). Mock-free forms for one pilot: **private subnet in an existing UAT VPC** (VPC, CIDR, AZ, route table). Live VPC data via read-only role. | Form lists real VPCs/route tables; invalid CIDR blocked before save |
| M2 | Request queue and leases. MCP tools: `list_pending_requests`, `claim_request`, `get_request_configuration`, `get_project_context`, `submit_code_diff`, `update_request_status`. Backend clones repo per request into a temp directory; operator starts Cursor, which edits only that clone. | Cursor claims a request; diff appears in the portal |
| M3 | Validation: `terraform fmt -check`, `terraform validate`, `tflint`, policy scan: `trivy config` as the one IaC scanner (Checkov is the alternative only, decisions.md Stage F choices); deny-list for `local-exec`, `external`, unknown providers and workflow files. Failing diffs are returned with bounded errors. | Overlapping CIDR and bad AZ rejected before commit |
| M4 | After the conflict check passes (section 3, item 5), backend commits to a request branch. No PR is opened yet (Q-A in status.md: request branch only, no PR yet, never `main`). GitHub Actions plan workflow: STS account check, backend init with S3 state, saved plan, encrypted artifact, summary posted back. | Plan summary (add/change/destroy counts, account, commit SHA) shown in UI |
| M5 | Approval and apply. Conflict check runs first. UAT: auto-apply if policy allows and plan is clean. SBE/prod: portal approval required. Apply job re-checks approval, plan hash, source commit, account and expiry, then applies the exact saved plan with the apply role. Read-only verification afterwards. | UAT subnet created; no collateral replacement; audit entry with run ID and commit |
| M6 | Second pilot: EC2 new root stack (reusing the VPC via remote state). Third pilot: edit one security-group port with shared-group impact view and explicit approval. | Document section 13.1 scenarios pass |
| M7 (later) | Cursor background worker (phase 2) after Cursor SDK billing and plan limits are confirmed. | Not scheduled yet |
| M8 (later) | Cursor VS Code/Cursor extension panel (Q1 option B). | Not scheduled yet |

Not in scope now: EKS beyond a catalog proof (`aws_eks_cluster` is enabled only as a catalog proof, `api/app/registry/catalog_policy.py:16`; node groups and IAM are not), destroy operations, production, new-client onboarding, drift jobs, any SBE apply without approval.

## 6. Negative tests (must pass before SBE use)

From document section 13.2, plus Free-plan specific:
- Apply workflow dispatched from a non-`main` ref or a fork: apply role refused.
- Apply job with missing, expired or mismatched approval record: no `AssumeRole`.
- Plan hash changes between plan and apply: apply refused; new plan needed.
- Direct push to the automation repo by a non-owner: not possible (repo access check).
- Wrong account (STS check) or wrong state key: blocked before `init`.
- Open PR, pending request, or state lock on the same target and stack: new request or apply is blocked with a conflict message; nothing is overridden automatically.

## 7. Risks and estimates

- Estimate in the document (18–26 days for phases 1–6, one developer) is probably low. Treat M0–M5 as 3–4 weeks for one developer until measured.
- Biggest risks: GitHub Free limits (no branch protection/environment reviewers on private repos), OIDC trust format, Cursor MCP reliability with the installed version (a 2025 forum report says headers were ignored), and direct-push bypass.
- Cursor cost for phase 2 is unverified: Cursor models share one usage pool per subscription; the SDK is not on the Start plan; billing details come from secondary sources.

## 8. Next step

Start M0 and M1 when the owner confirms:
1. Repo names and whether the Terraform source is in Bitbucket today (for the migration).
2. The UAT account ID, region, VPC IDs, and the local path of the existing Terraform repo or ZIP.
3. The Cursor plan name and that code may be sent to the model.

## 8A. Centralized secrets and credentials (proposal, owner review pending)

Full design: [docs/design/secrets-and-credentials.md](docs/design/secrets-and-credentials.md). No code is written for it, and it does not delay Stage C or D closure.

- Store metadata and secrets apart. Rows hold references and status. Secret values, access keys, session tokens and private keys never go into rows, responses, MCP outputs, logs, audit events or the Cursor workspace.
- Prefer no stored secret. Order: AssumeRole from an existing identity (discovery, verify), a local AWS profile (laptop, UAT only), GitHub OIDC (plan and apply, CI only), a GitHub App token for the GitHub connection, and a static access key only as a fallback (UAT and local, 90-day rotation).
- Resolve secrets inside the backend broker, for one purpose, in memory. Fail closed on missing, expired, revoked or mismatched credentials. Verify the account (STS) before any action.
- Pilot: Compose file secrets, read-only, owner-only. Stage I adds AWS Secrets Manager (KMS) and write-only value entry. No separate secret service.
- Dashboard controls: add, verify, rotate (with new-version verification), revoke and disconnect. Viewers and requesters see masked status only. Nobody can reveal a value.
- Open owner decisions (design section 11): the expected account ID location, the access-key fallback policy, the enterprise secret store, the read-role mechanism, the GitHub App choice, the two-person rule for production, and pilot value entry.

## 9. Sources

- [GitHub plans and feature availability](https://docs.github.com/en/get-started/learning-about-github/githubs-plans)
- [GitHub rulesets availability](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub environments and deployment protection rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub Actions billing and included minutes](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- [GitHub: OIDC in AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [Cursor MCP configuration](https://cursor.com/docs/mcp)
- [Cursor pricing](https://cursor.com/docs/pricing)
- [Bitbucket Cloud repository access token permissions](https://support.atlassian.com/bitbucket-cloud/docs/repository-access-token-permissions/)

Items from search snippets and community threads (Free-plan private-repo limits, OIDC immutable-ID format, Cursor SDK billing, and the postponed self-hosted runner charge) should be re-checked on the official pages before design freeze.
