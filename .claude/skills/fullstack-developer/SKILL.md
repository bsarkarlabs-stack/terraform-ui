---
name: fullstack-developer
description: Build and change the SBE Terraform platform as a full-stack app (Next.js + TypeScript web, FastAPI api, PostgreSQL, Docker Compose). Use for any UI page, API endpoint, DB migration, or test in this repo, and before running or claiming a change works.
---

# Full-stack developer rules for this repo

Stack (from PLAN_REVIEW.md section 4):
- `web/`: Next.js 16 (App Router), React 19, TypeScript, plain CSS in `app/globals.css`
- `api/`: FastAPI (Python 3.12), SQLAlchemy or SQL migrations, pydantic models, MCP endpoint later
- `db/`: PostgreSQL 16 via Docker Compose
- `tests/`: shared fixtures (HCL under `tests/fixtures/hcl/`)
- `scripts/`: repo-level checks (for example `scripts/check-hcl.sh`)

## Phase rule

Work follows `.claude/tasks/`. Before coding a task, read its phase file and the matching test IDs in `.claude/tasks/TEST_PLAN.md`. Do not start a task whose blocker is open. Mark status in the phase file when a test passes.

Current phase: dashboard-first (M1 UI with mock data). No live AWS, Git, GitHub, or Cursor calls until the owner says so.

## Next.js rules (this version has breaking changes)

- Read the bundled docs before writing Next code: `web/node_modules/next/dist/docs/`. The relevant pages are in `app/api-reference/file-conventions/` (dynamic routes, layout, page) and `app/api-reference/components/`.
- Dynamic route props are Promises: `params: Promise<...>`. Type them with `PageProps<'/route/[id]'>` and `await params`.
- Layouts use `LayoutProps<'/'>`.
- Pages that use state or event handlers need `"use client"` at the top.
- Do not use `next/font/google` in this repo. It fetches from the network at build time.
- Keep server components by default. Client components only for forms and the active nav link.

## TypeScript and tests

- Pure logic lives in `web/lib/` and must have a unit test next to it (`*.test.ts`), run with Vitest.
- Validation rules (CIDR, AZ, route table, naming) live in one place (`lib/subnet-validation.ts`) and are reused by the backend later. Do not copy them into components.
- Generated HCL must match the reference fixture. A test compares `SUBNET_MAIN_TF` with `tests/fixtures/hcl/valid-subnet/main.tf`.

## API rules (phase M1 onward)

- One router per domain: projects, targets, requests, approvals, audit.
- Every endpoint checks project membership (T1-07). Never trust a project, account, or repo ID from the browser; resolve it from the registry.
- Return 400 with field errors for invalid input, 403 for unauthorised, 404 for unknown IDs. Never 500 for bad input (test S-05).
- Write an audit event for every state change.
- Migrations are numbered SQL files in `db/migrations/`. Never edit an applied migration.

## Commands (run from the folder shown)

- Web install: `npm install` in `web/`
- Web dev: `npm run dev` in `web/`
- Web tests: `npm test` in `web/` (Vitest)
- Web lint and build: `npm run lint` then `npm run build` in `web/`
- HCL check: `bash scripts/check-hcl.sh` from repo root (needs terraform in PATH; in WSL it is at `~/.local/bin/terraform`)

## Definition of done for a UI change

1. Unit tests for new logic pass.
2. `npm run lint` and `npm run build` pass.
3. Page checked in the browser (`npm run dev`): empty state, error state, and happy path.
4. Mock banner still visible. No button implies a live deploy.
5. No secrets, real account IDs, or ARNs in code, fixtures, or screenshots.
6. Phase file updated with test IDs and result.

## Things not to do

- Do not add a database or API call to a page until the owner moves the phase.
- Do not add a dependency for something a few lines can do. Ask first if the package is large.
- Do not commit `node_modules/`, `.next/`, or `.env*` files.
