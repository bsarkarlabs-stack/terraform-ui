---
name: engineering-standard
description: The one engineering quality standard for every developer on the SBE platform, regular or senior: architecture, data, AWS, Terraform, MCP, Git, secure handling, errors, accessibility, testing, Definition of Done and rejection rules. Use before any implementation, before every commit, and whenever a Phase Team Lead or the Senior Tech Lead reviews work.
---

# Engineering standard (mandatory for every developer)

This skill is the single standard. It applies in full to developer-01, developer-02, senior-developer-01 to 05 and
senior-reliability-developer. Seniority changes the scope of work and the mentoring duties. It never lowers the bar.
Do not copy this text into an agent definition. Agent definitions reference this file.

The detailed procedures stay in their own skills. This file says which skill governs each area and what must hold.

## 1. Architecture and conventions

- Approved stack only: Next.js App Router with server-side API access, React, TypeScript; FastAPI, Pydantic v2,
  SQLAlchemy 2.0 Core, Alembic, PostgreSQL 16, Docker Compose, SSE, MCP. No new framework, service, queue or AI
  provider. A new dependency is added only when the phase file names it, pinned exactly.
- Every REST route and every MCP tool is project-scoped. A non-member gets 404, a role without the permission gets 403.
  The check is enforced in FastAPI. The UI is never the only check.
- Domain rules live in `api/app/domain/`. Routes stay thin. Detail: `python-backend`, `fullstack-developer`.
- Keep the current UI design. Reuse `components/ui`. Do not change a visual design without an approved defect.
- No hard-coded model names in code or agent files.

## 2. Data, migrations and integration

- Add a migration only with the next free number after the current head. Never edit an applied revision. Keep one
  head. Detail: `postgresql-alembic`.
- The runtime uses the application role. Migrations use the migration role.
- Audit and event tables are append-only.
- Anything that touches the database is tested on PostgreSQL, not only with mocks.

## 3. AWS, Terraform, MCP and Git

- AWS: read-only discovery. The client calls Describe, List and Get on an allowlisted operation set only. A test
  proves a refusal. No account IDs, ARNs or real credentials in code or fixtures; the placeholder `123456789012` is
  for tests only. Detail: `aws-read-only-discovery`.
- Terraform: the platform never runs `terraform apply`, never runs `terraform` from discovery code, and never changes
  `sbe-terraform-source`. The `.terraform.lock.hcl` file is never modified or deleted by tools. Detail:
  `terraform-validation`.
- MCP: the shared token is never printed. Lease tokens are not shown to the model. Detail: `mcp-cursor-tools`.
- Git: commit locally on your own branch. Never push, merge, rebase a shared branch, amend a shared commit, use a
  bare `git stash`, or force a worktree removal. Detail: `git-worktree-workflow`.

## 4. Secure development and secret handling

- No secret, token, password, account ID, ARN or real credential in code, fixtures, logs, test output, screenshots or
  commits. Test-only values only.
- Secrets are referenced, never returned in responses, MCP output, logs, Terraform source or ordinary database rows.
  Detail: `devsecops-review`.
- No authentication bypass, debug login, role switch or test-only branch in application code. Test identities come
  from a test compose override.
- Inputs are bounded. A validation input over a hard limit is rejected with a structured error. Data used for
  validation is never silently truncated. A display limit states that it is a display limit.
- Dev ports bind to 127.0.0.1. API docs are on only when `APP_ENV=local`.
- The secret scan runs on the staged files before every commit.

## 5. Error handling

- Errors use the existing FastAPI error shape. Field errors, conflicts and permission errors are consistent.
- No stack trace, SQL text, file path, internal identifier or raw upstream message reaches a response or a log that
  leaves the server.
- Every page has loading, empty, error and success states. Error text is readable by a user.
- Live updates (SSE) reconnect with `Last-Event-ID`. A duplicate event is applied once. Background refresh replaces a
  full page reload.

## 6. Accessibility and responsive design

- Every page touched passes an axe scan for WCAG A and AA with no serious or critical violation.
- Forms have visible labels, keyboard operation, and a visible focus state. Colour is never the only signal.
- At 390 px width the page does not scroll sideways. A wide table scrolls inside its own labelled container.

## 7. Testing and quality gates

- Every change has a targeted test that asserts the behaviour. Acceptance IDs from the phase file are quoted in the
  test name or a comment. Detail: `testing-base`.
- Do not hide a race with a sleep. Wait on a visible condition, or fix the state the race depends on.
- Never weaken, remove or loosen an assertion to make a test pass. A failing test is reported with its first error line.
- API gates for touched files: `ruff check`, `ruff format --check`, `mypy`, and the targeted `pytest` run.
- Web gates for touched files: `npm run lint`, `npx tsc --noEmit`, `npm test`. Run `npm run build` when routing or
  configuration changes. Browser tests run for any page change.
- The full PostgreSQL suite runs once per release candidate, not per commit.
- Report exact results. Do not claim a pass that you did not see.

## 8. Definition of Done (every task, every developer)

1. The acceptance tests named in the task exist and pass. On PostgreSQL where the database is touched.
2. The quality gates in section 7 pass for every touched file.
3. The secret scan is clean. No `.env`, state, plan, real `tfvars`, screenshot or `test-results` file is committed.
4. Only owned files changed. A scope deviation is reported to the Phase Team Lead, not done silently.
5. One local commit on your branch, written from a message file, with the trailer
   `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
6. A report to the Phase Team Lead: branch, commit SHA, files, exact test results, open items and limitations.
7. Documentation changed only when the task names it.

## 9. Review and rejection (Phase Team Leads and the Senior Tech Lead)

Reject a change, with the file, the rule and the required fix, when any of these holds:
- a file outside the ownership list is changed;
- a test is missing, is weakened, or asserts nothing about the behaviour;
- a secret, token, account ID or ARN appears in the diff;
- a REST route or MCP tool has no project scope check, or a check is only in the UI;
- a migration edits an applied revision, or creates a second head;
- an input has no size bound, or an over-limit input is truncated silently;
- an error path leaks internal detail;
- a page touched has a serious or critical axe violation, or scrolls sideways at 390 px;
- a result is claimed as passed without the output;
- a new dependency, service or model name is introduced that the phase file does not name.

A rejected change goes back to the owning developer with the findings. The same bar applies to a senior developer's
work. A rejection judges the change, not the person.

## 10. Senior responsibilities (in addition, not instead)

- Senior developers may draft architecture options, debug complex or intermittent failures, review other developers'
  changes, and write handover notes.
- A decision that changes architecture, scope, security or acceptance goes to the Senior Tech Lead. It is not made
  inside a task.
