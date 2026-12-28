# Status: SBE AI Terraform Platform

Last updated: 2026-12-28 (session date)
Repo: https://github.com/bsarkarlabs-stack/terraform-ui (private, `main`)
Latest pushed commit: `bea2b29` (API tests T1-01/T1-05, security headers, auth design, status)

## How this file is used

1. A change to scope, decisions or test results is written in the matching `.md` first (PLAN_REVIEW.md, `docs/decisions.md`, or the phase file in `.claude/tasks/`).
2. This file is then updated to reflect it.
3. The owner reviews this file.
4. Only after review does new code or infrastructure work continue.

Read order for a new session: [CLAUDE.md](CLAUDE.md).
Phase details and test IDs: [.claude/tasks/README.md](.claude/tasks/README.md)
Decisions (owner, and provisional ones marked as such): [docs/decisions.md](docs/decisions.md)
Plan: [PLAN_REVIEW.md](PLAN_REVIEW.md)

## Done

| Area | What | How it was done | Evidence |
|---|---|---|---|
| Planning | Architecture reviewed; gaps listed; final plan with owner decisions | Reviewed the architecture file; research via web search; decisions in PLAN_REVIEW.md | PLAN_REVIEW.md, docs/decisions.md |
| Repo | Private GitHub repo `terraform-ui` created and pushed | `gh` and git from WSL Ubuntu-24.04 | commits `6fb1fe8`, `1baafab`, `1c8510b`, `0551835`, `442b179` |
| Task system | Phase files M0–M6, later items, rules, test plan, phase logs | Markdown in `.claude/tasks/` | .claude/tasks/ |
| Skills | terraform-validation, github-oidc-aws, portal-approval-and-conflict, mcp-cursor-tools, fullstack-developer, testing-base, python-backend | SKILL.md files in `.claude/skills/` | .claude/skills/ |
| Fixture | Reference subnet stack and tfvars example | HCL written; checked in WSL with Terraform 1.9.8 | `tests/fixtures/hcl/valid-subnet/`; `scripts/check-hcl.sh` passes |
| Web (step 1) | Dashboard, catalog, subnet form (live validation, tfvars preview), request list and detail, settings, mock banner | Next.js 16, TypeScript, plain CSS; mock data in `web/lib/mock-data.ts` | 22 Vitest tests pass; lint, tsc, production build pass |
| API (step 2, part 1) | `/health`, targets, VPCs, subnet validation (400 with field errors; 404 for unknown target or VPC) | FastAPI, Pydantic v2; rules in `api/app/domain/` | pytest pass; ruff clean; mypy strict clean |
| API docs security | `/docs` and `/openapi.json` are off unless `APP_ENV=local`; ReDoc off | `api/app/main.py` reads `APP_ENV`; contract tests | `/docs` 200 locally; `/redoc` 404; LAN IP not reachable on 8000 |
| Port exposure | Web (3000) and API (8000) listen only on 127.0.0.1 | `Get-NetTCPConnection` | LocalAddress 127.0.0.1; LAN connect fails |
| Docker | `db` (Postgres 16), `api`, `web` in Compose; only api and web publish ports, on 127.0.0.1 | Compose v5; api image python 3.12-slim; web image node 24-slim, standalone | all three services healthy |
| Migrations | Alembic set up; baseline revision `0001_baseline` (empty) | `upgrade head`, `downgrade base`, `upgrade head` run in the api container | all succeed |
| Soft 404 fix | Unknown `/requests/<id>` returns HTTP 404 with a not-found page | `web/proxy.ts` checks the mock ID list before streaming (Next.js proxy docs: "Producing a response") | `/requests/nope` → 404; known IDs → 200 |
| Provisional defaults | `web/.nvmrc` = 24; `CLAUDE.md` created | Easy, reversible defaults; marked provisional in docs/decisions.md | files present |
| Tests T1-01, T1-05 (API) | Staging target lists no UAT VPCs; unknown target on validate → 404 | contract tests added | 34 pytest pass |
| Security headers (partial D13) | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy` on all web pages | `web/next.config.ts` `headers()`; CSP intentionally not set yet | headers verified on the running container |
| Auth design (D2) written | Options and proposed roles in docs/design/auth.md | design only; waiting for owner | committed locally (`8e37605`) |
| MCP step 1 (rules) | Request state machine and lease rules, 14 tests | `api/app/domain/request_state.py`, `leases.py` | commit `70079b6`; pytest pass |
| MCP step 3 (endpoint) | `/mcp/` behind bearer token from `SBE_MCP_TOKEN`; fail closed without token; DNS-rebinding allow-list localhost only; one read-only tool `server_status` | `api/app/mcp_server.py`; SDK session manager started in app lifespan | 6 contract tests (T2-04); 54 pytest pass; ruff and mypy strict clean |
| Dynamic catalog (built, provisional defaults) | Catalog from the pinned AWS provider schema (5.100.0, 1526 types). States discovered, enabled, blocked from `api/app/registry/catalog_policy.py`. Catalog API, generic form (preview), Enabled/Discovered/Blocked web pages with search; EC2 and EKS enabled as proof | `scripts/build-provider-snapshot.sh`; `api/app/registry/`; `web/app/catalog/`; decisions.md (provisional section) | 117 pytest pass (catalog unit and API tests); web tests, lint, tsc, build pass; pages checked on localhost; unknown and disabled types return real 404 (proxy check) |
| Stage A portal (dashboard-first, mock) | All 18 portal pages built with mock data and multi-project switching; shared UI components; loading, empty, error and success states; prompt builder kept as a temporary feature | Next.js pages under `web/app/`, shared UI in `web/components/ui`, mock data in `web/lib/mock-data.ts` | 47 browser checks pass (36 routes, interactions, mobile width); lint, tsc, 44 Vitest tests, production build pass. **Not pushed; waiting for owner review** |

## Waiting for owner review (design written, no code)

| Item | Where | What the owner must answer |
|---|---|---|
| D2 login and membership | [docs/design/auth.md](docs/design/auth.md) (includes a plain-language explanation) | (1) Company identity provider? (2) If not, GitHub usernames for each person? (3) Membership list per project and target? (4) Two or more SBE/production approvers? (5) Offboarding rule? |
| Dynamic catalog | [docs/design/dynamic-catalog.md](docs/design/dynamic-catalog.md) | Built with provisional defaults. Owner review: O-4 (extra blocked prefixes) and O-5 (exists-in-AWS check, needs I-2). Others are recorded in decisions.md |
| Cursor data sharing and plan | [docs/design/cursor-data-sharing.md](docs/design/cursor-data-sharing.md) | Current setup is the owner's personal Cursor account, so the company-plan condition is not met. Owner keeps Privacy Mode on. SBE code stays off the AI until the client contract and company approval are confirmed. Model is chosen by the owner inside Cursor, not here. |
| Database best practice | [docs/design/database.md](docs/design/database.md) | Hosting (local only for now, or managed?), audit retention period, who may read audit events |

## Created this round

| Item | Detail |
|---|---|
| Terraform source repo | `bsarkarlabs-stack/sbe-terraform-source` (private, empty). It is the clone source for the platform. The source itself is not imported yet (needs I-1). |

Until D2 is answered: development uses the local-only identity (option D), and nothing is exposed outside localhost.

## Questions for the owner (push flow into `sbe-terraform-source`)

Owner statement: from the UI, Cursor generates the code and it is pushed to the SBE GitHub repo.

| # | Question | Default in the plan |
|---|---|---|
| Q-A | Push to a request branch and open a PR, or push straight to `main`? | **Answered (refined):** request branch only for now, no PR yet, never `main`. Plan, approval and apply come with CI/CD later. |
| Q-B | Who merges the PR: a person, or automatic after a clean plan (UAT only)? | **Answered:** UAT automatic, SBE and production by a person. Set up later with CI/CD. |
| Q-C | The repo is empty. Should the existing SBE Terraform be the first commit (needs the source, I-1)? | Yes, after owner approval; otherwise the platform cannot diff against real code |
| Q-D | Which identity makes the commits: a GitHub App bot, or a token for your user? | GitHub App or fine-grained token held only by the backend, scoped to this repo |

## Pending: small, to decide with owner (easy to change later)

| # | Item | Current default | Why not locked |
|---|---|---|---|
| S1 | Node version pin | `.nvmrc` = 24 (matches Docker) | Owner may prefer another LTS |
| S2 | Automation repository name | none | Owner to name it; creating a repo is outward-facing |
| S3 | M0 inputs: Terraform source location, UAT account and VPC details (read-only), Cursor plan and data-sharing permission | none | Owner has to provide these |

## Deferred: complicated, do later (not started on purpose)

| # | Item | Why deferred | Start when |
|---|---|---|---|
| D1 | Python lock file (`requirements.lock` via pip-tools, or `uv.lock`) | Current exact pins in `api/requirements*.txt` are enough for now; the tool choice affects every build | Before the first deployment outside this laptop |
| D2 | API authentication and project membership on every endpoint (T1-07) | Needs the login method (SSO or other), which the owner has not chosen | Before any endpoint is reachable outside localhost |
| D3 | Database models and first real migration (projects, targets, requests, approvals, audit_events) | Depends on D2 (who owns a request) and on the registry design | After D2 design is agreed in the phase file |
| D4 | Web reads from the API instead of mock data | Depends on D2 and D3 | After D3 |
| D5 | Proxy check for requests becomes a fast API lookup | Only meaningful once D4 exists | After D4 |
| D6 | Cursor MCP server and request queue (M2) | Needs D2, D3 and M0 inputs | After D3 and M0 |
| D7 | Terraform validation pipeline and deny-list (M3) | Needs M2 | After M2 |
| D8 | Conflict check, PR, GitHub plan workflow (M4) | Needs M3 and the automation repo (S2) | After M3 |
| D9 | Approval and apply on UAT (M5) | Needs M4 and owner sign-off for AWS writes | After M4 |
| D10 | Pilots: EC2 stack, security-group change (M6) | Needs M5 | After M5 |
| D11 | Cursor background worker (phase 2) | Cursor billing and plan limits unverified | Later |
| D12 | Cursor VS Code / Cursor extension panel | Browser portal first (owner decision) | Later |
| D13 | Security headers (CSP, frame, referrer) in `next.config.ts` | Only needed before any non-local deployment | Before any deployment outside the laptop |
| D14 | Pinned base image digests for Docker | Tags are pinned; digests need a registry check | Before deployment |
| D15 | Hosting: where the stack runs | Decided for now: Docker Compose on the owner's laptop (db, api, web on 127.0.0.1). Decide later where it lives (managed Postgres, company cloud, or other). | Owner decides later |

## Remaining work that does not need a decision (in order)

| # | Item | Status |
|---|---|---|
| R1 | Browser visual check of every web page (DoD item 5): empty, error and happy states | Not done. Needs a browser check tool; HTML and HTTP checks only so far |
| R2 | Push local commits to GitHub | Done: pushed through `bea2b29` |

Everything else left in phase 02 needs D2 (T1-07, T1-02 through T1-06 for persisted requests), D3 (T1-06), or the owner's inputs. See the deferred list.

## Known limitations (today)

- Everything is mock data. No AWS, Git, GitHub or Cursor connection exists.
- The API has no authentication (D2). It is safe only because it is bound to 127.0.0.1 and holds mock data.
- The database is empty (no tables yet, D3).
- The FastAPI TestClient prints a deprecation warning about httpx. Not blocking.
- Python dependencies are pinned, but not locked (D1).
- The AWS provider schema has a description for only 87 of 10,198 arguments (checked on 5.100.0). The catalog shows "No description in the provider schema." for the rest. Real descriptions would need provider documentation, a later step.
- The catalog pages read the API without login (D2). Local only.

## Current work: MCP server for Cursor (test loop)

Plan: [.claude/tasks/03-queue-mcp.md](.claude/tasks/03-queue-mcp.md), section "Build plan for the test loop".

Done in this round, all in the running api container (127.0.0.1:8000):
- Step 2: store interface and in-memory store (`api/app/store/requests.py`), MOCK demo requests in two projects.
- Step 4: six tools: `server_status`, `list_pending_requests`, `claim_request`, `get_request_configuration`, `submit_code_diff`, `update_request_status`. Rules live in `api/app/services/request_queue.py`.
- Step 5: disposable clone per request (`api/app/services/workspace.py`). Source is a LOCAL MOCK repo built by `scripts/make-mock-source.sh`. No GitHub call.
- Step 6 prep: `.cursor/mcp.json` (token by reference only) and `.cursor/rules/sbe-platform.mdc`.
- End-to-end check with the official MCP client over HTTP: 401 without token, scope refusal, claim creates `work/req-0101`, release removes it, submit reads the change from the clone, nothing is committed, the agent cannot set `Validated`.
- Tests: 100 pytest pass; ruff and mypy strict clean.

Still open for this loop:
- T-2.11 / T2-08: partly done. `SBE_MCP_TOKEN` is set in the Windows user environment (value from `.env`, not printed). A fresh process gets 200 with the token and 401 with a wrong one. Still manual: fully quit and reopen Cursor, open this repo, and confirm the `sbe-infrastructure` server shows its 7 tools (not 401).
- T-2.8: diff view in the web (not built).
- T-2.6: project context, inventory and deployment-result tools (need D3 and I-2). The schema tool (`get_terraform_schema`) is built from the pinned provider snapshot.
- T-2.8 (diff view in the web) waits for D4: the web must read requests from the API before it can show a diff.

## Dynamic catalog (built this round, provisional defaults)

- Provider snapshot 5.100.0 from `scripts/build-provider-snapshot.sh` (public provider metadata only; no AWS account).
- Policy in `api/app/registry/catalog_policy.py`. Enabled: subnet, EC2 (`aws_instance`), EKS (`aws_eks_cluster`). Blocked: IAM, KMS, organizations, STS.
- Web: `/catalog` (enabled, discovered with search, blocked), `/catalog/<type>` (generic form, preview only). Unknown or not enabled types return 404 through the proxy check.
- Not done: family grouping, exists-in-AWS check (O-5), form submission (needs D3).
- Visibility in Cursor: every MCP call adds one line to `work/_activity.log` (time, tool, request id, holder, ok or refused, short detail; never tokens or diffs). Keep that file open in Cursor to watch calls live. Calls rejected by the tool's own schema (for example a state other than Pending or Failed) are not logged yet.
- Tests: 117 pytest pass; web: 26 Vitest tests, lint, tsc, build pass; MCP end to end re-run after the change: pass.

## Next step

1. Owner reviews this file, [docs/design/dynamic-catalog.md](docs/design/dynamic-catalog.md) (O-1 to O-5), and [docs/design/auth.md](docs/design/auth.md).
2. Owner answers the O-points, the D2 questions, and S1, S2, S3 when ready.
3. After review: the dynamic catalog (T-1.12 to T-1.17).
4. After D2 is answered: write the auth step in the phase file (02), then implement the local-only identity (option D) and the T1-07 tests before any database work.

Local commits not yet pushed. Push waits for the owner's word.
