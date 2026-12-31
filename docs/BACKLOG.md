> Historical packets. Current assignments: [TASK_REGISTER.md](TASK_REGISTER.md). Deferred tests: [TESTING_BACKLOG.md](TESTING_BACKLOG.md).

# Gap work packets (from Kavya Rao's static review at 3a7e01f; unverified until tested)

Only the integrator edits `api/app/main.py`.

| # | Work | Tasks | Writer | Exclusive paths | State |
|---|---|---|---|---|---|
| P1 | Benign fixture source script, non-root boot | B07, I01 | nikhil-banerjee | scripts/, docker-compose.yml, api/Dockerfile | queued |
| P2 | Lifecycle states and new tables incl. runs | F, G | arjun-nair | api/app/domain/request_state.py, api/app/db/schema.py, api/migrations/versions/0010* | queued |
| P3 | Per-request stack and base binding | E03 | priya-iyer | api/app/services/request_queue.py, workspace.py | after MCP fixes |
| P9 | Session credential transport (E23-1) and per-call session verification | E01 | priya-iyer | api/app/mcp_server.py, services/agent_session_auth.py | queued, security |
| P4 | Offline validator and runner | F02, F03 | omkar-gupta | validator/, api/app/services/validator_runner.py | in progress |
| P5 | Pre-init, feedback, retry, local branch | F01, F04, F05 | karan-malhotra | api/app/services/validation.py, local_promotion.py, routers/validation_api.py | after P2, P3, P4 |
| P6 | SG and subnet forms, inventory selectors | A02, D03 | ananya-reddy | api/app/registry/catalog_policy.py, routers/subnets.py, web forms and catalog | queued |
| P7 | Validation UI; simulated plan/approval/apply | F06, G01-G04 | dev-patel | services/runs.py, routers/runs_api.py, web requests and deployments | after P2, P5 |
| P8 | Connection test, activation, disconnect | K03-K05 | sana-khan | routers/project_admin_api.py, web onboarding, ManageForms | queued |
| P10 | GitHub and Bitbucket source adapters on local Git (N04) | N04 | kabir-joshi (verifier aman-singh) | new adapter module under api/app/integrations | queued after N03 |

## Deferred product decisions (last)

| # | Item | Owner of the decision | State |
|---|---|---|---|
| B-A01-1 | The `/settings` route (owner placeholder page, marked Mock data) has no sidebar link. It stays a route only, behind no visible nav item, until the flag decision in D-035 is made. Re-link only with a flag. | Product (PM) | open, not closed |
| B-A01-2 | `shortTime()` in web/lib/inventory-view.ts drops the timezone of stored times on request pages. D04 inventory uses a UTC label (`utcTime`); request pages still need the same decision. | PM with Neha Verma | open, not closed |
| B-C02-1 | The `/api/events` proxy answers 400 for a malformed `Last-Event-ID` or `last_event_id` (D-040). EventSource does not retry a non-200, so a page that ever sends one stops live updates for good. The client builds only numeric cursors today (web/lib/live-events.ts). Decide whether a bad cursor should drop to a no-cursor stream with a visible notice, or stay 400 with a client guard. Do not change D-040 without a decision. | Product (PM) with Isha Kapoor | open, not closed |

- **B-B01-2 (D-042 scope, 2026-12-31):** `test_m6_4_app_user_update_path_still_works` in `api/tests/db/test_m6_users_update_column_grant.py` is a placeholder (`raise AssertionError("unreachable")`). No runtime user-update route exists. It is not in the T-B01 wording and is gated, not passed. Add a real route test when a user-update route is built.
