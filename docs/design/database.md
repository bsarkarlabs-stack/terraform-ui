# Design: database (PostgreSQL 16 + SQLAlchemy 2.x Core + Alembic)

Status: **revised for simplicity (28 Dec 2026).** Owner: keep Stage B simple and modular, use the approved design with the minimum changes, and add tables only when a sub-stage needs them. No Redis, Kafka, Celery, separate worker microservice or separate AI API.
Related: [architecture section 17](../../SBE_AI_Terraform_Platform_Architecture.md), [docs/decisions.md](../decisions.md) (Stage B section), [phase 02b](../../.claude/tasks/02b-stage-b-backend.md).

## 1. Owner decisions that shape this design

- Local Docker PostgreSQL 16 for the pilot. Managed PostgreSQL for future production.
- Two database roles from local development onward: a migration (owner) role and an application role.
- No automatic audit deletion during the pilot. Audit read access: project admins and auditors.
- TLS and encryption at rest for production only.
- All Terraform code changes are made by the Cursor Agent. The database stores results (code revisions), never generated code.

## 2. Rules

1. **Project isolation.** Every business table has `project_id NOT NULL`. Child rows reference their parent with a composite foreign key `(parent_id, project_id)`, so a row cannot point at another project's row. Users are global; access comes from memberships.
2. **Append-only history.** `request_events`, `platform_events` and `audit_events` accept INSERT and SELECT only for the application role. A trigger rejects UPDATE and DELETE for every role.
3. **No secrets in rows.** Lease tokens are stored as SHA-256 digests. Account references are opaque names (no 12-digit account IDs, no ARNs). Diffs are files in the work folder; rows store the path and a SHA-256.
4. **Two roles.** `sbe_owner` runs migrations and owns the tables. `sbe_app` is used by the API: it owns nothing, has no DDL, and no DELETE on any table.
5. **Migrations only through Alembic.** Never edit an applied revision. Each revision passes `upgrade head`, `downgrade base`, `upgrade head`.
6. **Keys.** `uuid` primary keys (`gen_random_uuid()`). Human codes such as `req-0101` are separate unique columns.
7. **Timestamps** are `timestamptz` in UTC.
8. **Concurrency by database rules.** Claims and lease writes use a version check and partial unique indexes (section 4).
9. **One request = one transaction.** A state change, its request event, platform event and audit event commit together or not at all.
10. **Testing on real PostgreSQL 16**, never SQLite. A test-only Compose override publishes the database on `127.0.0.1:5433`.

## 3. Schema (Stage B, one revision: `0002_stage_b_schema`)

```mermaid
erDiagram
  USERS ||--o{ PROJECT_MEMBERSHIPS : "has"
  PROJECTS ||--o{ PROJECT_MEMBERSHIPS : "authorizes"
  PROJECTS ||--o{ AWS_ACCOUNTS : "connects"
  PROJECTS ||--o{ REPOSITORY_CONNECTIONS : "owns"
  PROJECTS ||--o{ TARGETS : "contains"
  AWS_ACCOUNTS ||--o{ TARGETS : "hosts"
  TARGETS ||--o{ TARGET_MEMBERSHIPS : "grants"
  USERS ||--o{ TARGET_MEMBERSHIPS : "receives"
  TARGETS ||--o{ STACKS : "deploys"
  REPOSITORY_CONNECTIONS ||--o{ STACKS : "sources"
  PROJECTS ||--o{ AGENTS : "registers"
  AGENTS ||--o{ AGENT_SESSIONS : "runs"
  PROJECTS ||--o{ REQUESTS : "owns"
  TARGETS ||--o{ REQUESTS : "receives"
  STACKS |o--o{ REQUESTS : "changes"
  REQUESTS ||--o{ REQUEST_EVENTS : "records"
  REQUESTS ||--o{ JOBS : "spawns"
  JOBS ||--o{ JOB_ATTEMPTS : "attempts"
  AGENT_SESSIONS |o--o{ JOB_ATTEMPTS : "executes"
  JOB_ATTEMPTS ||--o| LEASES : "holds"
  REQUESTS ||--o{ CODE_REVISIONS : "produces"
  PROJECTS ||--o{ PLATFORM_EVENTS : "publishes"
  PROJECTS ||--o{ AUDIT_EVENTS : "records"
  PROJECTS ||--o{ IDEMPOTENCY_RECORDS : "scopes"
```

Every table has `id` (uuid, unless noted), `created_at timestamptz NOT NULL DEFAULT now()`, and `project_id` unless it is global.

| Table | Key columns | Constraints and indexes |
|---|---|---|
| `users` (global) | login, display_name, status (`active`, `disabled`) | UNIQUE login; CHECK status |
| `projects` | slug (e.g. `proj-demo`), name, status (`active`, `archived`) | UNIQUE slug |
| `project_memberships` | user_id, role (`viewer`, `requester`, `approver`, `auditor`, `admin`) | UNIQUE (project_id, user_id) |
| `aws_accounts` | label, environment (`uat`, `staging`, `production`, `other`), account_ref (opaque), read_role_ref (name), connection_status (`unverified`, `verified`, `failed`), status | UNIQUE (project_id, label); UNIQUE (id, project_id) |
| `targets` | key (e.g. `unified-uat`), label, environment, region_label, branch, aws_account_id (nullable), state_key_ref (name only), status | UNIQUE (project_id, key); UNIQUE (id, project_id); composite FK to aws_accounts |
| `target_memberships` | target_id, user_id, role (same set as project roles) | UNIQUE (target_id, user_id); composite FK to targets |
| `repository_connections` | label, provider (`github`), repo_ref (owner/name), default_branch, credential_ref (name only), status | UNIQUE (project_id, label); UNIQUE (id, project_id) |
| `stacks` | target_id, repository_connection_id (nullable), source_dir, state_key_ref (name only), status | UNIQUE (project_id, target_id, source_dir); UNIQUE (id, project_id); composite FKs |
| `agents` | name (safe pattern, e.g. `cursor-owner`), principal_ref, status (`active`, `disabled`), registered_at | UNIQUE (project_id, name); UNIQUE (id, project_id) |
| `agent_sessions` | agent_id, execution_mode (`manual_ide`, `background_agent`), status (`active`, `lost`, `closed`), last_heartbeat_at, ended_at | Composite FK to agents; CHECK: ended_at set exactly when closed; index (project_id, status) |
| `requests` | code (unique, e.g. `req-0101`), origin (`dashboard`, `cursor`), execution_mode, operation (`create`, `modify`), resource_type, summary (≤200), configuration (JSONB), configuration_schema_version, stack_id (nullable), target_id, state (8 states), state_version, fencing_epoch, idempotency_key, input_hash (char 64), created_by_user_id, created_by_agent_id | UNIQUE (project_id, idempotency_key); UNIQUE (id, project_id); origin rule (below); partial unique (project_id, target_id, input_hash) WHERE state NOT IN ('Completed', 'Rejected'); index (project_id, state, created_at) |
| `request_events` (append-only) | id (bigint identity), request_id, from_state, to_state, actor_type (`user`, `agent`, `system`), actor_id, execution_mode, reason | Composite FK to requests; index (request_id, id) |
| `jobs` | request_id, kind (`code_change`), execution_mode, status (`queued`, `running`, `succeeded`, `failed`, `cancelled`), finished_at | Composite FK; CHECK: finished_at set exactly for finished statuses; partial unique (request_id) WHERE status IN ('queued', 'running') |
| `job_attempts` | job_id, request_id, attempt_no, agent_session_id (nullable), lease_epoch, status (`claimed`, `running`, `succeeded`, `failed`, `expired`, `released`, `cancelled`), heartbeat_at, ended_at, end_reason (short code) | UNIQUE (job_id, attempt_no); partial unique (job_id) WHERE status IN ('claimed', 'running'); composite FKs |
| `leases` | job_attempt_id, request_id, agent_session_id, fencing_epoch, token_digest (char 64), expires_at, released_at, release_reason | Partial unique (request_id) WHERE released_at IS NULL; UNIQUE (request_id, fencing_epoch); index (expires_at) WHERE released_at IS NULL |
| `code_revisions` | request_id, job_attempt_id (nullable), sequence, base_ref, changed_files (JSONB, paths only), diff_path, diff_sha256, validation_status (`not_run`, `passed`, `failed`) | UNIQUE (request_id, sequence) |
| `idempotency_records` | scope (`request.create`, `request.retry`, `mcp.claim`), key (≤128), request_hash (char 64), result_request_id (nullable) | UNIQUE (project_id, scope, key) |
| `platform_events` (append-only) | id (bigint identity; this is the SSE event id), event_type (fixed list), request_id, agent_session_id, job_attempt_id, actor_type, actor_id, payload (JSONB, allowlisted keys) | Index (project_id, id); CHECK payload size ≤ 2048 bytes; CHECK event_type list |
| `audit_events` (append-only) | id (bigint identity), project_id (nullable, only for denials of unknown projects), actor_type, actor_id, action, outcome (`allowed`, `denied`, `error`), target_type, target_id, request_id, detail (JSONB, allowlisted) | Index (project_id, created_at); CHECK outcome; CHECK detail size |

**Origin rule (CHECK on `requests`):** `(origin = 'dashboard' AND created_by_user_id IS NOT NULL) OR (origin = 'cursor' AND created_by_agent_id IS NOT NULL)`.

**Idempotency (corrected from the first draft):** the first draft's rule `(project, target, input_hash, active state)` cannot be a plain unique constraint and it blocked valid new requests. The corrected rules are:

1. Same `(project_id, idempotency_key)`: the existing request is returned if `input_hash` matches; a different hash returns 409.
2. Same `(project_id, target_id, input_hash)` while not Completed or Rejected: a new request with a different key returns 409 and names the existing code.

## 4. Claims, fencing, retries and recovery

**Claim (one transaction, in this order):**

1. `UPDATE requests SET state = 'Claimed', state_version = state_version + 1, fencing_epoch = fencing_epoch + 1 WHERE id = :id AND project_id = :pid AND state_version = :seen AND state IN ('Pending', 'NeedsCorrection')`. Zero rows means another claim won (409). The row lock serializes concurrent claims.
2. Reuse the open job (partial unique index) or insert one with status `queued`, then `running`.
3. Insert a `job_attempts` row: `attempt_no = max + 1`, `lease_epoch = new epoch`, status `claimed`.
4. Insert the `leases` row: token digest, epoch, `expires_at = now + TTL`.
5. Insert `request_events`, `platform_events` (`request.claimed`, `attempt.started`) and `audit_events`.

**Fencing.** Every agent write (diff submission, progress, heartbeat, release, fail) checks the caller's epoch against `requests.fencing_epoch` and the active lease. A stale agent whose lease was re-claimed has an old epoch and is refused.

**Expiry and lost agents (sweep, run by the API recovery loop every 15 seconds and once at startup):**

- Agent sessions with no heartbeat for `SBE_HEARTBEAT_TIMEOUT_SECONDS` (default 120) become `lost`, and their active leases expire at once (`agent_lost`).
- Expired active leases (found with `FOR UPDATE SKIP LOCKED`): lease released, attempt `expired`, job stays open (`queued`), request `Claimed` back to `Pending`, events and audit written in the same transaction, workspace folder removed.

**Retries.** A Failed request returns to Pending only through `POST .../retry` with an idempotency key. The failed job is closed, so the next claim opens a new job. A retry never creates a second open job or a second active lease.

**Request and lease lifecycle (owner direction, 29 Dec 2026; provisional until the implementation task below is done).**

1. Request state and lease are separate. The request state says where the change is (`Pending`, `Claimed`, `CodeReady`, `NeedsCorrection`, `Validated`, ...). The lease says which agent may work now. A lease never changes the request state by itself.
2. Claim: `Pending` (or an authorized `NeedsCorrection`) to `Claimed`, with a new lease and a new fencing epoch.
3. Submit: the diff is persisted (patch file, changed files, SHA-256) and recorded as a revision, then the request becomes `CodeReady`. Target rule: the coding lease closes in the same transaction. The attempt ends as `succeeded`, the job is not requeued, and the release reason is `submitted`. Current code keeps the lease open after submit. This is the open implementation task.
4. A `CodeReady` request has no open job while the target rule is in place. Its lease, once closed, cannot be used by anyone. Until then, an active lease on `CodeReady` may only repeat an allowed agent read, and a second submit is refused by the state machine.
5. Lease expiry on a `CodeReady` request: the request stays `CodeReady`. It is never rolled back to `Pending`. Revisions stay. Any open lease row for it is closed with reason `expired`, and no job is requeued.
6. Correction: `NeedsCorrection` to `Claimed` only through an authorized action. It creates a fresh lease with a higher fencing epoch. An old token and an old epoch are refused on every write.
7. Duplicate execution: at most one open job per request (the partial unique index). Stale agent actions fail with "no active lease" or a fencing error and write no state.

Implementation risk recorded for the open task: the store closes a lease on a `lease=None` write by setting the attempt to `released` and the job to `queued`. A submit that uses that path would requeue a `CodeReady` request. The submit close must use its own end reason and job status.

**Restart.** After an API or database restart, the startup sweep finds everything left open. Restart is tested (T-B6-02).

## 5. Row-Level Security: evaluated, deferred

Option A (chosen for Stage B): application checks plus composite foreign keys. Option B (RLS with a per-transaction `SET LOCAL app.project_id`) would catch a forgotten `WHERE project_id` later. It needs a context setting in every transaction, a separate policy path for the recovery sweep, and extra tests. The owner asked for simplicity, so RLS is not implemented now. It can be added as a later revision if the owner asks.

## 6. Roles and grants

| Role | Used by | Rights |
|---|---|---|
| `sbe_owner` (the Postgres admin user from `.env`) | `migrate` job | Owns tables, runs DDL |
| `sbe_app` | `api` (including the recovery loop) | SELECT, INSERT, UPDATE on mutable tables; SELECT, INSERT only on `request_events`, `platform_events`, `audit_events`; no DELETE; no DDL |

The `sbe_app` password is random, created by `db/init/10-app-role.sh` on a new volume. On the existing local volume, the same script is run once by hand. The password lives in `.env` (git-ignored).

## 7. Event types (fixed list)

`request.created`, `request.claimed`, `request.progress`, `request.diff_submitted`, `request.released`, `request.failed`, `request.retry_queued`, `job.created`, `attempt.started`, `attempt.finished`, `lease.expired`, `agent.connected`, `agent.closed`, `agent.lost`.

Heartbeats are not events. They update `agent_sessions.last_heartbeat_at` and `leases.expires_at` only. Progress events are throttled to one every 5 seconds per request.

## 8. Migration sequence

| Revision | Sub-stage | Contents | Acceptance |
|---|---|---|---|
| `0001_baseline` | done | Empty baseline | round trip passes |
| `0002_stage_b_schema` | B.1 | All tables in section 3, partial unique indexes, CHECKs, append-only triggers, grants for `sbe_app` | T-B1-01 to T-B1-06 |
| Later revisions | when a sub-stage needs them | `project_settings` and `secret_references` (when their API is built), RLS (only if the owner asks), plan and approval tables (M4, M5) | Not in Stage B |

Seed data (`app/seed.py`: demo projects, the local identity, demo targets, demo requests) is not a migration. It runs only when `APP_ENV=local` and `SBE_SEED_DEMO=1`, is idempotent, and runs in the `migrate` job after `alembic upgrade head`.

## 9. Acceptance tests (PostgreSQL 16)

| ID | Test | Expected |
|---|---|---|
| T-B1-01 | Request whose target belongs to another project | Rejected by composite FK |
| T-B1-02 | Duplicate `(project, idempotency_key)`; identical open input with a different key | Rejected; API returns the stored result or 409 |
| T-B1-03 | UPDATE and DELETE on the three append-only tables, as each role | Rejected |
| T-B1-04 | `sbe_app`: DDL and DELETE on any table | Rejected |
| T-B1-05 | `upgrade head`, `downgrade base`, `upgrade head` | Pass |
| T-B1-06 | Invalid state or role, origin without its actor, oversize payload, open job with finished_at | Rejected by CHECK |
| T-B4-01 | Ten concurrent claims on one request | Exactly one winner; one lease; one active attempt |
| DB-B6-01 | Stale agent write after re-claim | Refused (fencing) |
| DB-B6-02 | Agent with no heartbeat past the timeout | Marked lost; lease expired; request Pending |
| DB-B6-03 | API restart with an expired lease | Startup sweep recovers it |

The DB-B6 rows are design labels. The executable test IDs for Stage B.6 are T-B6-01 to T-B6-03 in `.claude/tasks/02b-stage-b-backend.md` (line 72), and `status.md` cites T-B6-04 to T-B6-11 for other tests. The old labels T-B6-04 to T-B6-06 were removed from this doc to avoid the clash. Test IDs T-B6-02 (line 119 above) is unchanged.

## 10. Open questions for the owner (do not block the local pilot)

1. Heartbeat timeout (120 seconds) and lease TTL (15 minutes): acceptable?
2. Retention review date before any production use.
3. Production TLS and encryption-at-rest requirements from the company or client.
