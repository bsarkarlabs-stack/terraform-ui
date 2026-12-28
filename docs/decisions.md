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
- Database models (D3).

## MCP servers: one server, no separate AWS MCP (owner decision, 28 Dec 2026)

- One MCP server only: the platform's own `sbe-infrastructure`. Cursor talks to it and to nothing else for this flow.
- No separate AWS MCP server. AWS reads ("what is built, what is not") go through the backend's read-only discovery, and the AI gets sanitized results through `get_aws_inventory`. The AI never holds AWS access.
- Owner principle: if one MCP can do the job, use one. Keep it simple; apply enterprise practices in a simple form, without over-engineering.
- Optional, not adopted: HashiCorp's Terraform MCP server for schema lookup. Decide later if our own `get_terraform_schema` is not enough.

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
- The request store is in memory with two MOCK requests (SBE_SEED_DEMO=1). Replaced by Postgres with D3.
- Project scope for the agent: SBE_MCP_PROJECTS (proj-demo). Real per-user identity waits for D2.
## Dynamic catalog: provisional choices taken so the catalog can be built (28 Dec 2026)

The owner asked for every pending item that does not need the owner's input to be done. These are the defaults taken, all PROVISIONAL. Each one is a one-line change in pi/app/registry/catalog_policy.py. The owner can change any of them.

- O-1 (show all types as discovered): taken. All 1526 types show as discovered; only the enabled list is requestable.
- O-2 (provider pin): 5.100.0, the latest 5.x that ~> 5.0 resolves to, matching the subnet fixture.
- O-3 (EKS cluster only): taken. ws_eks_cluster is enabled; node groups and IAM are not.
- O-4 (extra blocked prefixes): taken as ws_organizations_ and ws_sts_, on top of IAM and KMS. Owner to confirm.
- O-5 (exists-in-AWS check): deferred until UAT details arrive (I-2). Not built.
- Enabled for proof: ws_subnet (existing page), ws_instance (EC2), ws_eks_cluster (EKS).
- Blocked types return 403 on the form API, not 400, because the policy refused them, not the input.
- The web reads the catalog from the API without login. This is an exception to D4 and is local-only until D2 is answered.
## Cursor use with SBE code: owner statement (28 Dec 2026)

The owner states that the personal Cursor setup is approved for this use, and that all company approvals (client contract and company sign-off) are in place. Claude has not seen those documents. This statement is recorded as the owner's decision; the documents stay with the owner. The real SBE Terraform source is still not imported (I-1 open).
## Login during the test phase: owner decision (28 Dec 2026)

- No identity provider is needed now. Set up company SSO later, when the whole flow is done.
- During testing, one identity is used: the owner's GitHub account (bsarkarlabs-stack). Other people get their own accounts later.
- Scope: local only (APP_ENV=local, 127.0.0.1). Nothing is exposed outside the laptop until a real login (D2 option B or A) is built and tested (T1-07).
- Not yet built: the dev identity code (current_user) and the T1-07 tests. They come next when the owner says go.