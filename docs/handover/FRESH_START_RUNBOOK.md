# Fresh start runbook

How to start development from a clean checkout of this branch, with the exact commands the repo supports.

Base: `int/project-2` at `009b7cebc0b752334d6edc0860735347254e8b32`. This branch (`dev-33/fresh-start-runbook`) adds only this file.

Every command below was checked against the repo at the base commit. Each step is marked with how it was checked:

- **Ran**: run on the reference Windows 11 machine at the base commit, with the exit status and result noted.
- **Config only**: `docker compose config` was run (no containers started).
- **Not run**: written from the repo files; not executed. Marked "owner timing" where the owner has to decide when to run it.

Paths are relative to the repo root unless stated. Windows commands use the `.venv/Scripts/` layout that `CLAUDE.md` uses. They run in Git Bash or PowerShell.

---

## 0. Get a clean checkout

```
git clone <origin URL> terraform-ui
cd terraform-ui
git switch dev-33/fresh-start-runbook
git ls-files --eol db/init/10-app-role.sh api/tests/e2e/db-init/10-app-role.sh
```

- The branch is local-only until the owner pushes it. A fresh clone needs the owner's push first (this task did not push).
- The last command must show `w/lf` for both files. `.gitattributes` sets `*.sh text eol=lf`. A CRLF copy of `10-app-role.sh` makes Postgres fail with `/bin/sh^M: bad interpreter`, so the `sbe_app` role is never created (see the comment in `docker-compose.e2e.yml`). **Ran** (`w/lf` on this worktree).

Local secrets go in `.env`, which is git-ignored:

```
cp .env.example .env
```

Then set real local values for `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `APP_DB_PASSWORD` and `SBE_MCP_TOKEN`. `.env.example` holds placeholders (`change-me-local-only`, `<value>`). The runbook does not supply values. Never commit `.env`.

---

## 1. Prerequisites

| Tool | Version | Source in repo | Check |
|---|---|---|---|
| Python | 3.12.x | `api/pyproject.toml` (`requires-python >=3.12`), `api/Dockerfile` (`python:3.12-slim`) | `py -3.12 --version` (reference machine: 3.12.10) |
| Node.js | **24.x** (provisional) | `web/.nvmrc` = `24`, `web/Dockerfile` (`node:24-slim`), `docs/decisions.md` (provisional, 2026-12-28) | `node --version` must start with `v24` |
| npm | ships with Node | `web/package-lock.json` | `npm --version` (reference: 11.21.3) |
| Docker Desktop | running | `docker-compose*.yml` | `docker info` (reference: 29.6.2) |
| Docker Compose | v2 or later | `docker compose` | `docker compose version` (reference: v5.3.1) |
| PostgreSQL | 16 (container only) | `docker-compose.yml` (`postgres:16-alpine`) | No local install. The `db` service runs in Compose and publishes no host port. |
| Git | any recent | | |
| Git Bash | for `bash scripts/*.sh` | `scripts/make-mock-source.sh` | `bash --version` |
| Microsoft Edge | only for Playwright (owner timing) | `web/playwright.config.ts` (`channel: "msedge"`) | |

Node 26 is installed on the reference machine. **Install a Node 24.x line before any `web/` step.** The repo does not prescribe a tool; any Node 24 install works (for example nvm-windows: `nvm install 24`, `nvm use 24`). The `web/` steps below were run on Node 26.15.1 only. Re-run them on Node 24 before the owner's sign-off. The Node line is an owner decision, not yet final (`docs/decisions.md`).

Optional: Terraform, for `bash scripts/check-hcl.sh`. That script reads `TERRAFORM` or `terraform` from PATH. It is not part of the steps below.

---

## 2. API virtualenv and dependencies

From the repo root:

```
cd api
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
```

- `requirements-dev.txt` starts with `-r requirements.txt`, so the runtime pins install too. Install `requirements-dev.txt` for every local check. The Docker image installs `requirements.txt` only.
- All pins are exact. The lock-file format is an open owner decision (comment at the top of `api/requirements.txt`). Do not add a lock file here.

**Ran**: exit 0 on Python 3.12.10.

---

## 3. Web dependencies

From the repo root:

```
cd web
npm ci
```

`npm ci` installs exactly what `web/package-lock.json` pins. Use `npm ci`, not `npm install`, so the lock file is not changed. **Ran** on Node 26.15.1 (exit 0). Re-run on Node 24 (see section 1).

---

## 4. Checks (unit tests, ruff, mypy, alembic)

### 4a. API (run from `api/`, after section 2)

| Check | Command | Result at base commit (reference machine) |
|---|---|---|
| Unit tests | `.venv/Scripts/python -m pytest tests/unit` | **Ran**: 1100 passed, 3 skipped (symlink and shutil platform skips on Windows) |
| Default suite | `.venv/Scripts/python -m pytest` | **Ran**: 1159 passed, 424 skipped, 3 xfailed, **3 failed** (see below) |
| Ruff lint | `.venv/Scripts/python -m ruff check app tests migrations` | **Ran**: All checks passed |
| Ruff lint (repo form, `CLAUDE.md`) | from the repo root: `api/.venv/Scripts/python -m ruff check api` | **Ran**: exit 0 |
| Ruff format | `.venv/Scripts/python -m ruff format --check .` | **Ran**: 233 files already formatted |
| Mypy (strict, `app/`) | `.venv/Scripts/python -m mypy` | **Ran**: Success, no issues in 82 source files |
| Alembic heads | `.venv/Scripts/alembic.exe heads` | **Ran**: one head, `0008_db_composite_fks (head)` |

Notes:

- `pytest` reads its config from `api/pyproject.toml`, so run it from `api/`. The `CLAUDE.md` form `api/.venv/Scripts/python -m pytest api/tests` from the root was not run here.
- Default pytest does not start Docker. Database tests skip unless `TEST_OWNER_DATABASE_URL` and `TEST_APP_DATABASE_URL` are set (section 6b). Acceptance tests in `tests/e2e` skip unless `SBE_E2E=1` (section 5b).
- **Known failures at this base (not environment):** `tests/contract/test_mcp_endpoint.py::test_exposed_tools_are_exactly_the_reviewed_set`, `tests/contract/test_mcp_tools.py::test_submit_reads_the_change_from_the_clone_and_commits_nothing`, and `tests/contract/test_web_api_contract.py::test_c0_02_every_web_field_is_in_the_openapi_schema`. The last one reports web fields (for example `projects` POST `name`/`slug`/`description`, agents `busy`) that the OpenAPI schema does not have. Record them in `status.md` and do not treat them as an install problem.
- Alembic heads needs no database. `alembic check`, `upgrade` and `downgrade` need `DATABASE_URL_MIGRATE` and a running Postgres. Run those through the test service in section 6b.
- `ruff check .` run from `api/` did not finish on the loaded reference machine in one attempt (it was killed). The narrower forms above finished in about 15 seconds. If `ruff check .` stalls, use the narrower form. Do not record it as a pass.

### 4b. Web (run from `web/`, after section 3)

| Check | Command | Result at base commit (Node 26) |
|---|---|---|
| Unit tests (Vitest) | `npm test` | **Ran**: 46 files, 450 tests passed |
| Lint | `npm run lint` | **Ran**: exit 0 |
| Production build | `npm run build` | **Ran**: exit 0 |
| Playwright test list | `npx playwright test --list` | **Ran**: 219 tests in 37 files. Listing needs no running stack. |

Playwright browser tests are section 6c (owner timing). `npm test` excludes `e2e/` (`web/vitest.config.ts`).

---

## 5. Docker stacks

Compose files: `docker-compose.yml` (laptop stack, services `db`, `migrate`, `api`, `web`), `docker-compose.e2e.yml` (acceptance override), `docker-compose.test.yml` (test override, service `tests`). Verified with `docker compose config --services` and `docker compose config --format json` (**Config only**; no containers started by this task).

### 5a. Laptop stack (project `sbe-platform`, ports 3000 and 8000)

Prerequisite: `.env` exists (section 0). Compose refuses to start when `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` or `APP_DB_PASSWORD` is missing. Create the mock Terraform source the API mounts read-only:

```
bash scripts/make-mock-source.sh
```

**Ran**: creates `.mock-source/` (git-ignored), one commit.

Start from the repo root:

```
docker compose up -d --build
docker compose ps
```

- `migrate` runs `alembic upgrade head && python -m app.seed` once, then exits. `api` waits for it.
- Web: `http://127.0.0.1:3000/`. API health: `http://127.0.0.1:8000/health` (the route is in `api/app/main.py`).
- Stop: `docker compose down`. Keep the volume. `docker compose down -v` deletes the local database volume.

Status: **Config only**. The published ports were checked (api `127.0.0.1:8000`, web `127.0.0.1:3000`). Not started by this task.

### 5b. Acceptance stack (project `sbe-e2e`, ports 13000 and 18000)

This stack is test-only and never publishes 3000 or 8000. Preferred start, from `api/`:

```
cd api
.venv/Scripts/python -m tests.e2e.stack up --identity admin
```

`tests.e2e.stack up` runs `docker compose -p sbe-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait`, seeds the three test identities (`api/tests/e2e/seed_e2e_identities.sql`), and waits for `http://127.0.0.1:18000/health`. It sets fake local values for the database and MCP when they are not already set.

Other driver commands: `identity <requester|auditor|admin>`, `stop-api`, `start-api`, `outage-events`, `status`, `down` (keeps volumes; no `-v`).

The raw Compose form, from the repo root, starts the containers but does **not** seed the identities or wait for health. Use it only with `.env` set:

```
docker compose -p sbe-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build
```

Status: **Config only** (published ports `127.0.0.1:18000` for api and `127.0.0.1:13000` for web were checked). The driver's `up` was not run by this task.

Run the acceptance API tests only after the stack is up (**owner timing**), from `api/`:

```
SBE_E2E=1 .venv/Scripts/python -m pytest tests/e2e -ra
```

---

## 6. Database tests and browser tests (owner timing)

Do not run sections 6b and 6c until the owner says so.

### 6a. Correct command for the test service

**The command `docker compose --profile test run --rm tests` does not exist in this repo.** The Compose files have no `profiles:` keys. Running it returns `no such service: tests` (verified). The test service is in an override file, so the command must name both files:

```
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm tests
```

### 6b. Database tests (owner timing)

Command (from the repo root):

```
docker compose -f docker-compose.yml -f docker-compose.test.yml run --rm tests
```

What it does (from `docker-compose.test.yml`): starts `db` with no host port, then runs `pip install -q -r requirements-dev.txt && pytest -q` in the `tests` container, with `TEST_OWNER_DATABASE_URL` (owner role) and `TEST_APP_DATABASE_URL` (`sbe_app`) pointing at database `sbe_test`. The helper in `api/tests/_test_database.py` creates `sbe_test` when it is missing.

Needs: `.env` with `POSTGRES_*` and `APP_DB_PASSWORD`. Status: **Config only**. Not run.

### 6c. Playwright browser tests (owner timing)

Needs the acceptance stack from 5b to be running. Then, from `web/`:

```
npm run test:e2e
```

- The script is `playwright test` (`web/package.json`). The default base URL is `http://127.0.0.1:13000` (`web/playwright.config.ts`). Set `E2E_BASE_URL` to point at another stack.
- Browser is the installed Microsoft Edge (`channel: "msedge"`). No browser download step is in the repo.
- Stage E, F and K specs run only in the `stages` project: `npx playwright test --project=stages --grep @stage-e`.
- Status: test list verified (219 tests); not run.

---

## 7. Worktree removal and archive

- **Archive location:** `d:/github-bhupendralabs-slack-archive/worktree-docs/`. It exists on the reference machine. It holds `MANIFEST-v2-slice-*.txt` files and folders named after archived worktrees (`agent-*` and named folders). It is outside the repo. No file in the repo mentions it, so its contents were not checked against repo history.
- **Removal rule** (`.claude/tasks/ORCHESTRATION.md`, `.claude/skills/git-worktree-workflow/SKILL.md`): remove a worktree only after its branch is integrated or abandoned, and only with `git worktree remove`. Never force-remove a worktree. Never run `git worktree prune` without a dry run and the Tech Lead's review. A worktree with uncommitted or unintegrated work is never removed.
- Worktrees live under `.claude/worktrees/` and are git-ignored.

Nothing was removed by this task.

---

## 8. Known gaps before the first full run

1. Three contract tests fail at the base commit (section 4a). Fix them or record them in `status.md`.
2. The Node line is provisional (Node 24). Node 26 is what the reference machine has.
3. The web checks in section 4b ran on Node 26 only.
4. Docker stacks (5a, 5b) and DB and browser tests (6b, 6c) were not run by this task.
5. The Python lock-file format is still an owner decision (`api/requirements.txt` comment).
