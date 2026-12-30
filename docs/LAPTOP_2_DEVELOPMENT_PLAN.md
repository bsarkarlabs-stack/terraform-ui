# Laptop 2 development plan

You need no chat history. This file has the setup, tasks and rules; the few other files you need are named where they are
used, and all are in the repository. Laptop 1 owns and edits this file; Laptop 2 reads it.

**Approved 2026-12-30 16:28.** Laptop 1 assigned Wave 1. Start with I03-A. The start commit is the tip of
`origin/parallel-development` after this handover. Product ancestor `98e85f1` must still be in that history.
Laptop 1 keeps testing and bug fixing on `dev`. Do not wait for C–F acceptance.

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
| Laptop 2 start commit | tip of `origin/parallel-development` after the 16:28 handover. It includes FLAG-1 (`f6f41ba`) and this plan. It does **not** include Laptop 1's uncommitted C–F edits |
| C-F tasks accepted | 0 of 19. Many parts work and have targeted passes |
| Last full API run (older candidate) | 2223 passed, 16 skipped, 7 deselected, 116 expected failures |
| Expected failures in the baseline | 99: 16 in C-F for Laptop 1, 83 in later phases, including your I, J and K tasks |
| Last full desktop browser run | **Failed:** 48 passed, 5 failed, 23 skipped. Later targeted passes do not change this result |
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
| Reliability Engineer | `l2-reliability-engineer` | Setup, Compose, I01-A, PERF-01, the Docker check before handover |

**Authority**
- Laptop 1's Owner (Aarav) alone assigns tasks, sets priorities and changes scope. There is no Owner or PM on Laptop 2.
- Laptop 1 alone integrates, gives final acceptance, turns features on and promotes code to `staging`, `uat` and `main`.
- Laptop 1 checked the dependencies of every task before assigning it: `docs/DEPENDENCY_ANALYSIS.md`.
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
Push-Location web; npx playwright test --project=stages stage-k-onboarding-forms --grep "K-2"; Pop-Location
# Other logins: tests.e2e.stack identity requester | auditor | admin
# After web or API changes, run "up" again so the images contain your code.
```

If a command fails for a reason not covered here, record the exact error in the handover file, fix local setup only, and
do not change the product to hide it.

## 6. Branch rules

```
parallel-development (you) --> dev (Laptop 1) --> staging --> uat --> main
```

| Branch | Laptop 2 | Laptop 1 |
|---|---|---|
| `parallel-development` | Develop, commit, push | Returns integrated code |
| `dev` | **Never push** | Develops and integrates |
| `staging`, `uat`, `main` | **Never push** | Promotes tested commits. `main` is the production branch |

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

**Getting integrated work back.** Laptop 1 merges your work into `dev`, tests it, then pushes the result to
`parallel-development`. You receive it with the "start of every task" commands. Laptop 1 records the SHA in
`docs/TASK_REGISTER.md`. After receiving it, run your affected tests before continuing.

## 7. Files

### Authorized

| Set | Wave | Files |
|---|---|---|
| **K01** | 1 | `web/app/onboarding/**`; `web/components/Onboarding*` (new parts too); `web/lib/onboarding.ts`; `api/app/routers/project_admin_api.py` (K02 takes it over after K01); `api/tests/unit/test_stage_k_01*`, `02*`, `04*`, `05*`, `test_stage_k_support.py`; `web/e2e/stages/k/stage-k-onboarding-forms.spec.ts` (K02 takes it over after K01) |
| **I03-A** | 1 | new `api/app/secrets/**`, `api/app/security/**`, `api/app/auth/token_rotation.py`, `api/app/routers/secrets_api.py`; `web/app/secrets/**`, new `web/lib/api/secrets.ts`; `api/tests/unit/test_stage_i_secrets.py`, `test_stage_i_security.py`; `web/e2e/stages/i/secrets-no-echo.spec.ts` |
| **I02-A** | 1 | `api/app/startup_checks.py`, `api/app/db/engine.py`; new `api/app/db/tls.py`, `api/app/ops/**`; migrations `0020`-`0029`; `api/tests/unit/test_stage_i_database.py` |
| **I01-A** | 1 | `web/Dockerfile`, `api/Dockerfile`, `api/Dockerfile.test`; new `api/requirements.lock`; `api/tests/unit/test_stage_i_hardening.py` (keep T-SI-16 and T-SI-17 unchanged; T-SI-15 in it is built in I01-B) |
| **GRD-1** | 1 | new `api/app/guardrails.py`; `api/tests/unit/test_stage_i_guardrail.py` |
| **K02, K03** | 2 | `api/app/routers/project_admin_api.py`, `projects_api.py`, `api/app/services/stack_admin.py`; new `api/app/services/connections.py`; `web/app/accounts/**`, `environments/**`; `web/components/TargetForms*`; `web/lib/target-stack-form*`, `web/lib/actions/targets*`; new `web/lib/api/stacks.ts`, `connections.ts`; `api/tests/unit/test_stage_k_03*`, `api/tests/db/test_target_stack_admin.py`, `test_stage_k_project_admin.py`, `api/tests/unit/test_project_admin_account_ids.py` |
| **I02-B** | 2 | new `api/app/store/coordination.py`; `api/tests/unit/test_stage_i_concurrency.py` |
| **PERF-01** | 2 | new `tests/performance/**` |
| **K04, K05** | 3 | new `api/app/services/project_activation.py`; `api/app/routers/owner_config_api.py`; `web/app/projects/**`, `settings/**`, `users/**`; `web/components/ManageForms*`, `ProjectForms*`, `OwnerSettings*`; `web/lib/actions/manage*`; `api/tests/unit/test_owner_config_api.py`; `web/e2e/stages/k/stage-k-security.spec.ts` |
| **I01-B** | 3 | `web/next.config.ts`, `web/proxy.ts`, `web/proxy.test.ts`; `web/e2e/stages/i/security-headers.spec.ts`; `api/tests/unit/test_stage_i_hardening.py` (T-SI-15, taken over from I01-A) |
| **I04-PREP** | 3 | `docs/reviews/stage-i-local-review.md` |
| **J02** | 3 | new `api/app/auth/oidc.py`, `api/app/services/offboarding.py`, `clients.py`, `client_onboarding.py`; `api/tests/unit/test_stage_j_*` except `test_stage_j_background_runs.py`; `web/e2e/stages/j/**` |
| **Always** | | `api/app/routers/extensions.py` (only the Lead edits it, to add a router); new test files for your own work; `api/app/db/extensions.py`; `docs/handoff/LAPTOP_2_HANDOVER.md` |

K02, K03 and PERF-01 open by themselves when their dependency in section 8 is met. The files of I02-B and of wave 3 stay
restricted until Laptop 1 opens the task in `docs/TASK_REGISTER.md`.

FLAG-1 is `PASS`. `routers/extensions.py` and `db/extensions.py` are released to Laptop 2. Only the Lead edits
`extensions.py`, and only to add a router.

### Restricted: ask Laptop 1

| File or area | Reason |
|---|---|
| `api/app/main.py`, `config.py`, `feature_flags.py`, `web/lib/features.ts` | Shared. Use the contracts below; you should not need to edit them |
| `api/app/mcp_server.py`, `services/request_queue.py`, `requests_db.py`, `validation*.py`, `local_promotion.py`, `workspace*.py`, `agent_session_auth.py` | Active C-F work |
| `api/app/auth/rbac.py`, `auth/identity.py` | Security rules shared by every route |
| `api/app/db/schema.py`, migrations `0001`-`0019` | Laptop 1. Put new tables in `api/app/db/extensions.py` (contract C10) and list their names in the handover |
| `api/app/routers/` other than your listed files | Laptop 1 |
| `docker-compose*.yml`, `validator/**`, `api/tests/e2e/**`, `api/tests/conftest.py`, `test_stage_i_audit.py`, `test_stage_i_event_hold.py`, `test_stage_i_signoff.py`, `db/init/**` | Shared test environment |
| `web/lib/project-slug.ts`, existing files in `web/lib/api/`, `web/components/Nav.tsx`, `web/app/requests/**`, `inventory/**`, `agents/**`, `integrations/**`, `deployments/**`, `web/app/page.tsx` | Laptop 1 |
| `api/requirements*.txt`, `web/package*.json` | Dependency changes need approval |
| `docs/**` other than your handover and review files, `CLAUDE.md`, `TASKS.md`, `TEAMS.md`, `status.md`, `.claude/**`, `.cursor/**` | Laptop 1 coordination files |

### Contracts between the laptops

These names and shapes are fixed. Ask Laptop 1 before changing one.

| No. | Contract | Provider |
|---|---|---|
| C1 | Flags: `Depends(require_feature("<name>"))` in the API, `await featureEnabled("<name>")` in the web | Laptop 1, built |
| C2 | New routes: add your router to `ROUTERS` in `api/app/routers/extensions.py`; `main.py` mounts it | Laptop 1, built |
| C3 | `app.auth.token_rotation`: `rotate_mcp_token(current)` returns `new_token` and `old_agent_sessions_refused`; `verify_mcp_token(token) -> bool`. It must not import `mcp_server.py`. Laptop 1 connects it to the live token | You |
| C4 | `app.startup_checks`: `run_startup_checks(settings, engine)`, `check_database_role(role=, privileges=)` and `StartupRefusedError`; `app.db.tls.database_connect_args(environment=, url=, ca_bundle=)`. The run function raises to refuse the start; `main.py` already calls it. `make_engine(url)` keeps working with one argument | You fill it |
| C5 | `app.secrets.write_only`: `write_secret_value(reference=, value=, provider=None)` returns only `fingerprint`; `PayloadTooLargeError`. `app.secrets.reference`: `resolve_reference(name)`, `revoke_reference(name)`, `ReferenceRevokedError`. `app.security.secret_scan.scan` | You |
| C6 | Laptop 1 will not change the name, arguments or meaning of: `configured_source_root()`, `discover_terraform_source(root)`, `contains_account_id(value)`, `has_account_id`, `contains_secret`, `check_repo_ref`, `check_default_branch`, `validate_region`, `validate_role_ref`, `require_project`, `services.audit.record` | Laptop 1 |
| C7 | `GET /api/v1/projects/{slug}/stacks` returns a list of the existing `StackOut`. Others get the same 404 as an unknown project | You |
| C8 | Connection test answer: `status` (`available`, `unavailable`, `not_tested`), `reason` (safe fixed text or null), `checked_at` | You |
| C9 | `withProject(path, slug)` in `web/lib/onboarding.ts` keeps its name, arguments and result, because `ProjectForms.tsx` uses it. `isProjectSlug` is defined in `web/lib/project-slug.ts`, which stays with Laptop 1 and does not change; keep its re-export in `onboarding.ts`. Laptop 1 keeps the props of `ProjectCreateForm` and `MemberAddForm` | Both |
| C10 | New tables go in `api/app/db/extensions.py`, using `metadata` from `app.db.schema`. Alembic already loads the file | Laptop 1, built |

### Feature flags

- Off by default. Your flags: `secret_input` and `token_rotation` (I03), `connection_tests` (K03), `project_activation` (K04),
  `oidc_sign_in` and `client_lifecycle` (J02). K01, K02, I01 and I02 complete existing behaviour and have no flag.
- With the flag off, the route answers 404, the page shows no link or form, and everything else works as before. Test both.
- Turn one on locally: `$env:SBE_FEATURE_FLAGS="connection_tests"; docker compose up -d api`. Clear it afterwards with
  `Remove-Item Env:SBE_FEATURE_FLAGS`.
- A flag never switches off a security check. Only Laptop 1 marks a feature as accepted.

**Migrations.** Use numbers `0020` to `0029`. Set `down_revision` to the single head in your checkout. Laptop 1 adjusts the
order when integrating, so do not edit a migration after handing it over. Every migration needs upgrade and downgrade, and
must keep the runtime role without DDL or DELETE rights beyond what exists.

## 8. Tasks

| Wave | Tasks | Opens when |
|---|---|---|
| **1** | K01, I03-A, I02-A, I01-A, GRD-1. Independent of each other and of Laptop 1 | After setup |
| **2** | K02, K03, PERF-01, I02-B | K02 after K01. K03 after K02 and I03-A. PERF-01 after setup. I02-B when Laptop 1 returns F04 and F05 |
| **3** | K04, K05, I01-B, I04-PREP, J02 | Laptop 1 opens each one in `docs/TASK_REGISTER.md` |

Run as many wave 1 tasks together as memory allows. Hand over I03-A first because Laptop 1's G01 waits for it.

Effort is agent time for writing plus focused tests: S = 3-5 min, M = 8-15 min, L = 20-35 min. It excludes defect rounds
and downloads.

### L2-SETUP · P1 · M plus downloads
1. Complete section 5. Record versions, memory, disk and results.
2. Run the K and I unit test files once as a starting point. Expected failures stay expected.
3. Commit the updated handover file and push. This also proves branch access.

### K01 · Onboarding screens and drafts · P1 · M · wave 1
1. Check existing K-1 and K-2 behaviour before changing anything. Use `ProjectForms` and `ManageForms` as they are; do not
   edit them. Put new form parts in new `web/components/Onboarding*` files.
2. Create and reopen a local draft, required inputs, safe cancel, conflict when two people edit.
3. Refuse edits by users without the right role, on the API as well as the screen.
4. Remove the outdated "There is no endpoint" texts in `web/lib/onboarding.ts` (decision D-031).
- **Accept:** T-K01, stage K test T-K-09, existing K-1 and K-2 API and web tests, and the four `K-2` browser cases:
  `npx playwright test --project=stages stage-k-onboarding-forms --grep "K-2"`. Update the first of them when the list of
  pending integrations changes.

### K02 · Target, branch, backend and stack mapping · P1 · L · wave 2, needs K01
1. A target's environment must match its AWS account's environment. A mismatch is refused with 400, naming the field
   `environment`, with no row and no audit entry (D-031).
2. Add read-only `GET /api/v1/projects/{slug}/stacks` for project members, limited to that project (D-031).
3. Forms for target, branch, backend and stack. Handle missing pairs, duplicate keys, wrong target and a dependency cycle.
- **Accept:** T-K02, stage K tests T-K-04, 05, 06 (database), `test_target_stack_admin.py`, and the `GAP-2` and `GAP-3` cases
  of `stage-k-onboarding-forms.spec.ts`, including its four fixme cases that belong to target and stack.

### K03 · Connection references and simulated tests · P2 · L · wave 2, needs K02, I03-A · flag `connection_tests`
1. References for Git, AWS, workflow and MCP. Store a reference name, never a value.
2. Refuse raw credentials and references of another project.
3. Simulated connection test with "unavailable" status and an audited retry. No outside call.
- **Accept:** T-K03, with a test that proves zero outside calls.

### K04 · Project activation · P2 · M · wave 3, needs K03 · flag `project_activation`
1. Activation only with verified mappings and the right role. Preview the routing.
2. Two clients with the same display name never share configuration. A fixture can never activate a live target.
- **Accept:** T-K04, tenant isolation tests.

### K05 · Edit, disconnect and recovery · P2 · L · wave 3, needs K04
1. Stale save, lost connection, removed permission, reconnect, undo of unsaved input.
2. The complete onboarding path works end to end locally, by keyboard, at 1280 px.
- **Accept:** T-K05, `stage-k-security.spec.ts`, accessibility check.

### I01-A · Python lock and images · P1 · M · wave 1
1. `api/requirements.lock` with exact versions and hashes. The image installs from it. Do not change any version.
2. Prove images are pinned by digest, run as a non-root user, and pass their health checks.
- **Accept:** T-SI-16, T-SI-18 and the matching parts of T-I01.

### I01-B · Browser security header · P1 · M · wave 3
1. Content-Security-Policy with `frame-ancestors` on every web response. Pages use inline styles and Next.js needs a nonce
   plan, so design it first. `unsafe-eval` is not allowed in the production build. Keep live updates and all forms working.
- **Accept:** T-SI-15, the rest of T-I01, `security-headers.spec.ts`, and a desktop smoke run with no CSP error in the
  browser console.

### I03-A · Secrets, rotation module and redaction · P1, hand over first · L · wave 1
1. Write-only secret input behind `secret_input`: limit 64 KB, returns only a fingerprint, never the value.
2. A secrets provider with a stub client only. A revoked reference is refused.
3. A leak scanner for logs, events and workspaces.
4. The rotation module of contract C3: an old token and old agent sessions are refused. Laptop 1 connects it to the live
   MCP server, so do not claim live rotation.
5. Real-looking secrets are blocked. Normal token counts and lifetimes stay valid.
- **Accept:** T-SI-12, 13, 14, 21 and `secrets-no-echo.spec.ts`. T-I03 stays open until Laptop 1 has wired live rotation (I03-B).

### I02-A · Database role, TLS and migration checks · P1 · M · wave 1
1. The API refuses to start with an owner role. Outside local development it refuses a database connection without verified
   TLS. The local stack must keep starting normally.
2. Migration up, down and up again with the migration role only. Local restore check with row counts.
3. Record a reasoned row-level-security recommendation for Laptop 1 in the handover.
- **Accept:** T-SI-05 to 08 and the matching parts of T-I02. T-SI-09 needs a real managed database and stays pending.

### I02-B · Two-process safety · P1 · L · wave 2, after Laptop 1 returns F04 and F05
1. Two processes: one winner per claim, a clone is never deleted by another process, one recovery per expired lease, one
   run per schedule slot. Use real PostgreSQL and real processes.
- **Accept:** T-SI-01 to 04 and the rest of T-I02.

### PERF-01 · Performance scripts · P2 · M · wave 2, any free lane
1. Scripts for response time, concurrent use (requests, claims, live updates) and memory, CPU and connection use, using
   packages already pinned.
2. Prove the scripts work with one short run. The real measurement runs on Laptop 1 before release, so report no
   performance result as final.
- **Accept:** repeatable, runs only against 127.0.0.1, cleans up its own data.

### GRD-1 · Component guardrail · P2 · S · wave 1
1. A check that finds any message queue, cache, search service or second AI provider in the repository.
- **Accept:** T-SI-20, with a test that also detects a planted example.

### I04-PREP · Local security review · P2 · M · wave 3, needs all I parts
1. A written review of boundaries, mounts and refused paths, with open findings.
- **Accept:** review complete. T-SI-22 and T-SI-23 need a genuine independent sign-off. Do not write one.

### J02 · Second client, simulated sign-in, offboarding · P3 · L · wave 3 · flags `oidc_sign_in`, `client_lifecycle`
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
6. **Complete local Docker check.** Required before every handover, see below.
7. **Clear and share.** QA gives PASS on the commit. The Lead reviews the diff, updates the handover file, commits and
   pushes. Start the next assigned task immediately.

### Complete local Docker check

A tester who wrote none of the code runs it on the clean, committed SHA. Use the normal ports, so stop the other stacks first.

```powershell
git status --short                                    # must be empty
$check = "sbe-l2-" + (git rev-parse --short HEAD)
docker compose stop; docker compose -p sbe-e2e stop
Remove-Item Env:SBE_FEATURE_FLAGS -ErrorAction SilentlyContinue
docker compose -p $check up -d --build                # fresh database, all images built from this commit
docker compose -p $check ps -a                        # db, api, web healthy; validator up; migrate exited 0
docker compose -p $check run --rm migrate alembic current        # one (head)
docker compose -p $check restart api web              # healthy again, data still there
```

| Check | Expected |
|---|---|
| Fresh start and restart | All services healthy, one migration head |
| New migration | Works on the fresh database and on your existing one; down and up again |
| API and database tests of the task and its neighbours, in the container | 0 failed, 0 unexpected skips |
| Security tests that match the change | 0 failed |
| Desktop browser tests of the task on images built from this commit | 0 failed, 0 fixme |
| Feature flag, if any | Tested off and on |
| Logs of `api`, `web` and `migrate` | No unexpected error, no secret |

Afterwards run `docker compose -p $check stop`. Keep its volume. If the code changes, repeat the affected checks on the new
commit. The full API and desktop suites stay on Laptop 1.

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

1. QA has given PASS on a commit and the complete local Docker check passed on it.
2. Fill in the evidence block in `docs/handoff/LAPTOP_2_HANDOVER.md` and update the task table there.
3. Commit, push, and check that the remote SHA equals your local SHA.
4. Tell the user: **"Laptop 2 pushed <TASK ID>, commit <SHA>, ready for Laptop 1."** The user tells Laptop 1.
5. Continue with the next task. Do not wait.

Laptop 1 then fetches, reviews the change and evidence, runs integration tests, fixes defects, merges into `dev` and
returns the integrated code. Laptop 1 later promotes `dev` to `staging`, `uat` and `main`.

## 12. Task register

| Pending | Active | Completed |
|---|---|---|
| Wave 2: K02 after K01; K03 after K02 and I03-A; PERF-01 after L2-SETUP; I02-B after Laptop 1 returns F04 and F05. Wave 3 closed: K04, K05, I01-B, I04-PREP, J02 | L2-SETUP, then Wave 1: I03-A first, then K01, I02-A, I01-A, GRD-1 | none |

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
3. Start the wave 1 tasks in parallel as memory allows. Priority: I03-A first, then K01, I02-A, I01-A, GRD-1. Use the
   l2-* agents. One writer per file. Start a wave 2 or 3 task only when its condition in section 8 is met.
4. For each task: read, build, self-test, independent QA by a different agent, desktop browser test, database and
   security checks, fix, commit, complete local Docker check from section 9, QA PASS, update the handover file, push to
   parallel-development.
5. After each push tell me the task ID and commit SHA so I can inform Laptop 1. Then start the next task at once.

Unfinished or dependency-sensitive features stay behind their feature flag, off by default. Use the contracts in section 7.

Limits: never push to dev, staging, uat or main, never force push, rebase shared commits, reset or delete volumes. Edit
only the authorized files in section 7. No real AWS, GitHub deployment, identity provider or client access; label simulated results. Never
write or print a secret. Never edit Terraform files. Never weaken or skip a test. Report NOT RUN honestly.

Make routine technical and staffing decisions yourself. For a restricted file, new dependency or scope change, record a
request to Laptop 1 in the handover file, tell me, and continue with other work. Keep replies short and in plain words.
```
