# Integration list (Laptop 1, branch dev)

Owner of `api/app/main.py` and `api/app/feature_flags.py`: Kavya Rao (sole writer). Every flag is switched on for the local stack with `SBE_FEATURE_FLAGS` (comma list; compose passes it through to the api container). Default in the repo: empty, so all flags are off. Outside `APP_ENV=local`/`test` only accepted features can be turned on.

Columns: feature | flag | router registered | UI page reachable | persisted | local walkthrough note.
"registered" = mounted in `create_app` (main.py). "UI reachable" = a web page calls the feature; the API gate is what really hides it.

| Feature | Flag | Router registered | UI page reachable | Persisted | Local walkthrough note |
|---|---|---|---|---|---|
| Write-only secret input (I03) | `secret_input` | yes (extensions) | yes, /secrets (flag-gated page) | PostgreSQL (references only; values never shown) | Set flag, open /secrets, add a reference; the value is not echoed back. |
| MCP token rotation (I03) | `token_rotation` | yes (extensions) | /secrets | PostgreSQL | Rotate, then the old token must answer 401. |
| Simulated connection tests (K03) | `connection_tests` | yes (extensions) | yes, /accounts ConnectionTests | simulated (no live call) | Results are labelled simulated. |
| Project activation (K04) | `project_activation` | yes (project_activation_api) | yes, /projects/[id]/activation | not checked | Needs a project; route 404 while off. |
| Dedicated EC2 pilot eligibility (H02) | `ec2_pilot` | yes, commit 53ff83d (per-route gate) | yes, /projects/[id]/ec2-pilot (page 404 while off) | none (read-only, synthetic facts) | Synthetic evidence only; no AWS call. |
| Private subnet pilot plan (H01) | `subnet_pilot` | yes (subnets.py route /subnets/pilot/plan, checks flag itself) | yes, SubnetForm pilot panel (web/components/subnet-pilot) | none (pure plan) | Route answers 404 while off. |
| Validation feedback panel (F06) | `validation_feedback` | n/a (UI only) | yes, request page panel (UI gate only) | via validation records | Flag only hides the panel; the API is not gated by it. |
| Read-only Cursor-side context (E02) | `cursor_context_panel` | yes, commit 53ff83d (router-level gate on mcp_context_api) | not checked | none (read only) | GET /api/v1/projects/{slug}/requests/{code}/cursor-context; 404 while off. |
| Saved plan and approval (G02) | `plan_and_approval` | n/a (no API gate) | yes, /requests/[id]/plan (UI gate only) | not checked | API is not gated by this flag; a gap to close before release. |
| Simulated apply and run timeline (G03) | `simulated_apply` | yes, commit 53ff83d (per-route gate) | yes, /requests/[id]/runs/[operationId] | simulated (no real apply) | Off answers 404 on runs and shared-sg pilot routes. |
| Background executor (J01) | `background_runs` | no (service only, not started by lifespan) | no | none | Not runnable from the app yet. |
| Company sign-in (J02) | `oidc_sign_in` | yes (extensions, identity_fake_api) | not checked | simulated identity | Dummy identity provider only; no real IdP. |
| Second client and offboarding (J02) | `client_lifecycle` | yes (extensions) | not checked | PostgreSQL | Dummy only. |
| Recovery timeline after simulated agent loss (E04) | `agent_recovery` | yes, commit 53ff83d (include-level gate) | no (panel component untracked, not on a page yet) | PostgreSQL (read only) | GET /api/v1/projects/{slug}/requests/{code}/recovery-timeline; 404 while off. |
| Onboarding disconnect (K05) | `onboarding_edit` | no (router file untracked; not in FEATURES yet) | not checked | PostgreSQL + audit | Pending: add flag and register once the router is committed. |

## Open integration items

- `onboarding_edit` (K05): flag missing from FEATURES and router not committed. `test_b02_default_deny::test_every_required_feature_is_defined` fails on the working tree only because of this.
- `projects_ec2_pilot_api` / `mcp_context_api` / `agents_api` / `runs_api`: registered at commit 53ff83d, verified only by collection-level tests (the full `create_app` import is blocked in this Windows environment by an Application Control policy on the `regex` DLL).
- `shared_sg_pilot` router (G03 pilot read endpoint): not registered; file is still untracked.
- `plan_and_approval` gates the web page only; the API has no flag check.
