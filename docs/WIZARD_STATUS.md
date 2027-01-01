# Create Project wizard: status

Feature flag `project_wizard` (off by default, D-035). Owner: Create Project wizard developer, Laptop 1, branch `dev`.
Scope of this file: the wizard only. Cursor, MCP and enrollment are tracked elsewhere.

## Requirement audit

Status: DONE (built and tested here), PARTIAL (some of it built, the rest stored or copy only), NOT BUILT.
"Tested" means a host test run in this change, or a PostgreSQL test written here but not run (see "Still not verified"). A browser run was not done.

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Nine steps with the agreed titles | DONE | `api/app/services/project_wizard.py` (STEP_TITLES); `web/components/project-wizard/ProjectWizard.tsx` |
| 2 | Step 1: project identity (slug, name, description) checked by the server | DONE | `validate_project`; `test_project_wizard_rules.py` |
| 3 | Mandatory Terraform tags, configurable per install (`SBE_MANDATORY_TAGS`) | DONE | `mandatory_tags()`; `test_mandatory_tag_list_can_be_configured_per_installation`; `GET /api/v1/project-drafts/meta` |
| 4 | Fixed values for Environment, Criticality, DataClassification | DONE | `FIXED_VALUES`; `test_fixed_tag_values_are_checked` |
| 5 | Tags are data only; the platform never writes HCL | DONE | `test_no_terraform_text_is_produced`; no HCL code in the wizard files |
| 6 | No asterisk on any field; optional fields labelled (Optional) | DONE | Step 5 "Terraform folder" now labelled (Optional). `ProjectWizard.test.tsx` (no `*` on steps 1 and 5) |
| 7 | Step 2: provider (GitHub, GitLab, Bitbucket, Azure DevOps), https URL, host and path rules, branch names | DONE | `validate_git`, `_repo_issues`, `BRANCH_RE`; `test_repository_url_rules`, `test_branch_names_are_checked` |
| 8 | Step 2: Git provider sync (check the repository exists, list real branches) | NOT BUILT | Needs provider access and credentials, which are not allowed on this laptop (dummy integrations only). The wizard checks URL and branch text only |
| 9 | Step 3: cloud account integration reuses the existing `/accounts` page | PARTIAL | Step 3 links to `/accounts` (`web/components/project-wizard/ProjectWizard.tsx`, `StepCloud`). Account references are per project and the project does not exist until step 9, so they cannot be picked during the wizard. Only a free-text note is stored. Copy says to attach the account after creation |
| 10 | Step 4: environments | PARTIAL | Names are stored, not checked against the Environment tag values |
| 11 | Step 5: Terraform folder and modules folder rules (relative, no `..`, no absolute path) | DONE | `validate_terraform`; `test_terraform_directory_must_be_relative_inside_the_repository` |
| 12 | Step 5: list the detected stack folders for a draft | PARTIAL | After creation, `GET /api/v1/projects/{slug}/source-stacks` (`api/app/routers/source_stacks_api.py`) lists stacks when a local source is linked. The create route stores the chosen source name on the `primary` connection (`_record_repository`, `test_chosen_source_is_linked_by_name_when_the_registry_knows_it`). A draft has no project yet, so the wizard cannot list stacks before creation. A repository that is not GitHub is not stored, so it has no stacks listed. Stays PARTIAL until a draft can read its source and Git provider sync exists (row 8) |
| 13 | Step 6: Cursor and MCP intent | PARTIAL | Stored as intent only. MCP is switched on from the Agents page after creation |
| 14 | Step 7: team and access | PARTIAL | Admin entries are checked for format: a user login or an email address, up to 20, no duplicates, no secret or account number (`validate_team`, `VALIDATED_STEPS`, `test_project_wizard_rules.py`). Not checked against users and not granted (access is set after creation; the existence check needs the reviewer's OK) |
| 15 | Step 8: automation and governance | PARTIAL | One approval flag stored. No policy check |
| 16 | Step 9: review and validation: per-step status and blocking issues | DONE | `POST /{id}/validate`; review table in `StepReview`; `test_validate_reports_each_step_and_is_not_ready_when_invalid` |
| 17 | Save Draft at any step | DONE | `PUT /api/v1/project-drafts/{id}`; `test_draft_is_saved_read_and_listed_only_by_its_creator` |
| 18 | Step to step moves keep the work | DONE | `goTo` in `ProjectWizard.tsx` now saves the draft on every step move. A failed save keeps the current step. Not covered by an interactive test (see 30) |
| 19 | Resume and Edit a saved draft | DONE | `/projects/wizard` list, `/projects/wizard/[id]`; owner-only (`test_draft_is_saved_read_and_listed_only_by_its_creator`) |
| 20 | A created draft is read-only in the UI | DONE | `web/app/projects/wizard/[id]/page.tsx` shows the project instead of the form; `web/app/projects/wizard/[id]/page.test.tsx` |
| 21 | Slug already used: shown at check time | DONE | `_slug_in_use` and `validate` in `api/app/routers/project_drafts_api.py`; `test_slug_already_used_is_reported_at_check_time_and_refused_at_create` (DB test, not run here, see below) |
| 22 | Slug already used: the right message at create time | DONE | `createConflictMessage` in `web/components/project-wizard/payload.ts`; `payload.test.ts`. The API maps the shared 409 to `PROJECT_SLUG_TAKEN_DETAIL` |
| 23 | Secrets and AWS account IDs refused in tags, name, description | DONE | `_tag_value_issues`, `validate_project`; `test_account_id_and_secret_like_tags_are_refused` |
| 24 | Secrets refused in any other saved text (for example the account label or branch names) | DONE | `refused_text_path` in `api/app/services/project_wizard.py`, called from `_check_size` on every save; `test_secret_shaped_text_is_found_in_any_saved_step_and_never_echoed`, `test_secret_shaped_text_is_refused_on_save_even_in_a_stored_step` (DB) |
| 25 | Create project: platform admin right, valid draft, one project per draft, audit | DONE | `create` router; existing `create_project` route writes the audit; `test_create_refused_without_platform_admin_then_creates_with_a_valid_draft` |
| 26 | Tags, Git and Terraform values copied onto the project record | NOT BUILT | The project create route stores slug, name and description only. The schema has no tag store. Values stay in the draft as data (requirement 5) |
| 27 | Drafts private to their creator | DONE | `_owned` (404 for anyone else); DB test |
| 28 | Feature flag off by default; 404 when off | DONE | `require_feature("project_wizard")`; `web/lib/features.ts`; pages call `featureEnabled` |
| 29 | Browser run of each field against the server rules | NOT BUILT | Not run in this change: no browser and no containers on this laptop. Only static render tests and host rule tests exist |
| 30 | Interactive UI tests (clicks, step moves, save) | NOT BUILT | No jsdom or Testing Library in `web/`. Only `renderToStaticMarkup` tests exist |

## Verification in this change

Host only. No containers, no full suite, no browser.

| Command (cwd) | Result |
|---|---|
| `PYTHONPATH=. python -I -m pytest -q -p no:cacheprovider tests/unit/test_project_wizard_rules.py tests/unit/test_schema_mutable_tables.py` (api) | 37 passed |
| `python -I -m ruff check` on the four changed Python files (api) | All checks passed |
| `npx vitest run components/project-wizard lib/api` (web) | 8 files, 60 tests passed |
| `npx vitest run app/projects/wizard` (web) | 1 file, 2 tests passed (resume page: open draft, created draft) |
| `npx tsc --noEmit -p .` (web) | exit 0, no output |
| `npx eslint components/project-wizard app/projects/wizard lib/api/project-drafts.ts` (web) | exit 0, no output |

## Still not verified

- `api/tests/db/test_project_drafts.py` (three tests added or extended: slug in use, secret on save, draft-created 409 text). They need PostgreSQL 16 and the `tests` Compose service, which were not started. Only parsed and linted. Run them in the next DB pass.
- Browser run of the form, field by field, against the server rules. Not done.
- Clicks, step moves and save in the UI. The web tests use static render only; `web/` has no jsdom or Testing Library.
- Git provider sync (row 8, 26) stays NOT BUILT by design: real provider access is not allowed on this laptop.
