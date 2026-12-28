---
name: python-backend
description: Python backend rules for the SBE platform api/ (FastAPI, Pydantic v2, pytest, ruff, mypy, virtualenv, dependency pins, Docker image). Use when creating or changing anything under api/, adding a Python dependency, writing Python tests, or reviewing Python code.
---

# Python backend rules (api/)

Scope: the FastAPI service in `api/`. Frontend rules are in `fullstack-developer`. Test IDs and levels are in `testing-base` and `.claude/tasks/TEST_PLAN.md`.

## Versions and environment

- Python 3.12 (3.12.10 is installed on the Windows machine; WSL has 3.12.3). Do not write code that needs 3.13+.
- Virtualenv lives at `api/.venv` (git-ignored). Create it with `python -m venv api/.venv`. Never install packages into the global Python.
- Activate on Windows: `api\.venv\Scripts\activate`. In WSL: `source api/.venv/bin/activate`.
- Verify a package version before using its API. Do not rely on memory for FastAPI, Pydantic or Starlette behaviour; read the installed package or its docs.

## Dependencies

- Runtime deps in `api/requirements.txt`; dev/test deps in `api/requirements-dev.txt`. Both pinned with `==`.
- Every new dependency needs a reason in the commit message and owner approval if it is large (see `fullstack-developer`: no unnecessary dependencies).
- Lock file: the owner has an open decision between `requirements.lock` (pip-tools) and `uv.lock`. Until decided, keep exact pins in the two requirements files and do not claim the environment is locked.
- Upgrade one package at a time, run the full test suite, then commit.

Current pins are recorded in the two files; do not add a version range (`>=`, `~=`) to a runtime dependency.

## Project layout (api/)

```
api/
  app/
    main.py           # app factory, router registration, error handlers only
    config.py         # settings from environment variables (pydantic-settings if approved)
    routers/          # HTTP only: parse input, call a service, return a schema
    services/         # business logic, no FastAPI imports
    domain/           # pure rules: CIDR, subnet validation, state transitions
    schemas/          # Pydantic request and response models
    registry/         # project and target registry loader (YAML, placeholders only)
    adapters/         # AWS, Git, GitHub, MCP clients; none in step 2 mock phase
  tests/
    unit/             # domain and service tests, no network
    contract/         # OpenAPI and response shape tests
    integration/      # DB and HTTP tests (step 2 with Postgres)
  alembic.ini         # Alembic config; no connection string in this file
  migrations/         # Alembic env.py and revisions (step 2)
    env.py            # reads DATABASE_URL from the environment
    versions/
  requirements.txt
  requirements-dev.txt
  Dockerfile
```

## Database (SQLAlchemy 2.x + Alembic)

- Decided by the owner: Alembic for migrations, SQLAlchemy 2.x for access (`SQLAlchemy==2.0.59`, `alembic==1.16.5`, `psycopg[binary]==3.2.13`).
- Use the 2.0 typed style: `Mapped[...]` and `mapped_column(...)` in models; `select()` and `session.execute()`, not the legacy `Query` API.
- Sessions are created per request through a FastAPI dependency and closed in `finally`. No global session.
- Transactions: one unit of work per request. Related writes (request plus audit event) commit together or not at all.
- Models live in `app/db/models.py`; table names are plural snake_case; every table has a primary key, `created_at`, and the constraints that enforce the rules (for example unique request identity, FK to project and target).
- Migrations are reviewed before they run: `alembic upgrade head` against the local Postgres container, then `alembic downgrade -1` and `upgrade head` again, both must succeed.
- `alembic check` must report no drift between models and migrations before a commit that touches models.

Rules for layout:
- Routers never contain rules. Rules live in `domain/` so the browser preview and the API use the same logic (or the same fixtures; see `fullstack-developer`).
- Services take plain values, not `Request` objects.
- Read configuration once in `config.py`. No `os.environ` calls scattered in code.

## Pydantic and FastAPI

- Use Pydantic v2 models for every request and response. Use `Field` constraints (`min_length`, `max_length`, `pattern`) for input rules that are purely syntactic.
- Business rules (overlap, AZ in VPC, route table in VPC) go in `domain/`, not in the schema.
- Return 400 with field-level errors for invalid input (test S-05). Map domain errors to 400 in one exception handler in `main.py`.
- Return 403 for unauthorised project access, 404 for unknown IDs. Never a 500 for bad input.
- Never return stack traces or internal messages. Log them server-side with a request ID.
- Use `async def` only when the code awaits I/O. Blocking calls (boto3, subprocess) run in a threadpool or stay in a plain `def` endpoint.
- Set `response_model` explicitly on every endpoint. Keep the OpenAPI schema accurate; it is what the web client types follow.

## Security

- Auth and project membership are checked on the server for every endpoint except `/health` (T1-07). No endpoint trusts a project, account or repo ID from the request body without looking it up in the registry.
- No secrets in code, fixtures or logs. Use placeholders such as `FAKE_TOKEN_FOR_TEST`.
- Log request ID, route, status and duration. Do not log bodies, headers with `Authorization`, or anything that could hold a secret reference value (test S-02).
- Input paths and file names: never build a filesystem path from request data without a strict allow-list.
- Subprocess calls (terraform, git) take argument lists, never `shell=True` with user input.

## Testing

- `pytest` with the config in `api/pyproject.toml` (or `pytest.ini`): `testpaths = ["tests"]`, strict markers, `-ra`.
- Unit tests for every rule in `domain/`, including boundaries: `/15`, `/16`, `/28`, `/29`, the first and last address, leading zeros, empty input.
- Use `fastapi.testclient.TestClient` (or `httpx.AsyncClient`) for HTTP tests. No real AWS, no real network.
- Test IDs appear in test names, for example `test_T1_02_cidr_outside_vpc_is_rejected`.
- Use fixed dates and fake IDs (`vpc-0000test`). Use `pytest` fixtures for the registry, not module-level globals.
- Shared fixtures in `tests/fixtures/` at repo root, not copied into `api/tests`.
- A failing test is never deleted or skipped to get a green run. Record failures in the phase file.

Commands (from repo root, with venv active):
- Run tests: `pytest api/tests`
- Lint: `ruff check api`
- Format check: `ruff format --check api`
- Types: `mypy api/app` (strict once the code base is in place; start with `--strict` on `domain/` only if the full app is not yet typed)

## Ruff and mypy

- `ruff` handles lint and formatting. Do not add a second formatter.
- `mypy` in strict mode for `app/`. Do not add `# type: ignore` without a reason in the same line.
- No bare `except:`. Catch specific exceptions and re-raise with context when needed.
- No mutable default arguments. No global mutable state except the registry loaded once.

## Docker (step 2)

- Base image: `python:3.12-slim`, pinned by tag. Run as a non-root user.
- Install from `requirements.txt` only. Copy source after dependencies to keep the layer cache useful.
- No secrets in the image. Config comes from environment variables at run time.
- Health check calls `/health`. The container exposes the API port only.
- Docker Desktop must be running on Windows (the `docker` CLI is installed; check `docker info` before using compose).

## Things not to do

- Do not add a Python package without updating `requirements.txt` in the same commit.
- Do not import from `app/adapters` into `domain/`.
- Do not write SQL with string formatting. Use parameters (SQLAlchemy or driver placeholders). See `fullstack-developer` for the migration decision.
- Do not call AWS, Git or GitHub from tests, or from the mock phase at all.
- Do not write SQL migrations by hand in a new file; use `alembic revision` so the chain stays consistent.
