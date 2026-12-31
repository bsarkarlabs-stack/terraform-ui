# Local verification

When to run what: D-030 and [the testing backlog](../TESTING_BACKLOG.md). Laptop 2 commands: [its plan](../LAPTOP_2_DEVELOPMENT_PLAN.md), section 5.

Start Docker Desktop if `docker version` shows no server, then wait until it does.
`.env` is git-ignored; copy `.env.example` and set random local values. Never print them.

Use compose project names starting `sbe-aarav`. Do not touch other projects, containers or volumes.

| Check | Command (repository root) |
|---|---|
| API tests on PostgreSQL 16 | `docker compose -p sbe-aarav --profile test run --rm --build tests` |
| Web unit, lint, types, build | in `web/`: `npm ci`, `npm test`, `npm run lint`, `npx tsc --noEmit`, `npm run build` |
| Acceptance stack | `docker compose -p sbe-e2e... up -d --build` on free ports, see `api/tests/e2e/stack.py` |
| Browser (mandatory, desktop) | in `web/`: `npx playwright test --project=desktop` against that stack (`E2E_BASE_URL`). Collect every desktop test. |
| Browser (optional, out of scope) | `--project=mobile` and `--project=mobile-acceptance` (D-026). Not required for current-release acceptance. |

Record command, SHA or task-file hashes (D-037), counts, skips with reasons and exit code. A missing tool is a failed or pending check. Task VERIFIED does not require the full suite; the full suite stays a milestone gate.

## Compose boot and restart (T-B07)

Developer (Nikhil) owns the code and these steps. The container steps are run by the QA runner (Aman), not by the developer. The developer's host check is `api/tests/unit/test_stage_b07_compose_boot.py` only; it does not prove boot or restart.

Prerequisites, once per worktree (never overwrite an existing `.env`):

1. `docker version` shows a server. Start Docker Desktop if not.
2. If `.env` is absent: `cp .env.example .env`, then set random local values for `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `APP_DB_PASSWORD` and `SBE_MCP_TOKEN`. Never print them.
3. `bash scripts/make-mock-source.sh` builds the git-ignored `.mock-source/` from the benign fixture.
4. `mkdir -p work/_validation`.
5. Pick free host ports (default 3000 and 8000 may belong to another project). Check first, then use them in every command below: `netstat -ano | grep -E ":(18100|13100) "` must print nothing. Set `API_HOST_PORT=18100` and `WEB_HOST_PORT=13100`.

Fresh project, run from the repository root (project `sbe-aarav-b07`, its own containers, network and volumes):

    export API_HOST_PORT=18100 WEB_HOST_PORT=13100
    docker compose -p sbe-aarav-b07 up -d --build
    docker compose -p sbe-aarav-b07 ps -a --format "table {{.Service}}\t{{.State}}\t{{.Health}}\t{{.ExitCode}}"

Expected: `db`, `api`, `web` healthy; `validator` running; `migrate` exited with code 0; no `tests` container (profile `test`, not started).
Then, through the container: `docker compose -p sbe-aarav-b07 exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select version_num from alembic_version"'` returns one row, `0021_merge_bind_stack_deps` (the head recorded in B01; compare with the repository head if it moved). `select count(*) from requests where code in ('req-0101','req-0202','req-0303')` returns 3.
`curl -fsS http://127.0.0.1:18100/health` and `curl -fsS -o /dev/null -w "%{http_code}" http://127.0.0.1:13100/` both return 200.
`curl -fsS http://127.0.0.1:18100/api/v1/projects/proj-demo/requests/req-0101` returns the seeded request.

Record before the restart: the state of `req-0101` and `select count(*) from request_events e join requests r on r.id = e.request_id where r.code = 'req-0101'`. Record the container IDs of every other Compose project (`docker ps --format "{{.ID}} {{.Label \"com.docker.compose.project\"}} {{.Names}}"`, excluding `sbe-aarav-b07`).

Restart of the owned API and web containers (history and pending work must survive):

    docker compose -p sbe-aarav-b07 restart api web
    docker compose -p sbe-aarav-b07 ps -a --format "table {{.Service}}\t{{.State}}\t{{.Health}}\t{{.ExitCode}}"

Expected: `api` and `web` healthy again; the request state and event count are identical to the record; the same `curl` checks return 200.

Idempotent re-run of the one-shot migration and seed (no duplicates, no data loss):

    docker compose -p sbe-aarav-b07 up -d

Expected: `migrate` runs again and exits 0; `select count(*) from requests where code in (...)` still 3; `select count(*) from projects where slug in ('proj-demo','proj-other')` still 2; the event count is unchanged.

Unrelated projects: the container IDs of other Compose projects recorded above must be unchanged.

Stop only this project's containers, keeping its volumes: `docker compose -p sbe-aarav-b07 stop`. Volumes and other projects are never removed or pruned here.

Fresh-start failure check (only when a fix to boot is in question): read `docker compose -p sbe-aarav-b07 logs migrate` and `logs api`. A connection refused from `migrate` on a first start means the database health check passed too early.

## Targeted tests (agents)
Use your own project `sbe-aarav-<first-name>`, and `stop` only that project afterwards:

    docker compose -p sbe-aarav-<name> --profile test run --rm tests sh -c "git config --global --add safe.directory /srv/repo && pip install -q -r requirements-dev.txt && pytest -q --tb=short -p no:cacheprovider <selectors>"

The repository is mounted read-only at /srv/repo. In Git Bash set MSYS_NO_PATHCONV=1.

## Concurrency (11.6 GB host, ~1 GB free observed)
At most one full suite plus two test-running agents; read-only agents may be added. No image build during a browser run.
