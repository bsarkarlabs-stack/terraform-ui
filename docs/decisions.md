# Decisions log

Each decision is recorded once, with the date and who decided. Changing one needs a new entry that supersedes the old one.

| Date | Decision | Decided by |
|---|---|---|
| 2026-12-28 | Browser portal first; Cursor extension later (PLAN_REVIEW Q1) | Owner |
| 2026-12-28 | Source repository on GitHub, if the Bitbucket migration is approved (Q2) | Owner |
| 2026-12-28 | UAT: policy-based auto-apply after clean plan. SBE client and production: mandatory human approval (Q3) | Owner |
| 2026-12-28 | GitHub Free plan. Branch protection and environment reviewers are not used now; the portal enforces approval and conflict checks (Q4) | Owner |
| 2026-12-28 | Initial workspace: separate disposable Git clone per request, on the owner's laptop (Q5) | Owner |
| 2026-12-28 | Stack: Next.js + FastAPI + PostgreSQL + Docker Compose (Q6) | Owner |
| 2026-12-28 | Dashboard first, with mock data. Live UAT data and account IDs deferred until the M0 inputs are provided | Owner |
| 2026-12-28 | Conflict check blocks and reports; it never overrides automatically (PLAN_REVIEW section 3, item 5) | Owner |
| 2026-12-28 | Apply workflow lives in a separate automation repository; the apply role trusts only its `main` branch | Owner |
| 2026-12-28 | Migrations use Alembic (SQLAlchemy 2.x), not hand-written SQL files | Owner |

## Open

- Lock file format for Python: `requirements.lock` (pip-tools) or `uv.lock`
- Node version pin for `web/` (`.nvmrc`); Docker image currently uses `node:24-slim`
- Automation repository name
- Inputs for M0: Terraform source location, UAT account and VPC details, Cursor plan
- Whether `CLAUDE.md` should be created (`/init`)
