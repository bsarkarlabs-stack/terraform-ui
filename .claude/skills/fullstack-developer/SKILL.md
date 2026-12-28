
---
name: fullstack-developer
description: Build, maintain, debug and test the SBE platform as a full-stack application using Next.js, React, TypeScript, FastAPI, PostgreSQL and Docker Compose. Use for frontend development, UI/UX, API endpoints, database migrations, application security, performance optimization, testing and code reviews. Follow repository architecture and phase rules before implementing or claiming a change works.
---

# Full-stack developer rules for this repo

Act as a senior full-stack developer. Write clean, secure, reusable,
scalable and maintainable production-quality code.

Stack (from PLAN_REVIEW.md section 4):

- `web/`: Next.js 16 (App Router), React 19, TypeScript, plain CSS in `app/globals.css`
- `api/`: FastAPI (Python 3.12), SQLAlchemy or SQL migrations, Pydantic models, MCP endpoint later
- `db/`: PostgreSQL 16 via Docker Compose
- `tests/`: shared test fixtures
- `scripts/`: repo-level validation scripts

## Phase rule

- Work follows `.claude/tasks/`.
- Before coding, read the relevant phase file and matching test IDs in `.claude/tasks/TEST_PLAN.md`. Read `CLAUDE.md` if it exists; it does not exist in this repo yet, so ask the owner whether to create one (`/init`). Do not block on it.
- Understand existing architecture and implementation before making changes.
- Do not start a task whose blocker is open.
- Mark status in the phase file only when the corresponding test passes.

Current phase: dashboard-first (M1 UI with mock data). Step 1 (web UI, mock data) is built and pushed. Step 2 (`api/`, PostgreSQL, Docker Compose, live read-only VPC data) is next, once the owner gives M0 inputs.
No live AWS, Git, GitHub or Cursor calls until the owner says so.

## Repo layout (current and planned)

- `web/`: Next.js app (exists)
- `tests/fixtures/`: HCL and other shared fixtures (exists)
- `scripts/check-hcl.sh`: Terraform fmt and validate on fixtures (exists)
- `api/`: FastAPI service (exists; step 2 in progress)
- `api/migrations/`: Alembic revisions (planned, step 2)
- `docker-compose.yml`, `.env.example`: exist; Postgres, api and web services
- `docs/decisions.md`: decisions log (owner decisions go here)
- `.claude/`: tasks, skills; these are project documents, keep them current

## Environment on this machine

- Windows 11 with Node 26 and npm run in PowerShell. The `web/` commands run there.
- Terraform, git and gh run in WSL (`Ubuntu-24.04`). Repo path there is `/mnt/d/github-bhupendralabs-slack/terraform-ui`. Terraform is at `~/.local/bin/terraform` (1.9.8).
- Windows PowerShell 5.1 writes UTF-8 with a byte-order mark (BOM). A BOM breaks JSON files such as `package.json`. Write JSON with `[IO.File]::WriteAllText(path, text, (New-Object System.Text.UTF8Encoding($false)))`, or use the Write tool.
- Shell scripts (`*.sh`) must have LF line endings, or bash fails on `\r`.
- Pin the Node version you test with in `web/.nvmrc` once the owner chooses one (Node 26 is what is installed now; choose an LTS line before the first deploy).

## Development standards

- Follow SOLID, DRY, KISS and separation of concerns.
- Reuse existing components, utilities and design patterns.
- Keep business logic separate from UI components.
- Prefer simple solutions over unnecessary abstractions.
- Avoid hardcoded values, duplicate code and dead code.
- Preserve existing functionality and unrelated user changes.
- Verify installed package versions before using new APIs.
- Do not introduce breaking changes without approval.

## Next.js rules

- Read the bundled docs before writing Next.js code: `web/node_modules/next/dist/docs/`.
- Refer to `app/api-reference/file-conventions/` and `app/api-reference/components/`.
- Dynamic route props are Promises: `params: Promise<...>`.
- Type them with `PageProps<'/route/[id]'>` and `await params`.
- Layouts use `LayoutProps<'/'>`.
- Components using state or event handlers need `"use client"`.
- Keep Server Components by default.
- Use Client Components only when necessary.
- Do not use `next/font/google`.
- Avoid hydration errors and unnecessary re-renders.
- Cache Components (enabled in this version): a dynamic route that reads `params` or a client hook such as `usePathname` must either export `generateStaticParams` (for fixed mock IDs) or wrap the reading component in `<Suspense>`. Without one, `next build` fails with `CLIENT_HOOK_DYNAMIC` or `prerender-error`. The nav is wrapped in Suspense; `/requests/[id]` exports `generateStaticParams`.
- Route types (`PageProps`, `LayoutProps`) exist only after `npx next typegen` (or a build). Run it before `npx tsc --noEmit` on a fresh checkout, or the type check reports `Cannot find name 'PageProps'`.
- React Compiler lint (`react-hooks/preserve-manual-memoization`): do not wrap derived values in `useMemo` with dependencies that the compiler cannot keep stable. For cheap computations, compute them inline.
- Security headers (CSP, frame, referrer) must be set in `next.config.ts` before any non-mock deployment. Not yet set.

## UI/UX rules

- Build professional, modern and consistent interfaces.
- Follow existing colors, typography, spacing and layout patterns.
- Use reusable components for forms, buttons, tables and dialogs.
- Support desktop, tablet and mobile layouts.
- Ensure accessible labels, keyboard navigation and visible focus states.
- Handle loading, empty, error and success states where applicable.
- Display clear field-level validation messages.
- Prevent duplicate form submissions.
- Avoid unnecessary animations and UI dependencies.
- Do not redesign unrelated pages without approval.

## TypeScript and tests

- Use strict TypeScript and avoid unnecessary `any`.
- Pure logic lives in `web/lib/`.
- Add adjacent unit tests (`*.test.ts`) using Vitest.
- Vitest peer dependencies: `vitest` 5 requires `@types/node` `^22` or `>=24`. If `npm install` fails with `ERESOLVE`, fix the pin (as was done: `@types/node@^24`). Never use `--force` or `--legacy-peer-deps` to get past it silently; if used, say so in the summary.
- Component tests (React Testing Library and jsdom) are not set up. Add them with owner approval when interactive logic moves out of `lib/`.
- Centralize validation rules and shared utilities.
- Keep the HCL generator in one place. The frontend preview (`web/lib/subnet-hcl.ts`) and the backend generator must not diverge. Until the backend exists, the fixture drift test is the guard; once it exists, the backend is the source of truth and the frontend preview must come from it or be checked against the same fixture.
- Do not duplicate validation logic across components.
- Keep frontend and backend validation consistent.
- Test happy paths, invalid input and boundary conditions.
- Add regression tests when fixing bugs.
- Never weaken or remove valid tests to hide failures.

## API rules (phase M1 onward)

- One router per domain: projects, targets, requests, approvals, audit.
- Separate routers, business logic, database access and schemas.
- Use typed Pydantic request and response models.
- Every protected endpoint checks project membership (T1-07).
- Never trust a project, account or repo ID from the browser; resolve and authorize it using the server-side registry.
- Return 400 with field errors for invalid input, 403 for unauthorized access and 404 for unknown IDs.
- Never return 500 for bad input (test S-05).
- Use consistent API responses and centralized error handling.
- Write an audit event for every state change.
- Never expose internal errors or sensitive information.

## Database rules

- Decided (owner, 28 Dec 2026): migrations use Alembic with SQLAlchemy 2.x. Migration scripts live in `api/migrations/`, configured by `api/alembic.ini`. See `docs/decisions.md`.
- Never edit a revision that has been applied anywhere. Add a new revision instead.
- Every revision has a working `downgrade()` or an explicit note why it cannot be reversed.
- Connection string comes from the environment (`DATABASE_URL`), never from `alembic.ini`.
- Never edit an applied migration.
- Use parameterized queries or SQLAlchemy.
- Define appropriate constraints, relationships and indexes.
- Use transactions for related state changes.
- Avoid unnecessary queries and N+1 query problems.
- Maintain data integrity and prevent duplicate records.
- Do not perform destructive database operations without approval.

## Security and performance

- Follow OWASP application security principles.
- Enforce authentication and authorization on the backend.
- Validate and sanitize untrusted input.
- Prevent SQL injection, XSS, CSRF and broken access control.
- Never hardcode or expose credentials, tokens or secrets.
- Keep sensitive configuration server-side.
- Avoid unnecessary API requests and large client bundles.
- Measure performance before introducing optimizations.
- Do not bypass security controls to make functionality work.

## Backend tooling (step 2 onward)

Full Python rules (layout, pins, pytest, ruff, mypy, Docker) are in the `python-backend` skill. The summary:

- Python 3.12 virtualenv in `api/` (`api/.venv`, git-ignored). Dependencies pinned in a lock file (`requirements.lock` or `uv.lock`, decision recorded with the owner).
- Lint and types: `ruff` and `mypy` (strict on `api/app/`). Tests: `pytest` with `api/tests/unit`, `api/tests/contract`, `api/tests/integration`.
- Config from environment variables. `.env.example` holds placeholders only; `.env` is never committed.
- Docker Compose: health checks for `db` and `api`; only `web` and `api` expose host ports; no default passwords in committed files.
- Structured JSON logs. Never log request payloads that could contain secret references' values (test S-02). Errors return a stable JSON shape with no stack traces.
- Versioned API paths (`/api/v1/...`). Document each endpoint in the OpenAPI schema and keep the web client types in sync with it.

## Git and delivery

- One phase or one coherent change per commit. Commit messages end with the `Co-Authored-By` trailer the session asks for.
- Check after scaffolding that no nested `.git` directory was created inside `web/`.
- Confirm ignore rules before staging: `node_modules/`, `.next/`, `next-env.d.ts`, `.env*`, `*.tfstate`, `*.tfvars` (except `*.example`).
- Push only after the owner says so for that change.

## Debugging rules

- Reproduce the issue before implementing a fix.
- Inspect logs, errors and relevant source code.
- Identify the root cause instead of applying temporary fixes.
- Implement the smallest correct solution.
- Add regression tests and verify related functionality.

## Commands (run from the folder shown)

- Web install: `npm install` in `web/` when needed.
- Web dev: `npm run dev` in `web/`.
- Web tests: `npm test` in `web/` (Vitest).
- Web lint: `npm run lint` in `web/`.
- Web build: `npm run build` in `web/`.
- Route types: `npx next typegen` in `web/`, then `npx tsc --noEmit`.
- HCL check (WSL): `TERRAFORM=$HOME/.local/bin/terraform bash scripts/check-hcl.sh` from the repo root.
- Browser check: start `npm run dev` and open http://localhost:3000. Use the `/run` skill or the built-in browser to look at each changed page.
- Backend tests (step 2): `pytest api/tests` from the repo root once `api/` exists.
- Docker (step 2): `docker compose up --build` once `docker-compose.yml` exists.

Respect existing lockfiles and repository conventions.

## Definition of done

1. Acceptance criteria are satisfied.
2. Unit tests for new logic pass.
3. Relevant integration and regression tests pass.
4. `npm run lint` and `npm run build` pass.
5. UI checked in the browser: empty state, error state and happy path.
6. Mock banner remains visible during the mock phase.
7. No button implies a live deployment during the mock phase.
8. No secrets or sensitive identifiers in code, fixtures or screenshots.
9. Final changes reviewed for security and unintended modifications.
10. Phase file updated with verified test IDs and results.

Never claim a test, build or browser check passed unless it was actually verified.

## Things not to do

- Do not add database or API calls to pages until the owner moves the phase.
- Do not introduce unnecessary dependencies.
- Do not pull data directly from `lib/mock-data.ts` in new code paths beyond the current mock pages. Put reads behind a small data-access module (for example `web/lib/data/`) so the switch from mock to API touches one place.
- Do not add `dangerouslySetInnerHTML`, `eval`, or string-built HTML. React escaping is the XSS defence here.
- Ask before adding large packages or changing architecture.
- Do not modify unrelated files.
- Do not commit `node_modules/`, `.next/` or `.env*` files.
- Do not commit, push or perform live external operations without authorization.
- Do not perform infrastructure-specific work under this skill; use the appropriate specialist skill.
