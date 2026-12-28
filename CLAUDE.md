# CLAUDE.md: SBE AI Terraform Platform

Read first, in this order:
1. [status.md](status.md): what is done, what is pending, what is deferred
2. [docs/decisions.md](docs/decisions.md): owner decisions (do not change without a new entry)
3. [.claude/tasks/RULES.md](.claude/tasks/RULES.md): do and do-not list
4. The phase file for the current work in [.claude/tasks/](.claude/tasks/)
5. [.claude/tasks/ORCHESTRATION.md](.claude/tasks/ORCHESTRATION.md): multi-agent rules (leader, developers, worktrees, file ownership, test isolation). Agents: `.claude/agents/`.

## Working order (owner rule)

Update the planning `.md` first, then `status.md`, then wait for owner review before the next code step. Do not lock a decision the owner has not made.

## Layout

- `web/`: Next.js dashboard (mock data)
- `api/`: FastAPI service (mock registry, subnet validation, Alembic baseline)
- `docker-compose.yml`: db, api, web on localhost only (api: MCP at /mcp/ with SBE_MCP_TOKEN from .env; ./work and a local mock source mounted)
- `.cursor/`: project `mcp.json` (token by reference only) and the agent rules file`n- `scripts/`: `check-hcl.sh`; `make-mock-source.sh` (local mock Terraform repo); `build-provider-snapshot.sh` (AWS provider schema snapshot)
- `tests/fixtures/`: shared HCL fixtures; `scripts/check-hcl.sh` checks them
- `.claude/skills/`: project skills (python-backend, fullstack-developer, testing-base, terraform-validation, github-oidc-aws, portal-approval-and-conflict, mcp-cursor-tools)

## Commands

- Web: `cd web && npm test && npm run lint && npm run build`
- API: `api/.venv/Scripts/python -m pytest api/tests`, `ruff check api`, `mypy` (from `api/`)
- Stack: `docker compose up -d --build`

## Safety

- Mock phase: no live AWS, Git, GitHub or Cursor calls.
- Dev ports bind to 127.0.0.1 only. API docs are on only when `APP_ENV=local`.
- Never commit `.env`, `*.tfvars` with real values, state files or plans.
