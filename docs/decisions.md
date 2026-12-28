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

## Provisional (easy defaults, reversible, owner may change)

| Date | Default | Why provisional |
|---|---|---|
| 2026-12-28 | Node 24 pinned in `web/.nvmrc` and Docker image | Owner has not chosen the Node line |
| 2026-12-28 | `CLAUDE.md` created as a short index to status.md and the rules | Owner did not ask for it explicitly; easy to remove |
| 2026-12-28 | Proxy-based 404 for unknown mock request IDs (`web/proxy.ts`) | Temporary; replaced by an API lookup later |

## Owner statements, recorded for the plan (not yet final decisions)

| Date | Statement | Status |
|---|---|---|
| 2026-12-28 | Terraform source clone lives in its own repo (`sbe-terraform-source`) because the source changes for every project | Repo created; import waits for I-1 |
| 2026-12-28 | The Cursor AI model is chosen by the owner inside Cursor's settings, not in this repo | Owner decision, recorded here only as a rule |
| 2026-12-28 | Flow: from the UI, Cursor generates the Terraform change automatically; the backend validates it and pushes it to the SBE source repo (`sbe-terraform-source`) | Owner statement |
| 2026-12-28 | Changes go to a request branch and a PR; the sequence is plan, then approval, then apply (no direct push to `main`) | Owner confirmed (answers Q-A) |
| 2026-12-28 | Merge and apply rules follow Q3 (UAT policy-based auto-apply; SBE and production need human approval) | Owner confirmed in the flow statement (partly answers Q-B) |

## Deferred (not decided on purpose; see status.md section "Deferred")

- Python lock file format (pip-tools or uv). Current exact pins are used.
- Login method and project membership for the API (D2).
- Database models (D3).

## Open (owner input needed)

- Automation repository name (S2)
- M0 inputs: Terraform source location, UAT account and VPC details (read-only), Cursor plan and data-sharing permission (S3)
