# AWS and Git integration: status audit

Scope: the existing AWS accounts and repositories references (`web/app/accounts`, `web/app/integrations`, `ManageForms`),
their API routes (`project_admin_api.py`, `platform_api.py`, `connections_api.py`), the local Git workspace and the
local bare-repository adapter. No real AWS, no real Git remote, no credentials. Status words:
WORKING (built and tested here or by a named test), PARTIAL (built with a stated gap), NOT BUILT, BLOCKED (waits on a
decision).

Evidence for DB-backed tests (`api/tests/db/...`) is by name only: they need PostgreSQL and were not run on this host.

## Status table

| # | Item | Status | Evidence (path or test) | What is left |
|---|---|---|---|---|
| A1 | Add AWS account reference (`POST /aws-accounts`, form on `/accounts`) | WORKING | `project_admin_api.py` `add_aws_account`; `web/components/ManageForms.tsx` `AwsAccountForm`; `api/tests/db/test_connection_detail_rules.py`; `api/tests/db/test_stage_c_api.py` | Stored as `connection_status="unverified"`; nothing changes it |
| A2 | Refuse 12-digit account IDs, ARNs and secret-like values in account and repository fields | WORKING | `_refuse_account_ids`, `_refuse_reference` in `project_admin_api.py`; `api/tests/unit/test_project_admin_account_ids.py`; `api/tests/unit/test_security_m3_m6_account_id_routes.py` | None found |
| A3 | Read-role reference: short name only, never an ARN | WORKING | `api/app/discovery/config.py` `validate_role_ref`, `_refuse_role_ref`; `api/tests/unit/test_aws_discovery.py` (33 tests) | None for the name rule. No role is ever assumed |
| A4 | List AWS account references (`GET /connections`, accounts table) | WORKING | `api/app/routers/platform_api.py` `list_connections`; `web/app/accounts/page.tsx`; `web/app/accounts/page.test.tsx` | No dedicated API test found in this audit |
| A5 | Verify an AWS account (credential or role check) | NOT BUILT | Column `connection_status` is always `unverified`; `web/app/integrations/page.tsx` says "Read access is checked in a later stage" | Real check needs a decision and a live account. Not allowed here |
| A6 | Simulated AWS connection test (`connection_tests` flag) | PARTIAL | `api/app/services/connections.py` `simulate_test` returns `unavailable` and makes no call; `api/tests/unit/test_stage_k_03_connections.py` | Simulated only. The refs are in memory and lost on restart |
| A7 | Connection references (git, aws, workflow, mcp), in memory | PARTIAL | `api/app/services/connections.py` `_REFS`; `api/app/routers/connections_api.py` | Not persisted in PostgreSQL. Lost on API restart. Separate from the DB-backed AWS and repository tables, so the two lists can disagree |
| A8 | Test and retry label lookup | WORKING (fixed here) | `connections_api.py` now strips the label as `save_reference` does. Test: `api/tests/unit/test_aws_git_connections.py` | None |
| A9 | Disconnect one onboarding connection reference (K05) | PARTIAL | `api/app/routers/onboarding_edit_api.py`; `web/lib/api/onboarding-connections.ts` | Flag `onboarding_edit`. Not re-run in this audit |
| A10 | AWS discovery and inventory | PARTIAL | `api/app/services/inventory.py` `collect_aws`; `docs/runbooks/DUMMY_INTEGRATIONS.md` (fixture and snapshot reader only, no boto3 client with real credentials); TASK_REGISTER D01 VERIFIED on simulated data | Live reads are out of scope for this platform |
| A11 | Targets that point at an AWS account label | WORKING | `project_admin_api.py` `add_target` (`aws_account_label`) | Label only. Not checked against a live account |
| B1 | Add repository reference (`POST /repositories`, `owner/name` plus `default_branch`) | WORKING | `project_admin_api.py` `add_repository`; `ManageForms.tsx` `RepositoryForm`; `web/lib/actions/manage.ts`; `api/tests/db/test_connection_detail_rules.py` | Web branch check is weaker than the API (see B9) |
| B2 | Repository reference status | NOT BUILT | Column `status` stays `unverified` | No connectivity check, by design for this stage |
| B3 | Automatic clone at claim (local absolute path only, `--depth 1 --no-local`) | WORKING (local only) | `api/app/services/workspace.py` `create`; `api/tests/unit/test_workspace_git_isolation.py` | Clones the source HEAD. Does not use the repository `default_branch` (see B5). Source is `SBE_SOURCE_REPO` in local mode |
| B4 | Source for a project with a repository connection | BLOCKED (D6) | `api/app/services/workspace_binding.py` passes `connection_source=None`; `resolve_project_source` then returns not configured, so claim is refused with "No Terraform source is configured for this request's project." | Decision D6 is open. Not decided here |
| B5 | Use repository `default_branch` at claim | NOT BUILT | `workspace.py` `create` ignores `repository_connections.default_branch` | Needs the D6 source reference and a branch rule (see design below) |
| B6 | Git sync or fetch from a configured repository | NOT BUILT | Each claim re-clones; no fetch step exists for connections | Design below. Only a local bare repository is possible here |
| B7 | Submit as a local push of `req/<request_code>` to a local bare repository | WORKING (local only) | `api/app/integrations/source_hosts.py` (plain push, base branch never written, file protocol only) | No remote GitHub or Bitbucket push. Remote is pending (T-Z03) |
| B8 | Credentials for a repository (`credential_ref`) | NOT BUILT | Always `None` in `add_repository`; no credential is read anywhere | By design. Needs later auth work |
| B9 | Web branch name check matches the API | PARTIAL | `web/lib/actions/manage.ts` `BRANCH` accepts `..`, a leading `-` and a trailing `/`; the API refuses them (`check_default_branch`). The file says it uses the same rules | Fix needs `web/lib/actions/manage.ts`, which is outside this task's paths. Reported only |
| B10 | Repository reference rules (`owner/name`, no account ID) | WORKING | `check_repo_ref` in `api/app/discovery/config.py`; `api/tests/db/test_connection_detail_rules.py` | None |

## Fixes made in this task

1. `api/app/routers/connections_api.py`: the test and retry routes passed the raw label, but save stores the stripped
   label. A padded label was refused with 404 even though it was saved. The label is now stripped on both routes.
   Confirmed at service level before the fix: `simulate_test(label="  r  ")` raised "reference is not in this project".
   Test: `api/tests/unit/test_aws_git_connections.py` (2 tests).
2. `web/app/accounts/page.tsx`: the empty-state text for AWS accounts and repositories said "Add one below, once you are
   a project admin." Viewers do not see that form. The text now differs by role. Tests: `web/app/accounts/page.test.tsx`
   (new describe block, 2 tests).

## Git sync design (not implemented)

Purpose: keep the claim-time clone in step with the repository reference, using only a local bare repository.

- **Where it runs:** inside `WorkspaceManager.create` (`api/app/services/workspace.py`), before the existing clone, in
  the claim path only. No background job and no timer. Each claim is a fresh, platform-owned fetch.
- **Source:** the local bare repository path comes from the resolved source for the project (D6). Only a local absolute
  path is accepted (`local_source_path`, rule D.1). URLs and SSH addresses stay refused.
- **What it fetches:** one refspec, `+refs/heads/<default_branch>:refs/remotes/platform/<default_branch>`, into a
  platform-owned bare mirror under the state root (never the agent-writable folder). No tags, no submodules, no
  `--all`. The git environment stays the existing allow-list (`_git_env`), with hooks and config of the source not run.
- **Branch mapping:** `repository_connections.default_branch` is the only branch used at claim. If that branch does not
  exist in the bare repository, the claim is refused with a generic message. There is no silent fallback to HEAD.
- **Clone:** `git clone --no-local --single-branch --branch <default_branch>` from the mirror into the staging folder.
  The existing `_write_binding` already records the base commit, so the claim stays pinned to the fetched SHA.
- **Failure:** the existing cleanup applies (partial clone removed, generic error to the agent, real error to the
  platform log). Each sync writes one audit row (allowed or refused) with no path or secret in it.
- **Open items:** D6 (source reference on the connection), whether the mirror is shared per project or per request,
  and the remote push target (T-Z03, remote pending).

## Decision D6 status

Open. Not decided. The coordinator's reference to D6 could not be found in `docs/*.md` or the rest of the repo's
Markdown. The behaviour it covers is in code: a project with a repository connection gets no local source, so claim is
refused. Reported for the owner to decide.

## Not verified in this task

- The DB-backed tests (`api/tests/db/test_connection_detail_rules.py`, `test_stage_c_api.py`) were not run. No Docker,
  as instructed.
- `api/tests/unit/test_stage_k_03_connections.py::test_flag_on_lists_saved_reference` fails on this Windows host at the
  first POST, inside the TestClient portal start (`AttributeError: 'ProactorEventLoop' object has no attribute '_ssock'`,
  and the test's outside-call guard trips on `connect`). The POST save path was not changed. Not confirmed against the
  pre-change file on this host.
- No browser run of `/accounts` or `/integrations`.
