# Lead brief: Stage F (validation, isolated workspace, local request branch), full-stack lead

Status: brief only, no code started. Written 29 Dec 2026 against origin/main `87a29b8`.
Lead definition: `.claude/agents/team-lead-stage-f.md`. Reports to: Senior Tech Lead (coordinator).
Integration branch: `int/stage-f`. It does not exist yet; the coordinator creates it from origin/main at go.

## 1. Scope

- Phase file: `.claude/tasks/02f-stage-f-validation-and-local-branch.md` (F.0 to F.13, SEC-F1 to SEC-F3).
- Acceptance IDs (counted from the phase file): **54 task IDs** (F0-1 to F13-3 plus SEC-F1 to SEC-F3; none ticked) and **46 test IDs** (T-F1-01 to T-F13-04).
- Stage E dependencies on main: E.13, E.14, E.16 and E.17 are all merged. The Stage E gate is met for these.
- On origin/main: F1 static checks (`a0df4be`, 100 tests per TEAMS), F2 domain (`c55620e`), F6 stack detection (`e92f258`), F7 trusted sources (`69e579c`), F8 lint and scan (`caf65ec`), F9 env config (`4f5c684`), F10 retry and errors (`68f0b83`), F11 branch naming (`656d99a`), F12 progress UI (`214bf95`), F13 isolation note (`4396b28`), lock-file rule (`81a2e9b`). Most `api/app/domain/` modules are imported only by their unit tests. They are not wired into any request path.
- Not on main: F.0-1 `docs/design/validation.md` (absent); F2-2 runner; F10-3 advisory lock and F10-4/5 concurrency tests; F.3 local commit and F.4 conflict check; F11-4 pusher; F12-1 events and F12-3 restart recovery; F13-1 container isolation; F.5 end-to-end. There is no `0007` migration yet.
- Contradictions to fix in the phase file: F12-1 says "migration `0005` updates the CHECK list", and lines 84 and 96 say `0006_stage_f_validation`. On main `0006` is Stage E's. TEAMS says `0007` (proposed). F10-3/4/5 in TEAMS does not match the phase file, which has F10-1 to F10-4 plus the test T-F10-05. `origin/stage-f/f7-rebased` (`71a8f42`) is not on main; `69e579c` is.

## 2. Owned files

The lead may change only:
- `api/app/domain/`: `iac_static_checks.py`, `iac_lint_scan.py`, `env_config_validation.py`, `validator_env.py`, `validation_feedback.py`, `validation_retry.py`, `trusted_sources.py`, `stack_detection.py`, `branch_naming.py`
- New files: `api/app/services/validation_runner.py`, `api/app/services/validation_workspace.py`, `api/app/services/repository_pusher.py`, and a new `validator/` folder at the repo root for the image (folder name to be confirmed by the coordinator)
- Tests: `api/tests/unit/test_iac_*.py`, `test_iac_static_checks.py`, `test_iac_lint_scan.py`, `test_env_config_validation.py`, `test_validator_env.py`, `test_validation_*.py`, `test_trusted_sources.py`, `test_stack_detection.py`, `test_branch_naming.py`, new `api/tests/**/test_stage_f_*.py`
- `docs/design/validation.md` (new), `docs/design/validator-isolation.md`

Not owned (do not edit):
- **Stage E lead:** `api/app/domain/submission_rules.py` and `api/app/services/agent_*.py`, `cursor_context.py`, `project_context.py`. F reads them and does not write them.
- **Developer-09 fix** (`api/app/services/request_queue.py`, `api/app/store/**`). F.3 event writes, F.4 conflict check and the F10-3 lock need this. They wait until developer-09 merges, then go through the coordinator.
- **Developer-11 fix and coordinator** (`api/app/db/schema.py`, `api/migrations/**`). Migration `0007_stage_f_validation` is a shared revision. Coordinator plus owner.
- **Developer-07 and 08 fixes** (`web/app/**`, `web/components/**`, `web/lib/**`, `web/e2e/**`). F12 dashboard progress UI waits for them.
- **Developer-10 fix** (inventory). Not used by F.
- Coordinator only, by contract note: `api/app/mcp_server.py` (the `submit_code_diff` wiring), `api/app/services/workspace.py`, `api/app/main.py`, `api/app/config.py`.

How the lead avoids them: before each commit, run `git diff --name-only origin/main...HEAD` and check every path against this list. Any path outside the list stops the work and goes to the coordinator.

## 3. First three tasks (in order)

1. **F1 closure (F1-1, F1-2, F1-3).** Map the existing F1 tests in `test_iac_static_checks.py` to T-F1-01 to T-F1-07. Add any missing case: T-F1-05 oversize diff, T-F1-06 symlink, T-F1-07 secret-looking value, and the lock-file refusal from F1-1. Owned: `iac_static_checks.py` and its tests. Proof: the seven T-F1 IDs each map to a named test in the run output.
2. **Validator runner (F2-1, F2-2, F2-3; F13-2, F13-3 subprocess fallback).** New `validation_runner.py` runs `fmt -check`, `init -backend=false` and `validate` with a scrubbed environment (`validator_env.py`), a timeout per step, and truncated output. Tests: T-F2-01 (fmt violation becomes NeedsCorrection), T-F2-02 (validate error becomes NeedsCorrection), T-F2-03 (workspace deleted after the run), T-F2-04 (fake cloud credential variable absent in the child), T-F13-03 (runaway step killed at the limit). Tests stub the subprocess, with no network and no real Terraform run.
3. **Local request branch and pusher, no store (F3-1, F3-2, F11-4, F11-5).** New `repository_pusher.py`: `LocalBareRepoPusher` (commit to `req/<code>` with the fixed identity `sbe-platform-test`, never `main`) and `GitHubPusher` that returns `NotConfigured` with no network call. Tests: T-F3-01 (commit lands only on `req/<code>`), T-F3-02 (`main` untouched), T-F3-03 (branch-name guard), T-F11-05 (`GitHubPusher` returns `NotConfigured`, no network). The F3-3 event and request-row write wait for developer-09.

## 4. Gates (owner or coordinator decisions)

- **F-MIG (owner confirms, coordinator records):** migration name and number. `0007_stage_f_validation` is proposed. Blocks every migration task (F12-1 events, F10-3 `validation_runs`, F.4). Also fix decisions.md line 108 (it still says `0006`).
- **F10-2 (owner):** validation retry limit (default 5 attempts, 30 s, per decisions.md line 106, "tunable"). Still open per decisions.md line 291 and status.md line 180. Blocks F10-2 and F10-3/4/5. Coding attempts (3, SBE_MAX_ATTEMPTS) are a different setting and are decided.
- **F8-1 (owner, provisional):** one scanner, `trivy config` (Checkov is the alternative). Blocks F8-1 wiring. Tasks 1 to 3 do not need it.
- **F7-1 and F7-4 (owner, provisional):** pinned AWS provider 5.100.0 (decisions.md O-2). Confirm before the offline mirror is built.
- **Q-D (owner, status.md line 246):** commit identity for the GitHub side. Blocks GitHubPusher going live. Local identity is fixed by F3-2, so tasks 1 to 3 do not need it.
- **E11 (owner, via the Stage E gate):** F5-3 real Cursor run. F5-1 (simulated) can proceed without it.
- **Push and identity approval:** any `GitHubPusher` activation needs owner approval (F11-4). Nothing is pushed in this stage.

## 5. Start conditions

- The owner says go, and the coordinator creates `int/stage-f` from origin/main (at least `87a29b8`). E13, E14, E16 and E17 are on main, so the Stage E dependency is met for the pure modules.
- Tasks 1 to 3 need no migration and no owner gate, and touch no shared file.
- F-MIG must be decided before the first migration. F10-2 before any F10 code.

## 6. Parallel plan

- Tasks 1, 2 and 3 run in parallel: separate files (`iac_static_checks.py`; new `validation_runner.py`; new `repository_pusher.py`).
- Stage E and Stage K leads run in parallel. F reads `submission_rules.py` and does not write it.
- F3-3 (store event), F.4 (conflict check) and F10-3 (advisory lock) run only after developer-09 merges. F12 dashboard work runs only after developer-07 and 08 merge.
- F5-3 (real run) runs alone, after E11 passes.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines per batch: task IDs done, tests run, blockers.
- Merge only into `int/stage-f`, with `--no-ff`. Never merge into `main` or `int/project`, never push, never delete branches.
- Named seats (`senior-developer-stage-f-01` to `05`, `developer-stage-f-01`) are planned, not registered (TEAMS section 7). Use only registered agent types, and report the gap to the coordinator.
