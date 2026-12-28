# Phase 02b: Stage B backend foundation

Source: architecture section 17 (owner's 7 mandatory requirements and the diagram).
Blocked by: nothing. Owner pilot decisions are in docs/decisions.md (Stage B section).
Status legend: see [README.md](README.md).

Revisions (28 Dec 2026, owner): keep Stage B simple. No separate worker service: the recovery loop runs inside the API. Two database roles only (`sbe_owner`, `sbe_app`). RLS evaluated and deferred. One schema revision, `0002_stage_b_schema`. Tables are the ones in docs/design/database.md section 3. Stage C starts automatically after Stage B acceptance tests pass ([02c](02c-stage-c-frontend-integration.md)).

Rules for this phase:
- Reuse the existing FastAPI code, the 7 MCP tools, the state machine, the lease rules and the request queue. Do not rebuild working parts.
- Each sub-stage ends with: tests run, status.md updated (done, partial, mock, pending, limitations, blockers), then the next sub-stage.
- No live AWS, no `terraform apply`, no changes to `sbe-terraform-source`, no GitHub Actions.
- No push to GitHub until the owner's Stage B review is complete.

## B.0 Documentation

- [x] Architecture section 17 written (requirements, diagram, components, DB, lifecycle, authz, SSE, interfaces, security, tests, out of scope)
- [x] docs/decisions.md Stage B section (owner decisions and provisional choices)
- [x] This phase file and README index entry
- [x] status.md updated

## B.1 Database

- [ ] SQLAlchemy 2.x models for: users, projects, project_memberships, target_memberships, aws_accounts, targets, repository_connections, requests, request_state_history, agent_sessions, jobs, leases, audit_events, event_history
- [ ] Alembic migration `0002` (owner role), with constraints: CHECK on state and roles, unique keys, partial unique indexes (one active lease per request, one active job per request), idempotency key unique per project
- [ ] Append-only enforcement: triggers reject UPDATE and DELETE on `request_state_history`, `event_history`, `audit_events`
- [ ] Runtime role `sbe_app` (created by `db/init` script; no DDL, no table ownership); grants in migration
- [ ] `migrate` service in Compose; `alembic upgrade`, `downgrade`, `upgrade` run and recorded
- [ ] Tests: T-B1-01 constraints, T-B1-02 append-only, T-B1-03 role has no DDL

## B.2 Authentication and authorization

- [ ] `SBE_AUTH_MODE=local_test` allowed only with `APP_ENV=local`; startup fails otherwise
- [ ] Identity is server-side configuration, never request headers; no identity means 401
- [ ] `oidc` mode reserved: returns 503
- [ ] Project roles (viewer, requester, approver, auditor, admin) and target grants
- [ ] Unknown or unauthorized project returns 404 and is audited
- [ ] Tests: T-B2-01 fail closed, T-B2-02 cross-project 404, T-B2-03 target grant, T-B2-04 audit read limited to admin and auditor

## B.3 Backend APIs

- [ ] `GET /api/v1/projects`, `GET /api/v1/projects/{id}`
- [ ] `GET /api/v1/projects/{id}/targets`, aws accounts, repository connections (read)
- [ ] `POST /api/v1/projects/{id}/requests` (Idempotency-Key header), `GET` list and detail, `GET .../history`
- [ ] `POST .../requests/{id}/retry` (Failed to Pending, requester or admin)
- [ ] `GET /api/v1/projects/{id}/agents`, `GET /api/v1/projects/{id}/audit` (admin or auditor)
- [ ] Interfaces only: `AwsInventoryReader`, `DeploymentResultReader`, `PlanReviewer`, `ApprovalGate`, `WorkflowDispatcher` with `NotConfigured` adapters
- [ ] Tests: T-B3-01 create is idempotent, T-B3-02 same key with different input is 409, T-B3-03 history order

## B.4 MCP server (extend, do not replace)

- [ ] Existing 7 tools keep their names and behaviour
- [ ] Storage moves from in-memory to PostgreSQL behind the same `RequestStore` interface (in-memory kept for unit tests)
- [ ] New tools: `get_project_context`, `register_agent`, `heartbeat`, `report_progress`, `create_request`
- [ ] Project authorization on every tool
- [ ] Atomic claim (compare-and-set plus lease insert in one transaction) and lease validation on every write
- [ ] Tests: T-B4-01 concurrent claims on PostgreSQL (exactly one winner), T-B4-02 tool scope refusal, T-B4-03 create_request origin is cursor

## B.5 Bidirectional workflow

- [ ] Web form path: dashboard form to persistent request to MCP to Cursor agent (API side ready; web wiring is D4, after Stage B)
- [ ] Cursor path: instruction to `create_request` to Cursor agent edits to diff visible in status and event feed
- [ ] Execution mode recorded per job; `BackgroundExecutor` reserved
- [ ] Tests: T-B5-01 both origins reach the same states, T-B5-02 manual mode recorded

## B.6 Reliability

- [ ] Background recovery loop in `worker` service: expire leases, close jobs, return requests to Pending, mark lost agent sessions
- [ ] Startup reconciliation in `api` (same function)
- [ ] Safe retries: idempotency keys on create; at most one active job per request
- [ ] Compose restart policies kept; worker health file
- [ ] Tests: T-B6-01 expired lease recovery, T-B6-02 restart recovery (state survives a new app instance), T-B6-03 retry does not duplicate a job

## B.7 Live synchronization

- [ ] `GET /api/v1/projects/{id}/events/stream` (SSE), authenticated and project-scoped
- [ ] Replay with `Last-Event-ID`; keep-alive comments
- [ ] Events: request.created, agent.connected, agent.lost, request.claimed, request.progress, request.diff_submitted, request.completed, request.failed, request.retry_queued, lease.expired
- [ ] Tests: T-B7-01 events for a full cycle, T-B7-02 reconnect replays missed events, T-B7-03 another project's events are not sent

## B.8 Security and audit

- [ ] Audit writes in the same transaction as each change; denials audited
- [ ] Payload allowlist for events and audit; no tokens, state, plans or patches
- [ ] Tests: T-B8-01 audit row per change, T-B8-02 no secret text in audit or events, T-B8-03 denied access audited

## B.9 Testing

- [ ] Test database on PostgreSQL 16 via test-only Compose override (127.0.0.1:5433)
- [ ] Pytest DB suite covers: concurrent claims, expired leases, restart recovery, SSE reconnect, unauthorized access, project isolation, both origins, idempotency, append-only
- [ ] Existing 118 pytest tests still pass; ruff and mypy strict clean
- [ ] Web checks unchanged (lint, tsc, Vitest, build)

## Test results

(Filled in at the end of each sub-stage, with date and output summary.)
