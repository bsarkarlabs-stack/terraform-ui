# API contract for the web (Stage C.0)

Written from the live OpenAPI schema of the API (`/openapi.json`, served only when `APP_ENV=local`) and the routers in `api/app/routers/`. Stage C task C0-1.

Rules for every call:
- The browser never calls the API. Server components and route handlers call `API_BASE_URL` (Compose network). See the Stage C plan, rule 2.
- No identity is sent by the web. The API resolves the identity on the server (local test identity until D2).
- Every project-scoped call passes the project slug in the path. The API checks membership on every call (A6).
- The web never shows raw API error text. It shows a state chosen by status code (C8-3).

## Error shape

The API returns FastAPI's default error body: `{"detail": ...}`. The plan (C.0) suggested `{error, message}`.

**Decision (provisional, reversible):** keep `{"detail"}` for now. The web maps errors by status code only and never displays `detail`, so it does not matter for the UI. Changing the shape later is a single change in the API and in `web/lib/api/client.ts`. Recorded in `docs/decisions.md`.

| Status | Web state | Notes |
|---|---|---|
| 400 | Inline validation message (generic) | Body may contain field details; field errors are shown only where the form has them |
| 401 | Session required | Not expected with the local test identity |
| 403 | Forbidden state | Shown for audit without auditor role, and for actions the role cannot do |
| 404 | Not-found page | Same answer for unknown and unauthorized projects (C2-2) |
| 409 | Inline conflict message | Duplicate slug, duplicate idempotency key with different input |
| 422 | Treated as 400 by the web | Pydantic validation |
| 5xx, network error | Error state with retry | No internal detail (C8-3) |

## Endpoints in use (exist today)

| Method and path | Response | Used by |
|---|---|---|
| `GET /health` | `{status}` | Compose health check |
| `GET /api/v1/projects` | `ProjectOut[]` (`slug`, `name`, `role`) | Project switcher, projects list (C2-1) |
| `GET /api/v1/projects/{slug}` | `ProjectOut` | Project overview (C2-2) |
| `GET /api/v1/projects/{slug}/targets` | `TargetOut[]` (`key`, `label`, `environment`, `region_label`, `status`) | Environments, new change (C3-3) |
| `GET /api/v1/projects/{slug}/requests` | `RequestOut[]` (`code`, `state`, `origin`, `operation`, `resource_type`, `summary`, `target_key`, `created_at`) | Requests list (C4-3) |
| `POST /api/v1/projects/{slug}/requests` | `RequestOut`, 201. Body `CreateRequestIn` (`target_key`, `operation`, `resource_type`, `summary`, `configuration`). Header `Idempotency-Key` required | New change (C4-1, C4-2) |
| `GET /api/v1/projects/{slug}/requests/{code}` | `RequestDetailOut` = `RequestOut` + `history` (`HistoryOut[]`: `from_state`, `to_state`, `actor_type`, `actor_id`, `reason`, `at`) | Request detail (C4-4) |
| `GET /api/v1/projects/{slug}/audit` | `AuditOut[]` (`created_at`, `actor_id`, `action`, `outcome`, `target_type`, `target_id`, `detail`). Needs `read_audit` | Audit page (C7-3) |
| `GET /api/v1/projects/{slug}/agents` | `AgentOut[]` (`name`, `execution_mode`, `session_status`, `last_heartbeat_at`, `heartbeat_fresh`) | Integrations (C9-4) |
| `GET /api/v1/projects/{slug}/connections` | `{aws_accounts: AwsAccountOut[], repositories: RepositoryOut[]}` | Accounts, repositories (C3-1, C3-2) |
| `GET /api/v1/projects/{slug}/events/stream` | SSE. Header `Last-Event-ID` | Live updates (C6) |
| `GET /api/v1/catalog/resources` | `CatalogListOut` (`CatalogItemOut[]`) | Catalog |
| `GET /api/v1/catalog/resources/{resource_type}/form` | `ResourceFormOut` | Dynamic forms |
| `GET /api/v1/targets` | `TargetOut[]` (inventory router) | Legacy, kept |
| `GET /api/v1/targets/{target_id}/vpcs` | `VpcOut[]` | Subnet form |
| `POST /api/v1/subnets/validate` | `SubnetValidateResponse` (`valid`, `errors`). Body `SubnetValidateRequest` | Subnet form (C9-1) |

## Endpoints the web needs that do not exist yet

| Need | Plan task | Status | Security note |
|---|---|---|---|
| Diff of the latest code revision | C5-1, C5-4 | To add in C.5 | Membership check, revision must belong to the request and the project, path must stay inside the work folder, size limit 200 KB, secret redaction (A7) |
| Save project settings (`PATCH`) | C2-4 | To add in C.2 | Needs `manage_project` |
| Add AWS account reference | C3-1 | To add in C.3 | Reference only. Refuse 12-digit IDs and ARNs |
| Add repository reference | C3-2 | To add in C.3 | Reference only. No credential value |
| Create project | C2-3 | **Stop: owner decision** | Security-sensitive (Stage C blocker): who may create projects |
| Add member | C7-2 | **Stop: owner decision** | Security-sensitive (Stage C blocker): who may add members |
| Member list | C7-1 | To add in C.7 | Membership read |

## Pending integrations (no endpoint, shown as pending in the UI)

Inventory (I-2), plan (M4), approval and deployments (M5), secrets (later revision), background Cursor agent (later). See plan section C.9.

## Contract test

C0-2: `web/lib/api/types.ts` is written by hand. A contract test compares the field names in those types with the OpenAPI schema of the running API (local only, skipped when the API is not reachable).
