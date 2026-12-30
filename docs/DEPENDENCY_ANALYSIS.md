# Dependency analysis for work given to Laptop 2

Owner and only writer: Laptop 1. Policy: D-034 in [decisions.md](decisions.md). Method: imports between the files of each
candidate task and the files Laptop 1 is changing, checked on the working tree on 2026-12-30 at 14:50 and corrected at 15:00
after the alignment review.

## Rule before any assignment

A task goes to Laptop 2 only when every answer is yes. Otherwise it is split, or it waits.

1. Is every dependency finished and not being changed now?
2. Does Laptop 2 own every file it must edit?
3. Is each interface to Laptop 1 code written down as a contract?
4. Can Laptop 2 build and test it completely with its own Docker stack?
5. If other unfinished work is needed before users may see it, does it have a feature flag?

Laptop 1 repeats the check before opening each wave and writes the date here.

**16:28 recheck.** Wave 1 files are not in Laptop 1's current dirty C–F edits. FLAG-1 is PASS, so `extensions.py` and `db/extensions.py` are released. C03 is not closed: K01 uses `ProjectForms` and `ManageForms` and must not edit them. Wave 2 stays closed until its own conditions. I02-B stays closed until F04 and F05 are returned.

## Result

| Work | Depends on | Files shared with Laptop 1 | Decision |
|---|---|---|---|
| K01 onboarding | C01, B02 built | Two links. `ProjectForms.tsx` uses `withProject` from `web/lib/onboarding.ts`: fixed by C9. The wizard shows `ProjectForms` and `ManageForms`, which stay with Laptop 1 until C03 closes: K01 uses them without editing and puts new form parts in new files | **Wave 1**, with C9 |
| I03-A secrets modules | B02 built | None. New code files, plus the I03 test files and the secrets page. Its router is added in `extensions.py`, which Laptop 1 releases after FLAG-1 passes | **Wave 1**, first handover because G01 needs it |
| I02-A database role, TLS, migrations check | B02 built | Start-up call, already in `main.py` through `startup_checks.py` | **Wave 1** |
| I01-A Python lock and images | R03 built | None. Laptop 1 does not edit the Dockerfiles | **Wave 1** |
| GRD-1 component guardrail | none | None, new file | **Wave 1** |
| K02 mapping and stack list | K01, D01 built | Uses shared functions fixed by contract C6. Checked at 15:00: the active D04 edits do not change them | **Wave 2**, after K01 |
| K03 connection tests | K02, I03-A | None | **Wave 2**, behind `connection_tests` |
| PERF-01 scripts | working stack | None, new folder | **Wave 2** |
| I02-B two-process safety | F04, F05 | Tests `request_queue.py` and the claim code, which are changing now | **Wave 2**, opens after F04 and F05 are returned to Laptop 2 |
| K04 activation | K03, C03 | Project pages are part of C03 | **Wave 3**, behind `project_activation` |
| K05 edit and recovery | K04 | Project pages | **Wave 3** |
| I01-B browser security header | C02, C03 | `next.config.ts` and `proxy.ts` affect every page Laptop 1 is testing | **Wave 3** |
| I04-PREP review | all I parts | Reads only | **Wave 3** |
| J02 | H, K05, I02 | Sign-in code shared by every route | **Wave 3**, behind `oidc_sign_in` and `client_lifecycle` |
| I03-B token rotation wiring | F04, I03-A | `mcp_server.py`, `agent_session_auth.py` | **Laptop 1**, using contract C3, behind `token_rotation` |
| T-SI-19, I04 sign-off, C-F, G, H, J01 | | | **Laptop 1** |

Three features are shared through a contract: I03 (modules on Laptop 2, wiring on Laptop 1), I02 (checks on Laptop 2,
start-up call on Laptop 1) and G01 (uses the I03 references).

## Contracts

These names and shapes are fixed. Only Laptop 1 changes a contract, and it tells Laptop 2 first.

| No. | Contract | Provider | Used by |
|---|---|---|---|
| C1 | Flags: `Depends(require_feature("<name>"))` in the API, `await featureEnabled("<name>")` in the web. Names in `api/app/feature_flags.py` | Laptop 1, built | both |
| C2 | New routes: add the router to `ROUTERS` in `api/app/routers/extensions.py`. It is mounted by `main.py` | Laptop 1, built | Laptop 2 |
| C3 | `app.auth.token_rotation`: `rotate_mcp_token(current) -> rotation` with `new_token` and `old_agent_sessions_refused`; `verify_mcp_token(token) -> bool`. No import from `mcp_server.py` | Laptop 2 | Laptop 1 |
| C4 | `app.startup_checks`: `run_startup_checks(settings, engine)`, `check_database_role(role=, privileges=)` and `StartupRefusedError`; `app.db.tls.database_connect_args(environment=, url=, ca_bundle=)`. The run function raises to refuse the start. `make_engine(url)` keeps working with one argument | Laptop 1 call built, Laptop 2 fills it | Laptop 1 |
| C5 | `app.secrets.write_only`: `write_secret_value(reference=, value=, provider=None) -> {"fingerprint": ...}`, `PayloadTooLargeError`. `app.secrets.reference`: `resolve_reference(name)`, `revoke_reference(name)`, `ReferenceRevokedError`. `app.security.secret_scan.scan` | Laptop 2 | K03, G01 |
| C6 | Name, arguments and meaning unchanged by Laptop 1: `configured_source_root()`, `discover_terraform_source(root)`, `contains_account_id(value)`, `has_account_id`, `contains_secret`, `check_repo_ref`, `check_default_branch`, `validate_region`, `validate_role_ref`, `require_project`, `services.audit.record` | Laptop 1 | K tasks |
| C7 | `GET /api/v1/projects/{slug}/stacks` returns a list of the existing `StackOut`. Members only; others get the same 404 as an unknown project | Laptop 2, K02 | Laptop 1 |
| C8 | Connection test answer: `status` (`available`, `unavailable`, `not_tested`), `reason` (safe fixed text or null), `checked_at` | Laptop 2, K03 | Laptop 1 |
| C9 | `withProject(path, slug)` in `web/lib/onboarding.ts` keeps its name, arguments and result. `isProjectSlug` in `web/lib/project-slug.ts` (Laptop 1) does not change. The props of `ProjectCreateForm` and `MemberAddForm` stay the same | Laptop 2; Laptop 1 for the props | both |
| C10 | New tables of Laptop 2 go in `api/app/db/extensions.py`, on the metadata of `schema.py`. Alembic already loads the file | Laptop 1, built | Laptop 2 |

A provider that is not ready is replaced by a small test double in the consumer's own tests. It is never merged as the
real behaviour.
