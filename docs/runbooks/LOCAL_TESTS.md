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

## Targeted tests (agents)
Use your own project `sbe-aarav-<first-name>`, and `stop` only that project afterwards:

    docker compose -p sbe-aarav-<name> --profile test run --rm tests sh -c "git config --global --add safe.directory /srv/repo && pip install -q -r requirements-dev.txt && pytest -q --tb=short -p no:cacheprovider <selectors>"

The repository is mounted read-only at /srv/repo. In Git Bash set MSYS_NO_PATHCONV=1.

## Concurrency (11.6 GB host, ~1 GB free observed)
At most one full suite plus two test-running agents; read-only agents may be added. No image build during a browser run.
