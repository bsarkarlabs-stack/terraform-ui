# Phase 02c: Stage C frontend integration (plan)

Status: **planned, not started.** Starts automatically after Stage B acceptance tests pass (owner instruction, 28 Dec 2026). Stops and reports only for a real blocker or a security-sensitive decision.
Depends on: Stage B (phase [02b](02b-stage-b-backend.md)): B.3 APIs, B.6 recovery, B.7 SSE, B.8 audit.
Source: architecture section 4 (dashboard-first page map), section 17 (Stage B design).

## Rules for this phase

- Web keeps the Stage A design system and page structure. Change data sources, not the look, unless a state is missing.
- The browser never talks to the API directly. Server components call the API over the Compose network (`API_BASE_URL`). Live updates go through a Next.js route handler that proxies the SSE stream, so the browser needs only the web origin.
- No identity is sent from the browser. The API resolves the identity on the server (local test identity in Stage C).
- Pages for integrations that do not exist yet show a clear "pending (stage X)" state. They never show mock success.
- No change to `sbe-terraform-source`. No AWS calls. No GitHub Actions. No deployments.
- Status is updated in `status.md` after each sub-stage.

## Page-by-page target (from Stage A to Stage C)

| Page | Stage A | Stage C target | Backend it needs | State |
|---|---|---|---|---|
| Dashboard `/` | Mock KPIs and lists | Live counts and recent requests from the DB; SSE refresh | B.3 list endpoints, B.7 SSE | Connected |
| Projects `/projects` | Mock list | DB list; create project form | `GET/POST /api/v1/projects` | Connected |
| Project overview `/projects/[id]` | Mock | DB project and counts | `GET /api/v1/projects/{id}` | Connected |
| Project settings `/projects/[id]/settings` | Session-only form | Saved to DB (name, description, policy label) | `PATCH /api/v1/projects/{id}`, `project_settings` table (new revision) | Connected |
| AWS accounts `/accounts` | Mock | DB list; add reference (name, environment, opaque reference) | `GET/POST .../aws-accounts` | Connected (no AWS call; "not verified" status) |
| Environments `/environments` | Mock | DB targets and environment labels | `GET .../targets` | Connected |
| Resource catalog `/catalog`, `/catalog/[type]` | Live from API | Keep; add "temporary" prompt notice | Existing catalog API | Connected |
| New change `/requests/new` | Form without submit | Submit enabled; POST creates a request (origin `dashboard`) | `POST .../requests` with Idempotency-Key | Connected |
| Change requests `/requests` | Mock list | DB list with state filter, live updates | `GET .../requests` | Connected |
| Request detail `/requests/[code]` | Mock | DB detail and history | `GET .../requests/{code}`, `.../history` | Connected |
| Diff `/requests/[code]/diff` | Mock diff | Real diff from code revision (or "no code yet") | `GET .../requests/{code}/diff` | Connected (reads work folder file) |
| Plan `/requests/[code]/plan` | Mock plan | "Plan not available: Stage M4" state; no buttons | none | Pending (M4) |
| Inventory `/inventory` | Mock | Stays mock, labelled, with "discovery pending (I-2)" | none | Pending (I-2) |
| Deployments `/deployments` | Mock | "Pending (M5)" state; request-level history only | none | Pending (M5) |
| Integrations `/integrations` | MCP check | MCP status from DB agents and sessions; others pending | `GET .../agents` | Partly connected |
| Secrets `/secrets` | Mock references | Reference list from DB when `secret_references` exists; otherwise pending | later revision | Pending |
| Users and roles `/users` | Static text | DB memberships (read); add membership (admin) | `GET/POST .../members` | Connected (no invitation flow; D2) |
| Audit `/audit` | Mock | DB events with filters; 403 for non-auditors | `GET .../audit` | Connected |
| Not found and error pages | Static | Real 404 from API; error state on API failure | — | Connected |

## C.0 Plan and contracts

- [ ] C0-1 Contract document `docs/design/api-contract.md`: every endpoint used by the web, request and response shapes, error shapes (`{error, message}`), status codes.
- [ ] C0-2 TypeScript types for each response in `web/lib/api/types.ts`, written by hand from the Pydantic schemas (no code generator, keeps it simple). Test: a contract test compares field names with the OpenAPI JSON of the running API (local only).
- [ ] C0-3 Migration `0003_stage_c_settings` only if needed: `project_settings` (non-secret settings jsonb). `secret_references` only when its page gets a real list.

Dependencies: Stage B complete.

## C.1 Server data layer

- [ ] C1-1 `web/lib/api/client.ts`: server-only fetch wrapper with `API_BASE_URL`, timeout, no-store cache, mapping of 401, 403, 404, 409, 5xx to typed results.
- [ ] C1-2 `web/lib/api/*.ts` per resource (projects, targets, requests, audit, members). No mock imports in these files.
- [ ] C1-3 Error boundaries: API unreachable shows the error state with a retry link; no stack traces or raw messages from the API.

Dependencies: C.0.

## C.2 Projects and switching

- [ ] C2-1 Project switcher reads `GET /api/v1/projects` (only projects the identity is a member of).
- [ ] C2-2 Project URL rule kept (`?project=` and `/projects/[id]`); unknown or unauthorized project shows the 404 page (same response as the API).
- [ ] C2-3 Create project form (name, slug, description). Slug unique; error shown inline for duplicate slug (409).
- [ ] C2-4 Project settings form saves to the API; success message; validation errors from the API shown per field.

Dependencies: B.3 projects endpoints, C.1.

## C.3 Connections and targets

- [ ] C3-1 AWS accounts list and add form (reference only; the form refuses anything that looks like a 12-digit account ID or an ARN).
- [ ] C3-2 Repository connections list and add form (repo reference, default branch; no credential value).
- [ ] C3-3 Targets list (environment, region label, branch) from the DB, read-only for non-admins.

Dependencies: B.3 connections endpoints.

## C.4 Requests: submit, list, detail, history

- [ ] C4-1 New change page: target and resource type from the API, the form values from the catalog, submit with an Idempotency-Key (generated per submit attempt, reused on retry of the same attempt).
- [ ] C4-2 Success state links to the new request; duplicate key returns the same request; identical open input shows the existing code.
- [ ] C4-3 Requests list with state filter, server-side pagination (page size 25), empty state.
- [ ] C4-4 Request detail: configuration, state, origin, creator, timestamps, lease holder (never the token), history table.

Dependencies: B.3 requests endpoints.

## C.5 Diff and code changes

- [ ] C5-1 Diff page reads the latest code revision: changed files list and unified diff (read from the work folder by the API, size-limited, secrets redacted by pattern).
- [ ] C5-2 "No code yet" empty state when the request has no revision; "claim in progress" state when a lease is active.
- [ ] C5-3 The diff view says the change was made by the Cursor Agent (origin and attempt number shown), never by the platform.

Dependencies: B.3 diff endpoint, B.4 submit path.

## C.6 Live updates (SSE)

- [ ] C6-1 Next route handler `web/app/api/events/route.ts` proxies `GET /api/v1/projects/{id}/events/stream` (forwards `Last-Event-ID`, streams bytes, closes when the client leaves).
- [ ] C6-2 Client component (`EventSource`) on the dashboard, requests list and request detail: on an event, router refresh of the server data (no full page reload, no manual refresh).
- [ ] C6-3 Reconnect: the browser resends `Last-Event-ID`; a visible "live" or "reconnecting" status in the header.
- [ ] C6-4 Project switch closes the old stream and opens the new one.

Dependencies: B.7 SSE, C.1.

## C.7 Users, permissions, audit

- [ ] C7-1 Users page lists project members and roles from the API (the identity is the local test user until D2).
- [ ] C7-2 Add membership form (admin only; role from the fixed list; user must exist; no invitation email).
- [ ] C7-3 Audit page: filters (action, outcome, request code, date range), pagination, 403 state for users who are neither admin nor auditor.

Dependencies: B.2 RBAC, B.8 audit.

## C.8 States everywhere

- [ ] C8-1 Loading: skeleton for every list and detail page (Suspense boundaries kept).
- [ ] C8-2 Empty: each list has an empty state with the next step.
- [ ] C8-3 Error: API unreachable, 5xx and 403 each have a distinct message with no internal detail.
- [ ] C8-4 Success: a short confirmation after create, save and add actions.

## C.9 Pending integrations (shown, not faked)

| Item | Shown as | Stage |
|---|---|---|
| AWS discovery and inventory | "Pending: read-only AWS discovery (I-2)" | Later (M0) |
| Plan and approval | "Pending: plan review (M4) and approval (M5)" | M4, M5 |
| Deployments and workflow runs | "Pending: GitHub Actions (M5)" | M5 |
| Identity provider login | "Local test identity (D2 pending)" in the header | D2 |
| Background Cursor agent | "Manual Cursor IDE only" in the agent panel | Later |
| Secrets store | "Pending: secret references (later revision)" | Later |

## C.10 Testing (end to end in a browser)

Tools: Playwright with Microsoft Edge (already used in the review scripts). Tests run against the local stack.

| ID | Scenario | Pass condition |
|---|---|---|
| T-C1 | Create a project, change its settings, reload | Values persist |
| T-C2 | Project isolation: open another project's URL | 404 page; API returns the same response |
| T-C3 | Submit a dashboard request from the New change form | Request in the list within 2 s, no manual refresh |
| T-C4 | Cursor side (MCP client script) claims the request | Dashboard status changes live (SSE) |
| T-C5 | Cursor side submits a diff | Diff page shows the changed files and the diff |
| T-C6 | Duplicate submit with the same Idempotency-Key | Same request, no second row |
| T-C7 | Stop the API for 20 s, start it again | Dashboard shows "reconnecting", then recovers; missed events appear |
| T-C8 | Audit page as a non-auditor | 403 state |
| T-C9 | Audit page as an auditor | Events shown, filters work |
| T-C10 | All pages: loading, empty and error states | Each state visible at least once in the test run |
| T-C11 | Axe accessibility scan on all connected pages (desktop and 390 px) | 0 violations |
| T-C12 | Mobile width: no page-level horizontal scroll | Pass |
| T-C13 | Screenshots of every connected page, looked at by the assistant | Stored in `work/screenshots/` (git-ignored) |
| T-C14 | Pending integration pages show the pending state, with no mock success | Pass |

## Owner additions (28 Dec 2026, approved; these are part of Stage C)

| # | Requirement | Where it is done |
|---|---|---|
| A1 | Test Dashboard-origin and Cursor-origin request workflows with a simulated MCP client (no real Cursor connection yet) | C10 tests T-C15, T-C16 (scripts in `api/tests/e2e/`, driven by the MCP client SDK) |
| A2 | Persistent create and modify resource requests | C4-1 (operation `create` or `modify`); API from B.3 |
| A3 | Connect existing validation endpoints (subnet validation first) to the forms | C4-1, C9-1 (`POST /api/v1/subnets/validate` and the generic form validation) |
| A4 | Remove misleading mock inventory; explicit pending state until discovery exists | C9-2 (inventory shows "Pending: read-only AWS discovery (I-2)" and no resource rows) |
| A5 | Prepare inventory UI for Terraform-defined, deployed, not-deployed, unmanaged, pending and unverified states (labels and filters only, no data) | C9-3 (typed status enum and empty states; no fake rows) |
| A6 | Project-level authorization on all frontend server routes, mutations, SSE proxies and diff access | C1-4 (every server call passes the project id; the API checks membership; tests T-C17) |
| A7 | Diffs size-limited, securely referenced and sanitized before exposure | C5-1 (API side: max 200 KB shown, path must be inside the work folder, secret-pattern redaction; tests T-C18) |
| A8 | Live request and agent status, duplicate event handling and reconnect recovery | C6-5 (client drops events with an id already seen; reconnect resumes with `Last-Event-ID`; test T-C7 extended) |
| A9 | Simulated agent connectivity clearly separate from real Cursor connectivity | C9-4 (a visible badge "Simulated agent (test client)" vs "Cursor IDE (manual)"; origin field `simulated` is not allowed for real Cursor) |
| A10 | Simple, existing architecture | No new service, no Redis, no new framework |

### New tasks from A1 to A9

- [ ] C1-4 Server route guard: each server component, route handler and mutation carries the project id and the identity is resolved by the API; a 403 or 404 from the API is shown as the not-found page or the forbidden state, never the data.
- [ ] C4-5 Modify request form: target resource selection from inventory is not available yet (I-2), so modify takes a resource reference typed by the user, validated by the API as a reference name only.
- [ ] C5-4 Diff access route: `GET /api/v1/projects/{id}/requests/{code}/diff` checks membership and that the revision belongs to the request and the project before reading any file.
- [ ] C6-5 Event handling: each SSE event carries its id; the client keeps the last 200 ids and ignores repeats; reconnect sends the last id.
- [ ] C9-1 Subnet form: calls the existing subnet validation endpoint for field errors (server side), and the generic form uses the catalog form definition.
- [ ] C9-2 Inventory page: explicit pending state, no mock rows, no "Terraform managed" labels.
- [ ] C9-3 Inventory status vocabulary: `terraform_defined`, `deployed`, `not_deployed`, `unmanaged`, `pending`, `unverified` (UI labels and filters; empty until discovery).
- [ ] C9-4 Agent source label: `dashboard`, `cursor_manual`, `simulated_agent`. The simulated label is shown in every place an agent is named.
- [ ] C10-5 Test T-C15 (dashboard-origin workflow via the simulated MCP client), T-C16 (Cursor-origin workflow via the same client, created by `create_request`), T-C17 (cross-project access blocked on every server route: list, detail, diff, SSE, mutation), T-C18 (diff size limit and redaction).

## Reconciliation (29 Dec 2026, owner request): every requirement mapped to a task

Status key: Done, In progress, Pending (stage), Not started. Each Stage A page has either a Stage C task or an explicit pending-integration state.

### Stage A pages (all 18 plus the catalog and not-found pages)

| Page | Task(s) | Status |
|---|---|---|
| Dashboard `/` (KPIs, targets, recent requests, runs) | C4-6 (live KPIs from API), C6-2 (refresh on events) | Not started |
| Projects `/projects`, overview `/projects/[id]` | C2-1, C2-2, C2-3 (create, platform admin only) | Not started (C2-3 approved 29 Dec) |
| Project settings `/projects/[id]/settings` | C2-4 (PATCH, persistent name, description, policy label) | API done; UI not started |
| AWS accounts `/accounts` | C3-1 (list, add reference) | API done; UI not started |
| Environments `/environments` | C3-3 (targets read-only; admins edit later) | Not started |
| Resource catalog `/catalog`, `/catalog/[type]`, `/catalog/subnet` | Existing live catalog; prompt builder marked temporary (C4-7) | Connected (keep UI) |
| New change `/requests/new` | C4-1, C4-2, C4-5 (create and modify forms, persistent submit) | Not started |
| Change requests `/requests` | C4-3 (paging, state filter), C6 (live) | API done; UI not started |
| Request detail `/requests/[id]` | C4-4 (configuration, history, lease holder, origin) | API done; UI not started |
| Diff `/requests/[id]/diff` | C5-1 to C5-3 | API done; UI not started |
| Plan `/requests/[id]/plan` | "Pending: plan review (M4)" (C9) | Pending (M4) |
| Inventory `/inventory` | C9-2, C9-3 (pending state, status vocabulary, no rows) | Not started |
| Deployments `/deployments` | "Pending: GitHub Actions (M5)" (C9) | Pending (M5) |
| Integrations `/integrations` (MCP, agents, sessions) | C9-4 (agent source labels), agents list from API | Not started |
| Secrets `/secrets` | "Pending: secret references (later revision)" (C9) | Pending |
| Users and roles `/users` | C7-1 (members list), C7-2 (add, change role, remove; admin only) | API done; UI not started |
| Audit `/audit` | C7-3 (filters, paging, 403 state) | API done; UI not started |
| Not found and error pages | C8-3, C1-3 | Not started |

### Owner requirements (29 Dec)

| Requirement | Covered by |
|---|---|
| Dashboard KPIs from the database | C4-6 |
| Persistent project settings | C2-4 (API done: `PATCH /projects/{slug}`) |
| Account and repository configuration | C3-1, C3-2 (API done for references; UI pending) |
| Create and modify resource forms | C4-1 (create), C4-5 (modify by typed reference) |
| Backend validation | C9-1 (subnet endpoint and generic form errors from the API) |
| Both request origins (dashboard and Cursor) | Dashboard origin: C4-1 to C4-4. Cursor origin: C10-5 (T-C16, simulated MCP client), origin label in C4-4 and C9-4 |
| Agent status | C9-4, Integrations page |
| Code diffs | C5-1 to C5-4 |
| Audit logs | C7-3 |
| RBAC | C1-4, C2-3, C7-2 (API enforces every rule; UI only hides controls) |
| SSE updates | C6-1 to C6-5 |

### New tasks from this reconciliation

- [ ] C4-6 Dashboard KPIs (counts by state, open requests, agent status, last events) from the API. Refresh on SSE events.
- [ ] C4-7 Make the persistent request workflow the primary path: `/requests/new` submits to the API, and the catalog page links to it. The prompt builder stays on the catalog page, labelled "Temporary: copy a prompt for Cursor". It is not the way a request is created.
- [ ] C2-5 Create project page (platform admin only; others get the forbidden state, and the button is hidden).
- [ ] C7-4 Members page: add, change role, remove, with the last-admin rule shown as an error.

## Dependency order

1. Stage B complete (B.1 to B.9, acceptance tests pass).
2. C.0 contracts.
3. C.1 data layer.
4. C.2 projects, C.3 connections (in parallel after C.1).
5. C.4 requests and C.5 diff.
6. C.6 SSE (needs C.4 pages).
7. C.7 users and audit.
8. C.8 states, C.9 pending pages.
9. C.10 browser tests, then screenshot review (T-C13).

## Blockers and decisions that stop Stage C

- Any change to who may create projects or members (security-sensitive): stop and ask.
- Any real AWS, GitHub or Cursor call from the web: out of scope, stop and ask.
- A failing acceptance test that needs a design change: stop and report.
