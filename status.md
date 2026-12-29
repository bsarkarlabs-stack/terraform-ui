# Status: SBE AI Terraform Platform

Last updated: 2026-12-29 (Senior Tech Lead, checkpoint consolidation). Stage B accepted by the owner for the local pilot. Stage C and Stage D are NOT accepted (closure in progress). The integrated development checkpoint is pushed to `main` under the owner's authorisation of 29 Dec 2026 (see the Checkpoint section below).
Repo: https://github.com/bsarkarlabs-stack/terraform-ui (private, `main`)
Latest checkpoint: `9629ab2` (`main`, verified 29 Dec 2026). The 29 Dec checkpoint merge described below was a fast-forward from `c14bfa7`, no force. Stage A accepted by the owner.
Current work: Stage C closure (T-C11/T-C12 fix, sbe-e2e acceptance run, QA) and Stage D (D.7 API, D.10 web), in parallel. Plan: [.claude/tasks/02b-stage-b-backend.md](.claude/tasks/02b-stage-b-backend.md). Architecture: section 17 of [SBE_AI_Terraform_Platform_Architecture.md](SBE_AI_Terraform_Platform_Architecture.md).

## Readiness check: agent registration and capacity (29 Dec 2026)

Full record: [docs/reviews/readiness-agent-team-29dec.md](docs/reviews/readiness-agent-team-29dec.md). Branch `int/project` verified at `557fc13`.

- **Verdict: not ready. Full team not launched.**
- Registration: 22 definitions in `.claude/agents/` (21 team members plus `tech-lead`), names match files, all listed in this session. No spawn test run. Owner has not confirmed the reload checkpoint.
- Blockers: 1 GB free RAM at check time on 11.6 GB; six idle test DBs from other sessions running (rule: one stack per machine); progress-auditor watcher PID 8124 not running.
- Not done: no agent spawned, no worktree pruned. Three containers stopped (see below). Nothing committed.
- Test databases: 19:18 stopped (owner approved) with `docker stop`: `def10-decided-dev-db-1`, `sbe-h4-scan-db-1`, `sbe-d7-db-1`. Volumes kept. Host free RAM did not rise (1.3 GB): the WSL VM grew to 1.46 GB and absorbed the saving. Kept running: `sbe-tl-int-db-1`, `qa-sd-reverify-db-1`. `sbe-tl-d7-db-1` belongs to another session and is not touched.
- Worktrees: 139 inventoried in one read-only pass. 63 merged, clean and folder-present (cleanup candidates pending approval); 2 stale registrations with unmerged unique commits; 3 with uncommitted changes. No pruning.
- Auditor: watcher stopped after the 17:53:47 cycle; cycle time now far above four minutes. Owner direction: keep WSL Ubuntu git. A Windows-git variant was tried and reverted (not kept). A WSL pass from the main checkout is still running, its timing pending. Not restarted: a four-minute cadence is not reachable on WSL at 139 worktrees; owner to choose the cadence or the scope.
- Reload checkpoint: not recorded by the owner. Not satisfied.

## 29 Dec 2026 PM checkpoint

Recorded by the Tech Lead on `lead/roster-decisions-29dec` (from `int/project`). Local only: nothing is pushed, merged
into `int/project` or `main`, or deployed by this checkpoint. Existing history below is kept unchanged.

### Agent roster (definitions under `.claude/agents/`)

- `senior-developer-01` to `senior-developer-05`: implementation review, fixes and assigned stage ownership. Each owns
  only the files listed in its assignment, uses the branch prefix `agent/senior-0N/<topic>`, and never merges or pushes.
- `phase-team-lead`: plans one phase at a time (C/D closure, E, F, G/H, I/J), assigns tasks, reviews and integrates into
  its phase branch `int/<phase>` only. It does not change shared files.
- `infrastructure-platform-architect`: architecture, security and cross-stage dependencies. Read-only for code. Writes a
  review-note file only when the Tech Lead assigns one path.
- `enterprise-platform-benchmark-analyst`: benchmark against HCP Terraform, Spacelift and enterprise workflows. Read-only
  for the repository. Its outputs are review notes.
- Shared files belong to the Tech Lead only: `status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/*`, migrations,
  `requirements*.txt`, `package.json` and `.claude/agents/*`.

### Migrations

- Adopted: `0006b` as the single migration chain (commit `5023b93` on `lead/migration-chain-0006b`).
- The gap migrations `0004d` to `0004i` are byte-identical to `gap/backend-followup`.
- Verified offline: one Alembic head, `0006_stage_e_cursor`.
- Verified on PostgreSQL 16: upgrade from `0004c` to head, downgrade to `0004c`, upgrade again.
- Superseded and kept, not deleted: `agent/dev-02/e-sessions-lease` (`0005_stage_e`) and `agent/dev-02/e-migration-0006`
  (`0006_stage_e_cursor`).

### Stage F branches

- Base: `stage-f/f1-static-checks-base` (commits `9ffb101`, `25d4eb2`, `caf65ec`, `4f5c684`, rebased onto `int/project`).
  F1 is the approved base.
- F8 and F9 are stacked on F1.
- `stage-f/static-checks` (`9ffb101`) is contained in F1 and is retired. It is kept, not deleted.
- Rebased onto `int/project` as `stage-f/f2-rebased`, `stage-f/f6-rebased`, `stage-f/f7-rebased`, `stage-f/f10-rebased` and
  `stage-f/f11-rebased`.
- Unit tests pass in each: 100 (F1, F8 and F9, with 2 symlink tests skipped), then 28, 33, 57, 47 and 43 for F2, F6, F7,
  F10 and F11 in that order.
- Lint and type checks are running now. No result is recorded here yet.

### Stage D web

- 8 of 9 commits on `dev01/stage-d10-web` are already integrated.
- The D.10-1 content is in `int/project` as `f4f03af`.
- The replacement commit `40cbc6b` was not cherry-picked. It conflicts with `f4f03af` and duplicates it.
- Web gates on the canonical D.10 branch `senior/d10-consolidate` (verified: merged at 9629ab2) are running. The leader will record their results. No result is claimed here. (The name `stage-d10-rebased` in the 29 Dec text does not exist as a branch; `stage-d/d10-web-rebased` does, and is merged.)

### Monitoring

- One watcher only: the pre-existing process PID 8124 (`audit.py watch --every 120`). The leader's own duplicate watcher
  was stopped.
- The last cycle in `cycles.log` took 2771 s. A two-minute cadence is not claimed. The cycle durations stay in the log, and
  the cadence is claimed only when the log shows it.

### Preview

- Status: pending. The local preview has not been rebuilt from `int/project`.
- Preview commit SHA: (empty until the rebuild)

### Owner decisions still open (from the benchmark report)

1. Production identity provider and SSO: before stages I, G and H.
2. Policy-as-code engine (OPA or Sentinel) and its level (advisory or mandatory): stage G.
3. Scheduled drift detection in UAT: stage G.
4. State backend: stage G.
5. Runner model for the UAT apply: stage H.
6. Audit retention period and read-only audit export: stage B or I.

None of these is decided. Each stays open until the owner records a decision in `docs/decisions.md`.

### Deadline and estimates

- No fixed deadline.
- Stage estimates: not yet estimated. The leader will fill them in.

## Checkpoint (29 Dec 2026): integrated development checkpoint on `main`

Pushed under the owner's authorisation of 29 Dec 2026, as a fast-forward of `origin/main` from `c14bfa7`. No force
push. The checkpoint is the merge that adds this section; its SHA is in the owner report.

**Verified on the code head `4a4f07b` (the closure head). This checkpoint adds only docs on top of it.**
- API on PostgreSQL, full suite: 630 passed, 13 skipped, 0 failed, exit 0 (run `b5203et04`). The 13 skips are 10 E2E
  tests that need the stack and 3 host-only contract tests.
- Web unit tests: 21 files, 191 tests passed. Type-check and lint pass. The production build was not run on this head.
- Alembic: one head, `0004d`.
- Secret scan of the full diff against `origin/main`: no secret-shaped text. No `.env`, state, plan or `tfvars` file is
  tracked.

**Included**
- Stage A dashboard. Stage B backend (accepted for the local pilot).
- Stage C and D closure fixes merged into the closure branch: target-level SSE authorisation; stream role revocation;
  H4 scan-before-store and secret-file handling; DEF-07 styled 404; DEF-R1 refusal copy; the DEF-10 verified-identity
  gate; backend-authoritative modify identity.
- D.3 persistence, and the D.5, D.6, D.7, D.8, D.11 and D.12 branches merged (see `git log`). The D.7 QA verdict is open.
- Team structure, merge model and role skills (`continuous-integration`, `phase-team-lead`, `reliability-triage`,
  `platform-gap-review`). The `.terraform.lock.hcl` rule: F.1 refuses lock-file changes; F.7 requires one per root stack
  (owner decision, 29 Dec 2026).

**Not accepted (pending)**
- Stage C: not accepted. The last desktop browser run (single worker, on `4a4f07b`) gave 30 passed and 20 failed. The
  failing groups are: T-C10 (S-1), T-C17 (S-2), T-C4 and T-C5 (S-3), T-C7 (S-4), T-C8 and T-C9 identity runs (S-5), and
  T-D10-01 to 03 (S-6). The S-1 to S-4 and S-6 fixes are on their own branches and are not in this checkpoint. This
  run has not been repeated on the checkpoint head.
- Stage D: not accepted. No final QA verdict is recorded (QA-01 and QA-02 open). T-D10-01 to 03 are not verified.
- Owner acceptance of Stage C and Stage D (S-8): pending.

**Excluded (on branches, not integrated)** — rebuilt 29 Dec 2026 with `git merge-base --is-ancestor <branch> 9629ab2`
(the checkpoint named above). The earlier list (all Stage E, Stage F, GAP backend, H2, H5 and the Stage K wizard) is
out of date: those branches are now ancestors of 9629ab2 and are not listed here.
- `stage-k/k2-onboarding-wizard` (K-2 wizard, head `edde27b`): not merged. `stage-k/onboarding-wizard` (`444a3a5`) is merged.
  (The name `stage-k/k2` in the 29 Dec text does not exist; the branch is `stage-k/k2-onboarding-wizard`.)
- `gap/web-followup` (`acd1a16`): not merged. Its working lines `agent/dev-01/gap-web` (`0974405`) and
  `dev-01/gap-web-followup` (`d536ee8`) are also not merged.
- `dev01/stage-d10-web` (`07fc2cb`): not merged. Its D.10 commits were re-applied on `senior/d10-consolidate`
  (merged) under different SHAs (for example `7a11092` for `07fc2cb`); the content was not compared line by line.
- `stage-f/f7-rebased` (`71a8f42`, F7 strict-mypy fix): not merged.
- `dev02/stage-e-schema-sync` (`376a529`): not merged.
- `dev01/stage-e-frontend` (`769b3b1`) and `agent/dev-01/stage-e-frontend-fix` (`233a076`): not merged at 9629ab2.
  Both are ancestors of origin/main f87dc45, which moved past the checkpoint after this check.
- Reason for each: unverified, or waiting for review and the migration chain (`.claude/tasks/TEAMS.md`, sections 6 and 7).

**Known limitations**
- The API runs on one worker. Multi-process concurrency is Stage I (SI-1).
- No real Cursor, AWS, GitHub or Terraform action is enabled. The HashiCorp MCP is not configured (Stage E).
- The secrets and credentials design is a proposal only. Nothing is implemented.
- H3 (MCP lease-token exposure) is open. The rest of the architecture-gap backlog is in `INFRASTRUCTURE_GAP_TASKS.md`.
- The progress monitor's summary and alerts have been stale since 16:31 on 29 Dec. This is a monitoring issue, not a product issue.

**Next**
1. Stabilization S-1 to S-4 and S-6 merged into `tl/d10-base-merge` (merged at 9629ab2; `int/stabilization` does not exist), then a browser run on the new head, then QA.
2. Stage E migration chain: done on main (`0005_stage_e_cursor`, `0006_stage_e_cursor` is the head; `agent/dev-02/e-migration-0006` is merged). Stage F migration name: see decisions.md (owner note).
3. Owner decisions in `.claude/tasks/TEAMS.md`, section 8.

## How this file is used

1. A change to scope, decisions or test results is written in the matching `.md` first (PLAN_REVIEW.md, `docs/decisions.md`, or the phase file in `.claude/tasks/`).
2. This file is then updated to reflect it.
3. The owner reviews this file.
4. Only after review does new code or infrastructure work continue.

Read order for a new session: [CLAUDE.md](CLAUDE.md).
Phase details and test IDs: [.claude/tasks/README.md](.claude/tasks/README.md)
Decisions (owner, and provisional ones marked as such): [docs/decisions.md](docs/decisions.md)
Plan: [PLAN_REVIEW.md](PLAN_REVIEW.md)

## Owner decisions 29 Dec 2026 (round 2) and checkpoint

- **Merged into int/project:** migration chain 0006b (`6a67d56`), roster and status (`82a752c`), consolidated expert backlog
  (`3ddee23`), progress auditor policy (`57ac30b`), owner decisions and Stage K stub (this round).
- **Owner decisions 8 to 18** are in [docs/decisions.md](docs/decisions.md). They cover the four-minute auditor, the
  checkpoint push (authorised, not acceptance), parallel development, expert reviews at milestones, five transient retries,
  HashiCorp image approval, Stage K approval, the estimate-based deadline, the architect and benchmark recommendations,
  and the lease-token gate.
- **HashiCorp Terraform MCP:** `hashicorp/terraform-mcp-server:1.2.0`, digest
  `sha256:bd095e2b442a2cb61255fe4db52f9e824f35d307a2044784c95d37a93f18d324`, verified 29 Dec 2026 (registry toolset only,
  nine tools, no operation tools). The verified digest is not yet written to `docker-compose.hashicorp-mcp.yml` line 17, which
  still has the placeholder `PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP`. `.cursor/mcp.json` is not wired; that is Stage E21.
- **Stage K:** approved for self-service onboarding and configuration. Plan stub in
  [docs/planning/02k-stage-k-onboarding.md](docs/planning/02k-stage-k-onboarding.md). Task list pending from the Stage K Phase Lead.
- **Progress auditor:** the scheduled job `9f2ce73a` (four-minute review) was deleted at handover; it was session-only and no
  job remains. No timed review runs now. Restart only on owner instruction. No alerts are generated. The audit watcher is stopped.
- **Preview:** rebuilt from `int/project` `6a67d56`. Database at `0006_stage_e_cursor`. API `/health` 200 on 127.0.0.1:8000,
  web 200 on 127.0.0.1:3000.
- **Stage F (QA, read-only):** domain pieces exist on six branches; blockers remain for the validator runner, advisory lock
  and retry interval (F.10), GitHub pusher (F.11), same-stack check and commit path (F.3, F.4), events and restart (F.12,
  F.13). Stage F is not accepted.
- **Stage C and D:** acceptance open. Stage C needs saved-log reruns, the 10 skipped end-to-end tests, two visual defects and a
  QA verdict. Stage D needs its testing summary and QA verdict.
- **Open:** the validation retry limit (F10-2) and the Phase Lead estimates. The deadline is not set until the estimates arrive.

## Owner decisions round 3 (29 Dec 2026)

- Stage E development may proceed before Stage C acceptance (decisions.md item 19).
- Canonical D.10 branch: `senior/d10-consolidate`, already on `int/project` (item 20).
- Senior-03, Senior-04 and available developers reassigned to independent pending tasks (item 21).
- T-C13 visual defects: already fixed on `int/project` (developer-01 check, 29 Dec). Review `59f1dc6` is superseded;
  QA to re-capture on the current head.
- Assignments in progress: Stage D testing summary (`stage-d/d11-summary`, senior-03); Stage I H2 account check rebase
  (`stage-i/h2-account-check`, senior-04); Stage I SI-8.2 digest pins (`stage-i/si82-digest-pins`, developer-01).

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
| Stage A portal (dashboard-first, mock) | All 23 portal pages (23 `page.tsx` files under `web/app`; the earlier count of 18 was wrong) built with mock data and multi-project switching; shared UI components; loading, empty, error and success states; prompt builder kept as a temporary feature | Next.js pages under `web/app/`, shared UI in `web/components/ui`, mock data in `web/lib/mock-data.ts` | 52 browser checks pass (36 routes, interactions, mobile width); axe 0 violations on 23 routes at 2 widths; lint, tsc, 49 Vitest tests, production build pass. **Pushed in `cd00e4a`; owner accepted Stage A.** |
| Stage B.0 documentation | Architecture section 17 (7 owner requirements, diagram, design), decisions.md Stage B section, phase file 02b, README index | Markdown only; no code changed | Read the files in the repo |
| D3 Database models and migrations | Done. 26 tables created by migrations `0001` to `0006` (count of distinct `create_table` names; not 27 as the 29 Dec text said). PostgreSQL 16 is the store; `PostgresRequestStore` is the default when a database is configured | `api/migrations/versions/`; `api/app/store/postgres_requests.py`; `api/app/config.py` (`store` defaults to `postgres`) | Migration tests on PostgreSQL (B.1, D.5, E stages) |
| D4 Web reads from the API | Done. 26 web files import the server-side client in `web/lib/api/*` (`client.ts`, `projects.ts`, `requests.ts`, `inventory.ts`, `references.ts`, `subnets.ts`, `audit-and-connections.ts`) | `web/lib/api/`; Stage C closure work | Web unit tests (C.1) |
| D6 Cursor MCP server and request queue | Done. `/mcp/` server with the request queue, claim, lease, submit and inventory tools; rules in `api/app/services/request_queue.py`. Real Cursor test is still Stage E | `api/app/mcp_server.py` | Simulated MCP tests (B.5); MCP end-to-end checks |
| D14 Pinned base image digests | Done for the app images and the database image: `api/Dockerfile` (python 3.12-slim), `web/Dockerfile` (node 24-slim), `docker-compose.yml` (postgres 16-alpine). The HashiCorp MCP digest is not yet in its compose file (see decisions.md item 13) | `api/Dockerfile`, `web/Dockerfile`, `docker-compose.yml` | Digest lines present on main |

## Waiting for owner review (design written, no code)

| Item | Where | What the owner must answer |
|---|---|---|
| D2 login and membership | [docs/design/auth.md](docs/design/auth.md) (includes a plain-language explanation) | (1) Company identity provider? (2) If not, GitHub usernames for each person? (3) Membership list per project and target? (4) Two or more SBE/production approvers? (5) Offboarding rule? |
| Dynamic catalog | [docs/design/dynamic-catalog.md](docs/design/dynamic-catalog.md) | Built with provisional defaults. Owner review: O-4 (extra blocked prefixes) and O-5 (exists-in-AWS check, needs I-2). Others are recorded in decisions.md |
| Cursor data sharing and plan | [docs/design/cursor-data-sharing.md](docs/design/cursor-data-sharing.md) | Current setup is the owner's personal Cursor account, so the company-plan condition is not met. Owner keeps Privacy Mode on. SBE code stays off the AI until the client contract and company approval are confirmed. Model is chosen by the owner inside Cursor, not here. |
| Database best practice | [docs/design/database.md](docs/design/database.md) | Hosting (local only for now, or managed?), audit retention period, who may read audit events |
| Architecture-gap tasks GAP-1 to GAP-6 (29 Dec 2026, planned, follow-up branches) | [.claude/tasks/02h-architecture-gap-tasks.md](.claude/tasks/02h-architecture-gap-tasks.md) | Architect's findings are recorded from the review, not from a saved document: confirm the list and wording before any merge. Held items (account identity verify, read role, import eligibility vs S4) need owner decisions. |
| Centralized secrets and credentials (29 Dec 2026, proposed, no code) | [docs/design/secrets-and-credentials.md](docs/design/secrets-and-credentials.md) and [PLAN_REVIEW.md](PLAN_REVIEW.md) section 8A | (1) Where the expected AWS account ID is kept (not in rows). (2) Is a static access key allowed, and for which environments? (3) Enterprise secret store: AWS Secrets Manager or company vault? (4) Read role: AssumeRole with external ID? (5) GitHub App or fine-grained token? (6) Two-person rule for production credential changes? (7) Pilot value entry: provider file only until Stage I? Tasks are in phases D.1, E.24, F, G, H and I; acceptance tests SEC-T01 to SEC-T12. |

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
| S4 | DECIDED 29 Dec 2026 (owner): source identity is separate from deployment verification. No mandatory tags, no Terraform state read in Stage D. A verified Git-defined resource is eligible for configuration-only modify whatever its deployment status (`unknown` or `not_verified`). Recorded in docs/decisions.md item 8 and architecture section 17.15 | Owner | Implementation in progress (D.3, D.7, D.10, D.12) |

## Deferred: complicated, do later (not started on purpose)

| # | Item | Why deferred | Start when |
|---|---|---|---|
| D1 | Python lock file (`requirements.lock` via pip-tools, or `uv.lock`) | Current exact pins in `api/requirements*.txt` are enough for now; the tool choice affects every build | Before the first deployment outside this laptop |
| D2 | API authentication and project membership on every endpoint (T1-07) | Needs the login method (SSO or other), which the owner has not chosen | Before any endpoint is reachable outside localhost |
| D5 | Proxy check for requests becomes a fast API lookup | Only meaningful once D4 exists | After D4 |
| D7 | Terraform validation pipeline and deny-list (M3) | Needs M2 | After M2 |
| D8 | Conflict check, PR, GitHub plan workflow (M4) | Needs M3 and the automation repo (S2) | After M3 |
| D9 | Approval and apply on UAT (M5) | Needs M4 and owner sign-off for AWS writes | After M4 |
| D10 | Pilots: EC2 stack, security-group change (M6) | Needs M5 | After M5 |
| D11 | Cursor background worker (phase 2) | Cursor billing and plan limits unverified | Later |
| D12 | Cursor VS Code / Cursor extension panel | Browser portal first (owner decision) | Later |
| D13 | Security headers (CSP, frame, referrer) in `next.config.ts` | Only needed before any non-local deployment | Before any deployment outside the laptop |
| D15 | Hosting: where the stack runs | Decided for now: Docker Compose on the owner's laptop (db, api, web on 127.0.0.1). Decide later where it lives (managed Postgres, company cloud, or other). | Owner decides later |
| D16 | **Stage I, mandatory:** multi-process concurrency. The API runs one worker (`--workers 1`, `api/Dockerfile`). Clone folder removal and claim are not safe across several API processes; the store's compare-and-set protects state only. Fix: store-owned fencing for the clone, or a per-request database advisory lock, plus a two-process test. See `docs/decisions.md` (29 Dec 2026) | Needs the single-process pilot to be proven first; touches the claim and sweep paths | Before any multi-instance or production use. Stage I may not close without it |

## Remaining work that does not need a decision (in order)

| # | Item | Status |
|---|---|---|
| R1 | Browser visual check of every web page (DoD item 5): empty, error and happy states | Not done. Needs a browser check tool; HTML and HTTP checks only so far |
| R2 | Push local commits to GitHub | Done: pushed through `bea2b29` |

Everything else left in phase 02 needs D2 (T1-07, T1-02 through T1-06 for persisted requests), D3 (T1-06), or the owner's inputs. See the deferred list.

## Known limitations (today)

- Requests, projects, connections and inventory are read from PostgreSQL through the API (Stages B to D). No live AWS read is connected (the role resolver is `NotConfiguredRoleResolver`, `api/app/integrations/aws_discovery.py`), and no GitHub call exists. Cursor runs only as a simulated client until Stage E real tests.
- Login is the local test identity only (`local_test`, B.2; fails closed outside `APP_ENV=local`). Production login (OIDC) is reserved and returns 503, and D2 is still open. The API is bound to 127.0.0.1.
- The database holds 26 tables from migrations `0001` to `0006` (see the Done table). The database image is pinned by digest in `docker-compose.yml`.
- The FastAPI TestClient prints a deprecation warning about httpx. Not blocking.
- Python dependencies are pinned, but not locked (D1).
- The AWS provider schema has a description for only 87 of 10,198 arguments (checked on 5.100.0). The catalog shows "No description in the provider schema." for the rest. Real descriptions would need provider documentation, a later step.
- The catalog pages read the API without login (D2). Local only.

## Stage B: backend foundation (in progress)

Plan: [.claude/tasks/02b-stage-b-backend.md](.claude/tasks/02b-stage-b-backend.md). Owner rule: no push until the Stage B review is complete.

| Sub-stage | Status | What is true now | Test result |
|---|---|---|---|
| B.0 Documentation | Done | Architecture section 17, decisions.md, phase file 02b written | Not applicable (docs) |
| B.1 Database | Done (local verification; not pushed) | Migration `0002_stage_b_schema` (19 tables, composite FKs, CHECKs, partial unique indexes, append-only triggers, runtime grants for `sbe_app`). Demo seed `app/seed.py` (local only, idempotent). Tests on PostgreSQL 16: T-B1-01 cross-project FK, T-B1-02 idempotency and open-input uniqueness, T-B1-03 append-only (owner blocked by trigger, runtime role by privilege), T-B1-04 runtime role has no DDL or DELETE, T-B1-05 migration round-trip, T-B1-06 CHECK constraints, plus one-open-job, one-active-attempt, one-active-lease and unique-epoch tests, seed idempotency. Full API suite 126 pytest passed; ruff clean; mypy strict clean. Stack rebuilt: migrate exit 0, api healthy | Done |
| Stage C plan | Done (plan only, with owner additions A1 to A10) | [.claude/tasks/02c-stage-c-frontend-integration.md](.claude/tasks/02c-stage-c-frontend-integration.md): page-by-page target, tasks C.0 to C.10, tests T-C1 to T-C18, owner additions, dependencies, stop rules | Not started; starts after Stage B acceptance |
| Roadmap (owner, 28 Dec) | Done | Architecture section 17.13: stages B, C, D (AWS discovery and inventory), F (validation and local branch), G and H later with owner approval. Security hardening runs through all stages | Documentation |
| Stage D plan | Done (documentation only) | [.claude/tasks/02d-stage-d-aws-discovery-inventory.md](.claude/tasks/02d-stage-d-aws-discovery-inventory.md): read-only Boto3 discovery, Terraform source discovery, unified inventory and reconciliation, selectors, modify from existing resources, background sync and SSE, MCP tools | In progress, parallel with Stage C closure (owner, 29 Dec). D.1 to D.6, D.8 and D.9 merged to local `main`; D.7 and D.10 active; D.11 testing summary not started. Stage D acceptance waits for Stage C acceptance |
| Stage E plan | Done (documentation only, owner corrections 1 to 9 added) | [.claude/tasks/02e-stage-e-cursor-integration.md](.claude/tasks/02e-stage-e-cursor-integration.md): tasks E.0 to E.21 with tests T-E1 to T-E21. E.21 adds the official HashiCorp Terraform MCP as a second server (self-hosted Docker, public registry tools only, HCP Terraform off, no provider or module version changes). Covers enrollment and revocation, workspace path mapping and base commit, sanitized single-commit workspace, no per-diff owner approval, `renew_lease` with fencing, structured validation feedback (stub), history preservation, subnet, EC2 and security-group scenarios, execution status. Migration `0005_stage_e_cursor` (renumbered from `0004`; see decisions.md, 29 Dec). Real Cursor tests stay pending for owner setup | Not started; starts after Stage D acceptance |
| Stage F plan | Done (documentation only) | [.claude/tasks/02f-stage-f-validation-and-local-branch.md](.claude/tasks/02f-stage-f-validation-and-local-branch.md): tasks F.1 to F.13 with test IDs T-F1 to T-F13 (static checks, context detection, trusted sources and lock, tflint plus one IaC scanner against the baseline, environment config without secrets, structured MCP errors, retry limits, advisory-lock concurrency, base verification, idempotent branch, SSE progress, restart recovery, isolated validator). Complete acceptance requires Stage E real Cursor tests. Plan, approval and apply stay in Stage G. Flow follows the owner diagram ([docs/design/stage-f-flow.png](docs/design/stage-f-flow.png), architecture 17.14) | Not started; F.1 to F.4 may start after Stage E simulated tests pass |
| Roadmap A to J | Done (documentation only) | [SBE_AI_Terraform_Platform_Architecture.md](SBE_AI_Terraform_Platform_Architecture.md) section 17.13: full sequence A → B → C → D → E → F → G → H → J, gate I before real AWS or GitHub use; acceptance rule "built, awaiting real test" for connection-dependent work | Owner review |
| B.2 Auth and RBAC | Done (local test identity) | `local_test` identity from the DB, fails closed outside APP_ENV=local, never from headers. Project roles (read, create_request, read_audit, manage_project). Target-level RBAC enforced: admins always; open targets follow the project role; restricted targets need a `target_memberships` row. Hidden targets return 404 in lists and details; denied creates return 403 and are audited (the denial commits before the 403). Agents cannot use restricted targets. Production identity provider (OIDC) reserved, returns 503 | pytest T-B2-01..15 pass on PostgreSQL |
| B.3 Backend APIs | Partial | Persistent: projects list and detail, targets, requests (create with idempotency, list, detail with history), agents with heartbeat freshness, connections (references only), audit read. Integration interfaces (AWS inventory, plan review, approval, workflow dispatch) exist as NotConfigured adapters. Missing: project create and settings (planned in Stage C) | pytest T-B3-01..08 pass |
| B.4 MCP storage | Done | `PostgresRequestStore` is the default when a database is configured (in-memory only without one). Compare-and-set on state version, atomic claim with one winner, lease digest only, job, attempt, code revisions, history. The 7 existing MCP tools run on it. Verified end-to-end through the live `/mcp/` endpoint (claim, configuration, release, submit, refused `Validated`) | pytest T-B4-01..06 pass; MCP end-to-end script pass |
| B.5 Bidirectional flow | Done (simulated MCP client; real Cursor is Stage E) | Dashboard origin: API create, then claim via MCP. Cursor origin: `create_request_from_cursor` (project scope, holder and idempotency checks, restricted targets refused). New tools: `heartbeat`, `report_progress` (lease proof required, secrets rejected, 200 characters max), `get_project_context`. Background-executor interface exists as NotConfigured; only `manual_ide` mode is used. The platform never starts the Cursor agent itself | T-B5-01..09 pass |
| B.6 Reliability | Done (simulated restart and expiry; no real Cursor) | Background lease sweep every `SBE_SWEEP_SECONDS`, with a first pass at startup. Expired claims go back to Pending (or FAILED at the retry limit, `SBE_MAX_ATTEMPTS`, default 3). Heartbeat timeout (`SBE_HEARTBEAT_TIMEOUT_SECONDS`, default 120) marks the session lost but keeps the claim until lease expiry. Orphan clone folders without a live claim are removed by the sweep. Restart keeps the claim, and submit still works afterwards. Heartbeat does not extend the lease (renewal is Stage E.16). Concurrent sweepers: the state is written before the clone is removed, and a sweeper that loses the compare-and-set skips the request (no crash, no deleted clone). Limitation: the lock that serializes claim, submit, status and sweep is per process; across several API processes the store's compare-and-set and lease fencing decide, and the clone removal can still race a claim in another process. The pilot runs one API process | T-B4-02, T-B4-05, T-B6-04..11 pass |
| B.7 Live sync (SSE) | Backend done; web not connected | `GET /api/v1/projects/{slug}/events/stream`: project-scoped (member read permission), replay after `Last-Event-ID` from the persistent `platform_events` table, keep-alive comments, bad cursor 400. Events written today: created, claimed, attempt started, released, lease expired, diff submitted. Progress and retry events come with B.5 and B.6. The web proxy and dashboard update are Stage C | T-B7-01..04 pass; live curl check returned 200 `text/event-stream` |
| B.8 Security and audit | Done for Stage B scope | `audit_events` is append-only (trigger, runtime role has no UPDATE or DELETE). Audit rows are written in the same transaction as the state change for claim, lease expiry, release, fail, submit (new revision) and request create, plus denials and refused MCP calls. A test forces the audit insert to fail and checks that the state change rolls back (T-B8-03). Payloads are allowlisted. Secrets are rejected at input and never stored (lease digest only) | T-B1-03, T-B2-05, T-B2-09, T-B3-06, T-B8-01..03, T-B5 refusals pass |
| B.9 Testing on PostgreSQL | Done (owner accepted Stage B for the local pilot) | Full suite runs in the Compose `tests` container against PostgreSQL 16 as the runtime role: 188 passed, with ruff format and lint clean and mypy strict clean (46 files). Covered: project and target isolation, concurrent claim with one winner, lease expiry, stale and superseded tokens, retries, restart recovery, SSE replay. Live SSE reconnect is tested over a real uvicorn server (T-B7-05: missed events once after reconnect, then live push without refresh). Sweep concurrency is tested with two sweepers on PostgreSQL (T-B6-10, T-B6-11). Demo-seed and persistent-mode safeguards are tested (test_seed, test_store_mode). Real Cursor tests stay in Stage E | 188 passed |

**Stage C (closure in progress, not pushed). Implementation is complete; the table below is partly out of date and is refreshed at closure.**

Closure state at 29 Dec, 03:41 onward:
- Merged: bug fixes BUG-1 to BUG-3 and LEASE-1 (`68ad890`), lease follow-up and memory-store parity (`a1cf52f`), permanent mobile project (`87d4913`).
- Fresh browser run on the `sbe-platform` stack (pages and flow specs, desktop and mobile): 28 passed, 1 failed. The failure is real: `/catalog` scrolls sideways at 390 px (T-C11/T-C12). Developer-01 is fixing it.
- Acceptance specs (T-C4, T-C5, T-C7, T-C8, T-C9) were run on `sbe-platform` by mistake. They need the `sbe-e2e` stack. Those 14 results are obsolete and do not count.
- Still open: the 10 skipped e2e tests on `sbe-e2e`, the final regression on `20359a1` (running), the QA verification, and the Stage C closure record.
- The 2 host contract tests passed earlier (2 of 2).


| Sub-stage | Status | What is done | Tests / evidence |
|---|---|---|---|
| C.0 Contracts | Done (C0-1); C0-2 types done, contract test not yet; C0-3 not needed yet | [docs/design/api-contract.md](docs/design/api-contract.md): every endpoint the web uses, existing and missing, with status codes. Decision: keep FastAPI `{detail}` error shape, web never shows it (plan had `{error, message}`; recorded as provisional) | Doc review |
| C.1 Server data layer | Done | `web/lib/api/client.ts` (server-only, timeout, no-store, status to state mapping, raw API text never returned, path segments encoded), `types.ts` (hand-written), `projects.ts`, `requests.ts`, `audit-and-connections.ts`. No page imports them yet | 15 Vitest tests in `client.test.ts`; lint and tsc clean |
| C.2 Projects | Done on merged main (owner decisions received 29 Dec) | C2-1 and C2-2 use `listProjects` and `getProject` (next). C2-3 create project and C2-4 settings save: settings needs `PATCH` (to add), create needs an owner decision | Stop point, see below |
| C.3 to C.10 | Implementation complete on merged main (developer-01). Closure open, see the list above | Connections, requests, diffs, SSE, audit, RBAC and the mobile project. Row-level detail to be refreshed at closure | Targeted acceptance passed on the rebuilt stack; full closure run pending |

**Stop points (answered by the owner on 29 Dec; see decisions.md and the approved RBAC rules):**
1. Who may create projects (C2-3). Proposed default: admin role only, in the local test phase.
2. Who may add members and what roles they can give (C7-2). Proposed default: admin only, roles from the fixed list, no self-add.

**Limitations today:** the dashboard does not yet read the API or the SSE stream (Stage C). Heartbeat does not extend a lease, so long runs need Stage E.16 renewal. Real Cursor connection is not configured (Stage E). The Terraform MCP (HashiCorp) is planned in Stage E.21 and not set up yet. Demo seed: `req-0101` was claimed and submitted during an earlier MCP check, so it shows CodeReady. `req-0202` and `req-0303` are still Pending. `req-0303` is the security-group demo for the Cursor test.

**Blockers:** none for the remaining local work. Production login, company identity provider and real Cursor setup stay with the owner (see docs/decisions.md). The owner review of Stage B happens before any push.

**Stage D (in progress, parallel with Stage C closure, not pushed):**

| Task | Status | Checkpoint | Evidence |
|---|---|---|---|
| D.1 AWS discovery config | Merged | `66506da` | Host gates pass |
| D.2 AWS discovery (explicit allowlist of EC2 and IAM operations) | Merged | `66506da` | 210 unit tests at merge; sensitive reads refused |
| D.3 Terraform source discovery (python-hcl2 8.3.0, lark 1.3.1) | Merged | `172bd88` | Unit tests |
| D.4 Reconciliation (three status fields, verified identity) | Merged | `af33860` | 31 reconcile tests in the regression |
| D.5 Inventory API (migration `0004_discovery`) | Merged | `b390256` | 375 passed at this merge |
| D.6 Dynamic selectors | Merged | `80d738f` | Route checks membership and target visibility |
| D.8 Background sync and SSE event type (migration `0004a`) | Merged | `c679cf3`; wiring `20359a1` | 391 passed on developer-02's PostgreSQL run |
| D.9 MCP `get_aws_inventory` and `get_project_context` | Merged | `c679cf3` | 397 passed on developer-02's PostgreSQL run |
| D.7 Modify from inventory (API only) | Committed, awaiting review. Branch `agent/dev-02/d7-modify` rebased onto `05d22e5`. Commits `9b5b5ce` (migration `0004b`, request_inventory_refs), `3eb9adf` (service), `6b1e91f` (create route takes `existing_item_id`). Decision open for owner: whether a modify request must always carry an item (D7-1 literal) or may stay a typed, unverified reference (current) | | Host: 232 unit tests, ruff, mypy pass (Windows DLL block skips one file). PostgreSQL T-D7 run in progress |
| D.10 Stage D web (selectors, status, live refresh) | Committed, awaiting review, except D10-3 submit. Branch `dev01/stage-d10-web`: D10-1 `40cbc6b`, D10-3 `eb42c72`, catalog fix `b7c83d6` (T-C11/T-C12), event list `6b80b9b`, D10-2 run button `6fe9584`, D10-4 live refresh `19df9b2`. D10-3 submit waits for the D.7 merge | | Web: 89 unit tests, type-check and lint pass. Browser checks pending |
| D.11 Testing summary | Not started | | |

**Process exception (29 Dec):** the two developer subagents could not reach their existing worktrees, because each one runs in its own isolated worktree. They were relaunched as general-purpose agents with the developer rules in their prompts (ownership list, local commits only, no push or merge, no stash). The exception covers this relaunch only. Earlier 09:40 runs in the same worktrees, if any, were checked against git state before the relaunch: no duplicate commits.

Full PostgreSQL regression on `20359a1`: **402 passed, 12 skipped** (330.9 s, 29 Dec). Earlier merged state `af33860`: 362 passed, 8 skipped. `b390256`: 375 passed, 12 skipped.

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

The checkpoint is pushed under the owner's authorisation (see the Checkpoint section). Stage C and D acceptance is still pending.

## Owner direction (29 Dec 2026): what changed and what is pending

- **Decisions recorded:** [docs/decisions.md](docs/decisions.md), section "Owner decisions ... 29 Dec 2026". HashiCorp Terraform MCP is adopted (pin not yet verified; candidate v1.x, to be verified at Stage E setup). Session credentials stay out of model-visible content. Coding attempts default to 3. Terraform import is added in Stages D, E, F, G and H.
- **Modify rules (D.7):** the branch agent/dev-02/d7-modify (head 6b1e91f) was reworked to the new rules and is on the tl head as 710a167 (per QA-02). The rest of this line is stale. Its PostgreSQL run on 6b1e91f passed (422 passed, 12 skipped, exit 0), but that code refuses config-only changes and accepts unmanaged items, so it is not merged.
- **D10-3:** developer-01 is implementing the modify submit path on dev01/stage-d10-web against the existing contract. Its browser check waits for the D.7 merge.
- **Stage C closure:** the page and flow sweep on main found one failure, the EC2 form page scrolling sideways at 390 px. The fix is 9ba849e on the D.10 branch. It is being brought to main for the final sweep.
- **Stage E:** the E.0 design is on agent/dev-02/e0-design (dcf2fc1), based on the D.7 checkpoint, awaiting review. It needs the decisions above applied.
- **Import tasks added:** D12 (Stage D), E22 and E23 (Stage E), G-IMP (Stage G), H-IMP (Stage H), all in the phase files.
- **Owner inputs still needed:** the data-sharing conflict (written reconciliation), the HashiCorp image approval, the validation retry limit (F10-2), and whether an unmanaged item may be a modify target (the decision says no).
- **Lock file rule (29 Dec 2026, owner approved):** `.terraform.lock.hcl` must exist in each applicable root stack, and Cursor must never modify or delete it. Recorded in [docs/decisions.md](docs/decisions.md) and phase 02f (F1-1, F7-3). Code is not yet written: the F.1 branch `25d4eb2` refuses changed lock files, and the F.7 presence check is still to be built.