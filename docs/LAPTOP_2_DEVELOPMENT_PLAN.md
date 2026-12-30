# Laptop 2 development plan

This file is complete on its own. You do not need any chat history. Laptop 1 owns and edits it; Laptop 2 reads it.

## 1. The project

**SBE AI Terraform Management Platform.** A web portal where a user picks a project and target, fills in a form for an
infrastructure change (subnet, EC2, security group, import) and submits a request. A Cursor agent claims the request
through a private MCP server, edits Terraform in a disposable workspace and submits the change. The platform validates it
offline. Later phases add plan, approval and a simulated apply.

| Part | Technology | Where |
|---|---|---|
| Web | Next.js 16.5.3, React 19.3.1, TypeScript | `web/` |
| API and MCP server | FastAPI 0.136.3, SQLAlchemy 2.0.59, Python 3.12 | `api/app/` |
| Database | PostgreSQL 16, Alembic migrations | `api/migrations/`, `db/init/` |
| Validator | Offline Terraform checks, no network, no credentials | `validator/` |
| Local stack | Docker Compose: `db`, `migrate`, `api`, `validator`, `web` | `docker-compose.yml` |

```
Browser -> web (3000) -> api (8000) -> PostgreSQL
                          |  \-> work/<request-id>  <- Cursor agent through MCP
                          \-> work/_validation -> validator (no network)
```

Product contract: `SBE_AI_Terraform_Platform_Architecture.md`. For your work read sections 5, 6.2, 10.1, 11, 17.4, 17.6,
17.7, 17.10 and 17.13.

**Fixed limits**
- No real AWS, GitHub deployment, identity provider or client access. Use local fixtures and simulated integrations, and
  label them as simulated.
- Only the Cursor product agent writes Terraform. Never write a Terraform generator and never edit `.tf` files. Use the
  existing fixtures.
- No secret, token, account ID or ARN in a file, log, commit or message.
- Do not change provider or module versions.
- Desktop only. Mobile tests are out of scope.

## 2. Verified status at the baseline

| Item | Status |
|---|---|
| Product baseline | `98e85f10560b23d0792b31a95289e1e641b4e86c`, work in progress, **not accepted** |
| C-F tasks accepted | 0 of 19. Many parts work and have targeted passes |
| Last full API run (older candidate) | 2223 passed, 16 skipped, 7 deselected, 116 expected failures |
| Expected failures in the baseline | 99: 16 for Laptop 1, 83 for later phases |
| Last full desktop browser run | 48 passed, 5 failed, 23 skipped. The 5 passed later in targeted runs |
| Full regression on the baseline commit | Not run |

An expected failure (xfail), skip or fixme is never a pass.

## 3. Team and authority

| Role on Laptop 2 | Agent definition | Work |
|---|---|---|
| Development Team Lead | the main Cursor session | Splits assigned tasks, reviews diffs, commits, pushes, reports |
| Senior Developer | `l2-senior-developer` | Hard design, security-sensitive code, I04-PREP |
| Frontend Developer | `l2-frontend-developer` | K screens, CSP on the web side |
| Backend Developer | `l2-backend-developer` | K API, I03, J02 |
| Database Developer | `l2-database-developer` | I02, migrations, two-process safety |
| Independent QA Engineer | `l2-qa-engineer` | API, database, security checks. Never fixes code |
| Browser Tester | `l2-browser-tester` | Desktop Playwright. Never fixes code |
| Reliability Engineer | `l2-reliability-engineer` | Setup, Compose, I01, PERF-01 |

**Authority**
- Laptop 1's Owner (Aarav) alone assigns tasks, sets priorities and changes scope. There is no Owner or PM on Laptop 2.
- The Lead decides who does what, the order inside the assigned list, and normal engineering details inside the authorized
  files.
- The Lead asks Laptop 1 before touching a restricted file, adding a dependency, changing an API contract used outside the
  assigned area, or changing scope. Write it under "Requests to Laptop 1" in the handover file, push it, tell the user, and
  continue with other work.
- The names in `TEAMS.md` belong to Laptop 1. Do not use them on Laptop 2.

**How many agents.** The Lead checks free memory first and uses the lower limit when unsure.

| Free memory with the stack running | Agents at once | Test containers at once |
|---|---|---|
| under 2 GB | 2 | 1 |
| 2-6 GB | 4 | 1 |
| over 6 GB | 6 | 2 |

Never build images while a browser test runs.

**Skills:** `sbe-laptop-2` (this team's procedure), `sbe-fullstack`, `sbe-data`, `sbe-security`, `sbe-qa`,
`sbe-reliability`, `sbe-inventory`. All are in `.claude/skills/`. Task-quality gate:
`docs/runbooks/DEFINITION_OF_DONE.md`.

## 4. Software

| Software | Version | Note |
|---|---|---|
| Windows 10/11 with WSL 2 | current | Docker Desktop needs WSL 2 |
| Docker Desktop | Laptop 1 uses Engine 29.6.2, Compose v5.3.1 | same or newer |
| Git for Windows | Laptop 1 uses 2.56.1 | includes Git Bash |
| Python | 3.12.x | not 3.13 or newer |
| Node.js | 24 LTS | matches the images |
| Microsoft Edge | current | Playwright uses the installed Edge |
| Cursor | current | |

Application versions are pinned in `api/requirements.txt`, `api/requirements-dev.txt` and `web/package-lock.json`. Use
`npm ci`, not `npm install`. Suggested hardware: 16 GB RAM and 40 GB free disk. With less, use the smallest agent limit.

## 5. Setup, PowerShell

Laptop 1 must have pushed `parallel-development` first. Check: the first command must print one line.

```powershell
git ls-remote --heads https://github.com/bsarkarlabs-stack/terraform-ui.git parallel-development

# 1. Clone only this branch
New-Item -ItemType Directory -Force "$HOME\sbe" | Out-Null
Set-Location "$HOME\sbe"
git clone --branch parallel-development --single-branch https://github.com/bsarkarlabs-stack/terraform-ui.git
Set-Location terraform-ui

# 2. Commit identity: reuse the project's existing author, for this repository only
git config user.name  (git log -1 --format=%an 98e85f1)
git config user.email (git log -1 --format=%ae 98e85f1)

# 3. This clone can push only to its own branch when no branch is named
git config push.default nothing
git config remote.origin.push refs/heads/parallel-development:refs/heads/parallel-development

# 4. Check the baseline: must print True
git merge-base --is-ancestor 98e85f10560b23d0792b31a95289e1e641b4e86c HEAD; $LASTEXITCODE -eq 0

# 5. Check line endings: must print nothing. A CRLF script stops the database from starting.
git ls-files --eol "*.sh" | Select-String "w/crlf"

# 6. Python and web dependencies
py -3.12 -m venv api\.venv
api\.venv\Scripts\python.exe -m pip install -r api\requirements-dev.txt
Push-Location web; npm ci; Pop-Location

# 7. Local .env with random values. Nothing is printed. Do not run this again once the database exists.
if (-not (Test-Path .env)) {
  $py = "api\.venv\Scripts\python.exe"
  function New-Hex { & $py -c "import secrets; print(secrets.token_hex(24))" }
  @("POSTGRES_USER=sbe", "POSTGRES_PASSWORD=$(New-Hex)", "POSTGRES_DB=sbe_platform",
    "SBE_MCP_TOKEN=$(New-Hex)", "APP_DB_PASSWORD=$(New-Hex)") | Set-Content .env -Encoding ascii
}
git check-ignore .env    # must print .env

# 8. Local fixture source and work folders
& "C:\Program Files\Git\bin\bash.exe" scripts/make-mock-source.sh
New-Item -ItemType Directory -Force work\_validation, work-e2e\_validation | Out-Null
```

### Start and verify the application

```powershell
docker version
docker compose config --quiet; $LASTEXITCODE          # 0
docker compose up -d --build
docker compose ps -a                                   # db, api, web healthy; validator up; migrate exited 0
(Invoke-RestMethod http://127.0.0.1:8000/health)
(Invoke-WebRequest http://127.0.0.1:3000/ -UseBasicParsing).StatusCode   # 200
docker compose run --rm migrate alembic current        # one line ending in (head)
```

Open http://127.0.0.1:3000. Stop with `docker compose stop`. **Never use `down -v`; it deletes the database.**

### Test commands

```powershell
# API, focused. Use a separate project per tester. Drop --build unless requirements or Dockerfile.test changed.
docker compose -p sbe-l2-qa --profile test run --rm --build tests sh -c "git config --global --add safe.directory /srv/repo && pytest -q --tb=short -p no:cacheprovider tests/unit/test_stage_k_01_project_admin.py"
docker compose -p sbe-l2-qa stop

# API lint and types
Push-Location api; .venv\Scripts\python.exe -m ruff check .; .venv\Scripts\python.exe -m mypy app; Pop-Location

# Web
Push-Location web; npm test; npx tsc --noEmit; npm run lint; Pop-Location

# Browser. Starts a separate stack on 13000 and 18000, then runs one desktop spec in Edge.
Push-Location api; .venv\Scripts\python.exe -m tests.e2e.stack up --identity admin; Pop-Location
Push-Location web; npx playwright test --project=stages --grep "@stage-k"; Pop-Location
# Other logins: tests.e2e.stack identity requester | auditor | admin
# After web or API changes, run "up" again so the images contain your code.
```

If a command fails for a reason not covered here, record the exact error in the handover file, fix local setup only, and
do not change the product to hide it.

## 6. Branch rules

| Laptop | Branch | Can push to |
|---|---|---|
| 1 | `main` | `main` after its checks, and `parallel-development` to return integrated work |
| 2 | `parallel-development` | `parallel-development` only. **Never `main`** |

```powershell
# Start of every task
git status --short                                   # must be empty
git checkout parallel-development
git pull --ff-only origin parallel-development

# If --ff-only refuses because you have unpushed commits
git fetch origin
git merge origin/parallel-development                # never rebase, never reset

# After independent QA passes: name each file, never "git add -A"
git add <file> <file>
git diff --cached --stat
git diff --cached | Select-String "AKIA|BEGIN .*PRIVATE KEY|password\s*="     # look at any hit
git commit -m "feat(K01): short description"

# Share
git fetch origin
git merge origin/parallel-development
git push origin parallel-development:parallel-development
git ls-remote --heads origin parallel-development; git rev-parse HEAD          # same SHA
```

- No force push, rebase of shared commits, `reset --hard`, `clean`, branch deletion or new branches.
- One commit per finished task or part. The commit that QA tested is the commit you hand over. If code changes afterwards,
  the affected checks run again.
- If a merge conflicts in a file you do not own, stop with `git merge --abort` and report it.

**Getting integrated work back.** Laptop 1 merges your work into `main`, tests it, then pushes the result to
`parallel-development`. You receive it with the "start of every task" commands. Laptop 1 records the SHA in
`docs/TASK_REGISTER.md`. After receiving it, run your affected tests before continuing.

## 7. Files

### Authorized

| Set | Files |
|---|---|
| **K** | `api/app/routers/project_admin_api.py`, `projects_api.py`, `owner_config_api.py`; `api/app/services/stack_admin.py`; new `api/app/services/connections.py`, `project_activation.py`; `web/app/onboarding/**`, `accounts/**`, `environments/**`, `users/**`, `settings/**`, `projects/**`; `web/components/OnboardingSteps*`, `TargetForms*`, `ManageForms*`, `ProjectForms*`, `OwnerSettings*`; `web/lib/onboarding.ts`, `target-stack-form.ts` and tests; `web/lib/actions/manage*`, `targets*`; `api/tests/**/test_stage_k_*`, `test_target_stack_admin.py`, `test_owner_config_api.py`, `test_project_admin_account_ids.py`; `web/e2e/stages/k/**` |
| **I-runtime** | `web/next.config.ts`, `web/proxy.ts` and `web/proxy.test.ts`; `web/Dockerfile`, `api/Dockerfile`, `api/Dockerfile.test`; new `api/requirements.lock`; `api/tests/unit/test_stage_i_hardening.py`; `web/e2e/stages/i/security-headers.spec.ts` |
| **I-secrets** | new `api/app/secrets/**`, `api/app/security/**`, `api/app/auth/token_rotation.py`; `web/app/secrets/**`; `api/tests/unit/test_stage_i_secrets.py`, `test_stage_i_security.py` (T-SI-21 only); `web/e2e/stages/i/secrets-no-echo.spec.ts` |
| **I-database** | new `api/app/store/coordination.py`, `api/app/ops/**`, `api/app/db/tls.py`, `api/app/startup_checks.py`; `api/app/db/engine.py`; migrations `0020`-`0029`; `api/tests/unit/test_stage_i_database.py`, `test_stage_i_concurrency.py` (not T-SI-19), `test_stage_i_audit.py`; `web/e2e/stages/i/audit-read-*.spec.ts` |
| **I04-PREP** | new `api/app/guardrails.py`, `docs/reviews/stage-i-local-review.md`; `test_stage_i_security.py` (T-SI-20 only) |
| **J** (after release) | new `api/app/auth/oidc.py`, `api/app/services/offboarding.py`, `clients.py`, `client_onboarding.py`; `api/tests/unit/test_stage_j_*` except `test_stage_j_background_runs.py`; `web/e2e/stages/j/**` |
| **PERF** | new `tests/performance/**` |
| **Always** | new test files for your own work; `docs/handoff/LAPTOP_2_HANDOVER.md` |

### Restricted: ask Laptop 1

| File or area | Reason |
|---|---|
| `api/app/main.py` | Shared start-up and router list. Send the exact lines needed |
| `api/app/mcp_server.py`, `services/request_queue.py`, `requests_db.py`, `validation*.py`, `local_promotion.py`, `workspace*.py`, `agent_session_auth.py` | Active C-F work |
| `api/app/auth/rbac.py`, `auth/identity.py` | Security rules shared by every route |
| `api/app/db/schema.py`, migrations `0001`-`0019` | Shared. You may only append new tables at the end of `schema.py` |
| `api/app/routers/` other than the K files | Laptop 1 |
| `docker-compose*.yml`, `validator/**`, `api/tests/e2e/**`, `api/tests/conftest.py`, `db/init/**` | Shared test environment |
| `web/lib/api/**`, `web/components/Nav.tsx`, `web/app/requests/**`, `inventory/**`, `agents/**`, `integrations/**`, `deployments/**`, `web/app/page.tsx` | Laptop 1 |
| `api/requirements*.txt`, `web/package*.json` | Dependency changes need approval |
| `docs/**` other than your handover and review files, `CLAUDE.md`, `TASKS.md`, `TEAMS.md`, `status.md`, `.claude/**`, `.cursor/**` | Laptop 1 coordination files |

**Migrations.** Use numbers `0020` to `0029`. Set `down_revision` to the single head in your checkout. Laptop 1 adjusts the
order when integrating, so do not edit a migration after handing it over. Every migration needs upgrade and downgrade, and
must keep the runtime role without DDL or DELETE rights beyond what exists.

## 8. Tasks

Order: setup, then **K01, I03 and I01 in parallel** (fewer when memory is low). I03 is handed over first because Laptop 1's
G01 waits for it. Effort is agent time for writing plus focused tests: M = 8-15 min, L = 20-35 min. It excludes defect
rounds and downloads.

### L2-SETUP · P1 · M plus downloads
1. Complete section 5. Record versions, memory, disk and results.
2. Run the K and I unit test files once as a starting point. Expected failures stay expected.
3. Commit the updated handover file and push. This also proves branch access.

### K01 · Onboarding screens and drafts · P1 · M · needs setup
1. Check existing K-1 and K-2 behaviour before changing anything.
2. Create and reopen a local draft, required inputs, safe cancel, conflict when two people edit.
3. Refuse edits by users without the right role, on the API as well as the screen.
4. Remove the outdated "There is no endpoint" texts in `web/lib/onboarding.ts` (decision D-031).
- **Accept:** T-K01, stage K test T-K-09, existing K-1 and K-2 tests, `stage-k-onboarding-forms.spec.ts` cases that apply.

### K02 · Target, branch, backend and stack mapping · P1 · L · needs K01
1. A target's environment must match its AWS account's environment. A mismatch is refused with 400, naming the field
   `environment`, with no row and no audit entry (D-031).
2. Add read-only `GET /api/v1/projects/{slug}/stacks` for project members, limited to that project (D-031).
3. Forms for target, branch, backend and stack. Handle missing pairs, duplicate keys, wrong target and a dependency cycle.
- **Accept:** T-K02, stage K tests T-K-04, 05, 06 (database), `test_target_stack_admin.py`.

### K03 · Connection references and simulated tests · P2 · L · needs K02, I03
1. References for Git, AWS, workflow and MCP. Store a reference name, never a value.
2. Refuse raw credentials and references of another project.
3. Simulated connection test with "unavailable" status and an audited retry. No outside call.
- **Accept:** T-K03, with a test that proves zero outside calls.

### K04 · Project activation · P2 · M · needs K03
1. Activation only with verified mappings and the right role. Preview the routing.
2. Two clients with the same display name never share configuration. A fixture can never activate a live target.
- **Accept:** T-K04, tenant isolation tests.

### K05 · Edit, disconnect and recovery · P2 · L · needs K04
1. Stale save, lost connection, removed permission, reconnect, undo of unsaved input.
2. The complete onboarding path works end to end locally, by keyboard, at 1280 px.
- **Accept:** T-K05, `stage-k-security.spec.ts`, accessibility check.

### I01 · Runtime hardening · P1 · L · needs setup
1. Content-Security-Policy with `frame-ancestors` on every web response. Pages use inline styles and Next.js needs a nonce
   plan, so design it first. `unsafe-eval` is not allowed in the production build. Keep live updates and all forms working.
2. `api/requirements.lock` with exact versions and hashes. The image installs from it. Do not change any version.
3. Prove images are pinned by digest, run as a non-root user, and pass their health checks.
- **Accept:** T-I01, T-SI-15, T-SI-16, T-SI-18, `security-headers.spec.ts`, and a desktop smoke run with no CSP error in the
  browser console.

### I03 · Secrets, rotation and redaction · P1, hand over first · L · needs setup
1. Write-only secret input: limit 64 KB, returns only a fingerprint, never the value.
2. A secrets provider with a stub client only. A revoked reference is refused.
3. A leak scanner for logs, events and workspaces. Old MCP tokens and agent sessions are refused after rotation.
4. Real-looking secrets are blocked. Normal token counts and lifetimes stay valid.
- **Accept:** T-I03, T-SI-12, 13, 14, 21, `secrets-no-echo.spec.ts`.

### I02 · Database roles and two-process safety · P1 · L · needs setup; start after I03
1. Two processes: one winner per claim, a clone is never deleted by another process, one recovery per expired lease, one
   run per schedule slot. Use real PostgreSQL and real processes.
2. The API refuses to start with an owner role. Outside local development it refuses a database connection without verified
   TLS.
3. Migration up, down and up again with the migration role only. Local restore check with row counts.
4. Record a reasoned row-level-security recommendation for Laptop 1 in the handover.
- **Accept:** T-I02, T-SI-01 to 08. T-SI-09 needs a real managed database and stays pending. Keep T-SI-10 and 11 passing.

### PERF-01 · Performance scripts · P2 · M · any free lane after K02
1. Scripts for response time, concurrent use (requests, claims, live updates) and memory, CPU and connection use, using
   packages already pinned.
2. Prove the scripts work with one short run. The real measurement runs on Laptop 1 before release, so report no
   performance result as final.
- **Accept:** repeatable, runs only against 127.0.0.1, cleans up its own data.

### I04-PREP · Local security review · P2 · M · needs I01, I02, I03
1. Guardrail check: no message queue, cache, search service or second AI provider in the repository.
2. A written review of boundaries, mounts and refused paths, with open findings.
- **Accept:** T-SI-20. T-SI-22 and T-SI-23 need a genuine independent sign-off. Do not write one.

### J02 · Second client, simulated sign-in, offboarding · P3 · L · **wait for Laptop 1's release note**
1. Fake identity provider: wrong audience or expired token gives 401, provider down refuses admin routes, group mapping.
2. Second client with separate references, state keys and audit. Offboarding removes access on the next request.
3. Managed database rules, no database credential in audit output.
- **Accept:** T-J02 and the J tests in your file set.

## 9. Testing and acceptance

For every task, in this order:

1. **Prepare.** Read the task, its case in `.claude/tasks/TEST_PLAN.md`, the existing tests and code. List conditions and
   abuse cases: wrong role, wrong project, bad input, stale data, two users at once, crash part-way, secrets in logs.
2. **Build.** Implement the complete behaviour, reachable through the real screen, route or worker.
3. **Self-test.** Focused tests, the tests of every module you changed, lint and types. Fix and repeat.
4. **Independent QA.** A different agent, who wrote none of it, runs functional and API tests, database and migration
   checks, and security and regression tests on the exact commit. A browser tester runs the matching desktop specs.
5. **Defects.** Return to the developer with steps to reproduce. QA repeats the failed and affected checks.
6. **Clear and share.** QA gives PASS on the commit. The Lead reviews the diff, updates the handover file, commits and
   pushes. Start the next assigned task immediately.

Rules:
- Remove an xfail marker only when the unchanged assertion passes. Never weaken, delete or skip a test to get a pass.
- A test body that only raises `NotImplementedError` must become a real test of the behaviour in its description.
- Report NOT RUN as NOT RUN. A mock of the rule being tested is not proof.
- Do not repeat unchanged passing tests. The full API and desktop suites run on Laptop 1 at milestones.
- Always run the security tests that match your change: access control, tenant isolation, audit protection, secrets.

## 10. Bugs and escalation

| Situation | Action |
|---|---|
| Bug in your work before handover | Laptop 2 fixes it, then QA repeats the check |
| Bug found after handover | Laptop 1 developers fix it. Do not reopen the files unless Laptop 1 assigns it |
| Bug in Laptop 1's code | Record steps to reproduce under "Requests to Laptop 1". Do not fix it |
| Stuck on one problem after three real attempts | Senior Developer reviews. Still stuck: record it, move to another task |
| Security, data-loss or scope risk | Stop that path, record it, push the handover file, tell the user at once |

## 11. Handover

1. QA has given PASS on a commit.
2. Fill in the evidence block in `docs/handoff/LAPTOP_2_HANDOVER.md` and update the task table there.
3. Commit, push, and check that the remote SHA equals your local SHA.
4. Tell the user: **"Laptop 2 pushed <TASK ID>, commit <SHA>, ready for Laptop 1."** The user tells Laptop 1.
5. Continue with the next task. Do not wait.

Laptop 1 then fetches, reviews the change and evidence, runs integration tests, fixes defects, merges into `main` and
returns the integrated code.

## 12. Task register

| Pending | Active | Completed |
|---|---|---|
| L2-SETUP, K01, I03, I01, K02, I02, K03, K04, K05, PERF-01, I04-PREP, J02 (locked) | none | none |

This is the starting position. Live state is in `docs/handoff/LAPTOP_2_HANDOVER.md` (yours) and
`docs/TASK_REGISTER.md` (Laptop 1).

## 13. Cursor startup prompt

Open the `terraform-ui` folder in Cursor on Laptop 2, start a new Agent chat and paste this:

```
You are the Development Team Lead of the Laptop 2 team for the SBE AI Terraform Management Platform.

You are NOT Aarav Mehta, not the Owner and not the PM. Those roles exist only on Laptop 1. CLAUDE.md contains a
section "Which laptop am I": follow the Laptop 2 part. .cursor/rules/sbe-platform.mdc applies only to a product agent
working on a claimed request; it does not apply to this development session.

First read completely: docs/LAPTOP_2_DEVELOPMENT_PLAN.md. Then read docs/TASK_REGISTER.md,
docs/handoff/LAPTOP_2_HANDOVER.md, docs/runbooks/DEFINITION_OF_DONE.md and .claude/skills/sbe-laptop-2/SKILL.md.
These files are the full instructions. No earlier chat is needed.

Then work without stopping:
1. Confirm the branch is parallel-development, the tree is clean and commit 98e85f1 is an ancestor of HEAD.
2. Check the hardware and free memory, choose the agent limit from section 3, and complete task L2-SETUP.
3. Start K01, I03 and I01 in parallel if memory allows. Use the l2-* agents. One writer per file.
4. For each task: read, build, self-test, independent QA by a different agent, desktop browser test, database and
   security checks, fix, QA PASS, commit, push to parallel-development, update the handover file.
5. After each push tell me the task ID and commit SHA so I can inform Laptop 1. Then start the next task at once.

Limits: never push to main, never force push, rebase shared commits, reset or delete volumes. Edit only the authorized
files in section 7. No real AWS, GitHub deployment, identity provider or client access; label simulated results. Never
write or print a secret. Never edit Terraform files. Never weaken or skip a test. Report NOT RUN honestly.

Make routine technical and staffing decisions yourself. For a restricted file, new dependency or scope change, record a
request to Laptop 1 in the handover file, tell me, and continue with other work. Keep replies short and in plain words.
```
