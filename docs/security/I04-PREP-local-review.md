# I04-PREP local security review (DRAFT)

**Status: DRAFT. This document is not a sign-off.** Independent sign-off for T-SI-22 and T-SI-23 is **pending** from a genuine independent reviewer. The author did not write any sign-off, and the xfail placeholders in `api/tests/unit/test_stage_i_signoff.py` are not a pass.

- Author: Vikram Sen, Reliability Lead (owner of I04 and I04-PREP).
- Date: 2026-12-31. Branch `dev`. Code revision `878205d` (the review's baseline). HEAD was `c2e4fc3` when the review started and moved to `d6e4ab1` during it (see the note below).
- During the review `dev` moved to HEAD `d6e4ab1` (commits `de676bd`, `c55535f`, `d4414c0`, `f1049bb`, `d6e4ab1`). For every file cited below, `git diff 878205d HEAD` is empty. Migrations are unchanged. The FK-name fix (`de676bd`) and the F04 and Stage G work landed in `api/app/db/extensions.py`, `api/app/stage_g/` and tests that are not in the cited set.
- Working tree: `api/app/db/extensions.py` has a further uncommitted change. It is not in the cited set.
- Method: read-only review of the files cited. No Docker, no tests run, no browser. Test files are cited for their existence only. No test result in this document comes from this review. Results are quoted from `status.md` with their date.
- Spec: `docs/LAPTOP_2_DEVELOPMENT_PLAN.md:402-405` (I04-PREP).

## 1. Boundaries

Compose files: `docker-compose.yml` (the only base file), `docker-compose.e2e.yml` (test-only override for project `sbe-e2e`), `docker-compose.hashicorp-mcp.yml` (optional, off by default, no ports, no volumes, placeholder digest at line 8, so it cannot be pulled).

| Service | Base image or build | Published port | Runs as | Root FS | Notes (file:line) |
|---|---|---|---|---|---|
| db | `postgres:16-alpine@sha256:e7642a...` | none | image default | writable | `docker-compose.yml:15-32`, no `ports:` |
| migrate | build `./api` | none | `app` (`api/Dockerfile:36`) | writable | owner role via `DATABASE_URL_MIGRATE` (`:47`), exits after seed (`:49`) |
| api | build `./api` | `127.0.0.1:${API_HOST_PORT:-8000}:8000` (`:84-85`) | `app` (`api/Dockerfile:36`) | writable (no `read_only`) | `sbe_app` role (`:64`), `uvicorn --workers 1` (`api/Dockerfile:45`) |
| validator | build `./validator` | none | `10001:10001` (`:96`) | read-only (`:99`) | `network_mode: none` (`:98`), `cap_drop: ALL` (`:100`), `no-new-privileges` (`:101`), 1 CPU, 768m memory, 256 pids (`:103-105`) |
| web | build `./web` | `127.0.0.1:${WEB_HOST_PORT:-3000}:3000` (`:122-123`) | `app` (`web/Dockerfile:26`) | writable | server-side only, `API_BASE_URL: http://api:8000` (`:118`) |
| tests (profile `test`) | build `./api`, `Dockerfile.test` | none | **root** (`:132`) | writable | whole repo bind-mounted read-only (`:143`) |

What each container can reach:
- Only `web` and `api` publish host ports, and both bind to `127.0.0.1` (`docker-compose.yml:85,123`; `docker-compose.e2e.yml:33,41`). No `0.0.0.0` binding was found in either file.
- The validator has no network at all (`docker-compose.yml:98`). Its job folders are the only data mount (`:110`, read-write, needed for result files). Its worker also writes scratch to `/work` and `/tmp`, both tmpfs (`:106-108`, `validator/worker.sh:51,76`).
- Only `api` uses the runtime database role `sbe_app` (`docker-compose.yml:64`). `migrate` uses the owner role (`:47`).
- `web` reaches the API over the compose network (`:118`) and holds no database configuration.
- **No service declares a `networks:` key** in any compose file (checked by grep). All services share one default network, so `web`, `migrate` and `tests` can reach `db:5432` even though `db` publishes no host port. See finding 13.
- `docker-compose.yml:32` comments on a test override that publishes `127.0.0.1:5433`. No such file exists in the repository (only three compose files). This is a stale comment. See finding 17.
- No container mounts the Docker socket. Every volume listed in section 2 was read.

Image pins read in this review:
- `api/Dockerfile:2` `python:3.12-slim@sha256:df5f43...`; `api/Dockerfile.test` uses the same digest.
- `web/Dockerfile:3,8,15` `node:24-slim@sha256:57701a...`.
- `validator/Dockerfile:4-8` terraform `1.17.3`, tflint `v0.66.0`, trivy `0.77.0`, alpine `3.23`, each pinned by sha256. AWS provider `5.100.0` and tflint AWS ruleset `v0.50.0` are fetched with `ADD --checksum` (`:9-12`).
- `docker-compose.yml:16` `postgres:16-alpine` pinned by sha256.

Positive controls confirmed: `api` and `web` run as the non-root `app` user. The validator is the strictest service (network none, read-only root, `cap_drop: ALL`, `no-new-privileges`, non-root user, CPU, memory and pid limits; `docker-compose.yml:96-105`).

## 2. Mounts

Every bind and volume mount in the three compose files:

| File:line | Service | Source | Target | Mode | What it allows |
|---|---|---|---|---|---|
| `docker-compose.yml:25` | db | named volume `db-data` | `/var/lib/postgresql/data` | rw | database data |
| `docker-compose.yml:26` | db | `./db/init` | `/docker-entrypoint-initdb.d` | **ro** | creates role `sbe_app` (`db/init/10-app-role.sh`) |
| `docker-compose.yml:77` | api | `./work` | `/var/lib/sbe/work` | **rw** | disposable clones, diffs, activity |
| `docker-compose.yml:79` | api | `./.mock-source` | `/srv/source` | **ro** | local mock Terraform source |
| `docker-compose.yml:82` | api | named volume `platform-state` | `/var/lib/sbe/work-platform` | **rw** | workspace bindings and promotion state (`main.py:123`, `workspace.py:146`) |
| `docker-compose.yml:110` | validator | `./work/_validation` | `/jobs` | **rw** | job folders in and result files out |
| `docker-compose.yml:107-108` | validator | tmpfs | `/work` (32m), `/tmp` (64m) | rw | scratch |
| `docker-compose.yml:143` | tests | `./` (whole repo, includes `.env`) | `/srv/repo` | **ro** | repo files for contract tests |
| `docker-compose.e2e.yml:20` | db | `./api/tests/e2e/db-init/10-app-role.sh` | init hook | ro | LF copy of role script |
| `docker-compose.e2e.yml:28-30` | api | `./work-e2e`, `./.mock-source`, `platform-state` | work, source, state | rw, ro, rw | separate work folder (`:25-27`) |
| `docker-compose.e2e.yml:37` | validator | `./work-e2e/_validation` | `/jobs` | rw | e2e job folder |

- web, migrate and the optional MCP service have no volumes.
- `.gitignore:20-24` ignores `work/`, `work-e2e/` and `.mock-source/`. `.gitignore:12-13` ignores `.env` and `.env.*`.

**Can the API write outside its work folder?**
- On the host, no. Its host writes are limited to `./work` (`docker-compose.yml:77`) and the `platform-state` named volume (`:82`). The repository root is not mounted into `api`.
- Inside the container, yes. `api` has no `read_only` (`docker-compose.yml` api block), and `api/Dockerfile:35` runs `chown -R app:app /srv/api`, so the `app` user owns its own code tree. It can also write `/tmp`. These writes stay in the container and are lost on recreate. See finding 14.
- Workspace folders are kept directly under the root and refused when they are symlinks or junctions (`api/app/services/workspace.py:279` and `:331`).

## 3. Refused paths

| Refusal | Location (file:line) | Test coverage (existence only, not run here) |
|---|---|---|
| Repository-relative stack path: refuses absolute, drive, backslash, NUL, `..`, empty or `.` segments | `api/app/domain/stack_detection.py:158-171` (`_repo_path`) | `api/tests/unit/test_stack_detection.py:250` (parametrised unsafe paths), `:259` (unsafe requested stack) |
| Module source escaping the root or passing a symlink | `api/app/discovery/terraform_source.py:430-436` | `api/tests/unit/test_terraform_discovery.py:116` (escaping root), `:140` (symlinked module directory) |
| Reading a source file: refuses symlinks, paths outside the root, and `*.tfstate` | `api/app/discovery/terraform_source.py:292-297` (`_read_source_text`, the only reader) | `test_terraform_discovery.py:155` (symlinked `.tf` not read), `:217` (planted tfstate never read) |
| Lock file that is a symlink or outside the root | `terraform_source.py:187-191` | none found by name |
| IaC changed path: symlink or reparse point at any component, checked with `os.lstat` | `api/app/domain/iac_static_checks.py:97-120` (`symlink_findings`) | `api/tests/unit/test_iac_static_checks.py:305` (symlink), `:316` (symlink in parent) and `:324` (link metadata) |
| IaC path: absolute, `..`, backslash or outside the stack folder | `iac_static_checks.py:153-164` (`_path_findings`) | `test_iac_static_checks.py:132`, `:139`, `:146`; `api/tests/unit/test_stage_f_static_checks.py:55`, `:86`, `:107` |
| Workspace name: must match the request-id pattern; no `/`, `\`, `:`, `..`, leading dot | `api/app/services/workspace_paths.py:50-58` (`checked_name`) | `api/tests/unit/test_workspace_paths.py:86` (traversal or absolute name), `:94` (host root) |
| Workspace folder is a symlink or resolves outside the root | `workspace_paths.py:66-75` (`resolve_inside_root`). **No app caller**. The production check is `workspace.py:279` and `:331` | `test_workspace_paths.py:99` (symlinked workspace), `:52` and `:115` call the helper directly |
| Link in place of the clone; planted link under the diff name | `api/app/services/workspace.py` (tested through the isolation suite) | `api/tests/unit/test_workspace_git_isolation.py:133`, `:142` |
| Changed file outside the clone | `api/app/services/workspace.py` | `api/tests/unit/test_workspace_rules.py:16` |
| Repository reference: remote must be a local absolute path; base ref and commit validated | `workspace_paths.py:116-140` | `test_workspace_paths.py:189` (remote must be absolute), `:141` (base commit equals snapshot) |
| Branch name: strict pattern, no leading dash, no `..`, no trailing `/` | `api/app/domain/branch_naming.py:72`; `api/app/discovery/config.py:64-65` | `api/tests/unit/test_branch_naming.py`, `test_discovery_config.py` (existence) |
| 12-digit AWS account ID in any connection field | `api/app/discovery/config.py:47-58` | `api/tests/db/test_connection_detail_rules.py:38` |
| Validator input path | not a refusal helper. Confined by the mount (`docker-compose.yml:110`) and read-only root (`:99`) | none by name |

Gaps: the refusal helpers have test coverage by name only. No refusal was exercised in this review. The duplicate symlink check in `workspace.py` is covered by the isolation tests, not by `resolve_inside_root`.

## 4. Secrets

- **Sources.** Runtime secrets come from process environment only: `api/app/config.py:303-330`, `api/app/settings.py:42-54` (`SBE_MCP_TOKEN` at `:49`; an empty value means no token, `:25`), `api/app/db/engine.py:14-18`. Compose fills them from `.env` through interpolation (`docker-compose.yml:19-23`, `:47`, `:64`, `:71`). `.gitignore:12-13` ignores `.env`. `.env` holds five keys: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `SBE_MCP_TOKEN`, `APP_DB_PASSWORD`. Only the key names were read. Values were not read.
- **No live AWS.** `api/app/secrets/aws_secrets_manager.py:19-22` refuses a missing client. The provider is stub only. No AWS client is built.
- **I03-A write-only input (built).** `api/app/secrets/write_only.py:18` caps a value at 64 KiB. Line 36 uses an in-memory stub. Lines 39-41 give a SHA-256 fingerprint. Lines 50-68 write the value and return only the fingerprint. Line 67 logs the reference and fingerprint, never the value. The route `api/app/routers/secrets_api.py:53-64` is gated by `require_feature("secret_input")` (`:56`) and the `manage_project` permission (`:61`). The list route `:72-80` returns references only.
- **Reference table.** `api/app/secrets/reference.py:37-41` holds references in process memory. They are lost on restart.
- **Leak scanner.** `api/app/security/secret_scan.py:38-54` reports a path and a rule name, never the matched text. **It is called only from tests**: `api/tests/unit/test_stage_i_secrets.py:48` and `test_stage_i03_secrets_routes.py:228`. No runtime path, script or web file calls it. Runtime redaction is separate (`api/app/security/redaction.py`, used by `routers/secrets_api.py:21` and `stage_g/workflow_dispatch.py:24`).
- **I03-B open.** The live token rotation route is `routers/secrets_api.py:84-87`, gated by `require_feature("token_rotation")` (`:87`). The rotation logic is `api/app/auth/token_rotation.py:45-57`. The flag is off and not accepted (`api/app/feature_flags.py:32`). `docs/TASK_REGISTER.md:48` records live wiring in `mcp_server.py` and `agent_session_auth.py` as open.

## 5. Database

- **Role separation.** Migrations use the owner role (`docker-compose.yml:47`). The API uses `sbe_app` (`:64`). `db/init/10-app-role.sh:15-22` creates `sbe_app LOGIN` and grants only `CONNECT`. The migration grant (`0002`) was not inspected in this review.
- **Owner and DDL refusal.** `api/app/startup_checks.py:20-25` refuses an owner role or DDL privilege. The live check runs only outside `local` and `test` (`:41` returns early for them, `:43-58` inspects the role). Tests: `api/tests/unit/test_stage_i_database.py:31`.
- **TLS rule (I02-A).** `api/app/db/tls.py:19-34`: local and test need no TLS. Any other environment needs `verify-full` and a CA bundle, or the call raises. `startup_checks.py:30-40` enforces this at start-up. Note that `api/app/db/engine.py:14` defaults `APP_ENV` to `local` when unset, while `api/app/config.py:314` defaults to `production`. See finding 15.
- **RLS.** `docs/design/database.md:12`: "RLS decision: OPEN. Must be recorded in docs/decisions.md before stage I closes (task I02)." No `ENABLE ROW LEVEL SECURITY` or `CREATE POLICY` exists in `api/migrations`. `docs/decisions.md` has no RLS decision. The recommendation is still open.
- **I02-A.** Built by Laptop 2 at `de108f2`. Not QA'd on Laptop 1 (`docs/TASK_REGISTER.md:69`).
- **I02-B.** Blocked. It waits for F04 and F05 code to return to `parallel-development` (`docs/TASK_REGISTER.md:75`).
- **Schema drift (fixed on dev).** On `878205d`, `test_schema_matches_migrations.py::test_models_match_the_migrated_schema` failed on a `stack_dependencies` FK name (migration `0020` names `fk_stack_dependencies_project`; the model was unnamed; `status.md:7`). Commit `de676bd` fixed the model name (`status.md:9`). `docs/EVIDENCE.md` (added in HEAD `d6e4ab1`) records Aman's clean-archive run on `de676bd`: 22 passed, 0 skipped, exit 0, two runs. The fresh-database upgrade check (Naina V6) is still open in that record. Not re-run in this review.

## 6. Open findings

1. **CSP not set.** `web/next.config.ts:12` says so. Baseline headers are present (`:16-21`: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`). I01-B is in progress on `dev` (Omkar) and is not QA'd (`status.md:12`, `docs/TASK_REGISTER.md:78`).
2. **K04 is not QA'd.** The `project_activation` flag (`api/app/feature_flags.py:34`) has no route in `api/app`. The work is in progress on `dev` (Aditya) (`status.md:12`, register `:76`).
3. **K05 is partial and not QA'd.** `status.md:6` records draft save and cancel only. In progress (Isha) (`status.md:12`, register `:77`).
4. **J02 is not QA'd.** The flags `oidc_sign_in` and `client_lifecycle` (`feature_flags.py:38-39`) have no route. Ungated parts are in progress (Sana). Gated parts wait for H01-H03 and K05 (`status.md:12`, register `:80`).
5. **I02-B is blocked, and I02-A is not QA'd.** See section 5 and register `:69` and `:75`.
6. **I03-B is open.** Live MCP token rotation is not wired (`feature_flags.py:32`, register `:48`). An old-token and old-session refusal test exists (`api/tests/unit/test_stage_i03_secrets_routes.py:197`), but the live wiring is not in place.
7. **RLS decision is open.** `docs/design/database.md:12`. Not in `docs/decisions.md`. No RLS in migrations.
8. **Fresh-database upgrade not yet recorded.** The schema drift is fixed (`de676bd`) and Aman reports the schema gate PASS (`docs/EVIDENCE.md`). The fresh-database upgrade check (Naina V6) is still open, so the migration evidence is not complete.
9. **PERF-01 real run is pending.** The scripts exist: `tests/performance/concurrent_use.py`, `localhost.py`, `resource_use.py`. Laptop 1 Docker and QA have not run (`docs/TASK_REGISTER.md:74`). Z01-Z04 wait on it.
10. **Feature flags are all off.** `api/app/feature_flags.py:27` (default `accepted=False`) and `:31-39` (nine flags). `docker-compose.yml:69` sets `SBE_FEATURE_FLAGS` to empty. No flag is marked `accepted=True` (the only match is a docstring at `:7`). Outside `local` and `test`, no flag can be turned on (`:49-54`).
11. **The leak scanner is test-only.** `security/secret_scan.py` is not run on logs, events, previews, exports or validator job folders (`/jobs`, `docker-compose.yml:110`). The job outputs in `/jobs` are not scanned at runtime.
12. **`.env` is readable in the tests container.** `docker-compose.yml:143` mounts the whole repo read-only, and `.env` sits at the root. The container runs as root (`:132`). The file holds `POSTGRES_PASSWORD`, `APP_DB_PASSWORD` and `SBE_MCP_TOKEN`. The `test` profile is local only. Fix: mount only the needed folders, or exclude `.env`.
13. **No network segmentation.** No `networks:` key in any compose file. `db` is reachable from `web`, `migrate` and `tests` on the default network. Fix: put `db` on an internal network that only `api` and `migrate` join.
14. **API root filesystem is writable.** `docker-compose.yml` api block has no `read_only`. `api/Dockerfile:35` makes `/srv/api` writable by `app`. Fix: `read_only: true` with tmpfs for `/tmp`.
15. **Start-up role checks apply only outside local.** `startup_checks.py:41` returns early for `local` and `test`, so the owner or DDL refusal there depends on compose wiring alone (`docker-compose.yml:64`). `engine.py:14` (default `local`) and `config.py:314` (default `production`) disagree when `APP_ENV` is unset. The local stack also runs `SBE_AUTH_MODE: local_test` with a dev identity (`docker-compose.yml:65,67`). `config.py:342` says the local test identity must never run outside the laptop stack. That is not re-tested here.
16. **The secret store is an in-memory stub.** `write_only.py:36` and `aws_secrets_manager.py` hold values in process memory. `reference.py:37-41` loses references on restart. No durable or live secret store exists. This is by design under the dummy-integration rule, and it is a residual risk for any release claim.
17. **Stale comment.** `docker-compose.yml:32` describes a test override on `127.0.0.1:5433` that does not exist.
18. **Gate state (from `status.md`, not re-run here).** T-D01 PASS on `878205d` (Aman, 167 passed, `status.md:7`). T-D04 PM run 6 passed, not independent, so D04 is not VERIFIED (`status.md:5`). FLAG-1 PASS. T-SI-19 VERIFIED. Formal C-F acceptance 0/19 (VERIFIED 6/19). The Stage I gate is not accepted. T-SI-22 and T-SI-23 are strict xfail placeholders (`api/tests/unit/test_stage_i_signoff.py:16`, `:26`; `docs/XFAIL_REGISTER.md:146-147`, HELD). Static count: 69 `pytest.mark.xfail` markers under `api/tests` (grep, not run). Earlier numbers in `status.md` belong to an older revision and were not re-run.
19. **Working tree is dirty.** `api/app/db/extensions.py` is modified and uncommitted (`git status`). Untracked: `api/app/stage_g/`, two F04 test files, `web/tc3-timing.mjs`. None are in the cited set. This review applies to `878205d`.

Open finding count: **19**.

## 7. Statement

This is a **DRAFT** local review. It is not a sign-off and it does not close I04. It records what was read, the open findings, and the live prerequisites still missing.

Independent sign-off for **T-SI-22 and T-SI-23 is pending** from a genuine independent reviewer, who is not the author and not the team that built the work (`docs/TASK_REGISTER.md:82`). No sign-off has been written, and none should be inferred from this draft.
