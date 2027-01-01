# QA report: G02 and G03 at dev commit 3c5b1ae

Source: git archive 3c5b1ae, extracted to scratchpad/g23 (clean copy). Host: Windows 11, Python 3.12.10, venv with api/requirements-dev.txt (pip exit 0).
DB: own container sbe-qa-g23-pg (postgres:16-alpine, PostgreSQL 16.16), 127.0.0.1:55432, db sbe_test, runtime role sbe_app created by hand with the init-script SQL (the init mount was ignored by the image). Container removed with -v after the run.

## Unit (host)
Command: python -m pytest -v --tb=short -p no:cacheprovider tests/unit/test_stage_g02_approval_binding.py tests/unit/test_stage_g02_gate_evidence.py tests/unit/test_stage_g03_runs_route.py tests/unit/test_stage_g03_simulated_apply.py
Result: 63 passed, 0 failed, 0 skipped, exit 0. Log: scratchpad/qa-env/g23-unit-run.log
Split: G02 23 (approval_binding 16, gate_evidence 7); G03 40 (runs_route 5, simulated_apply 35).

## DB
Command: TEST_OWNER/APP_DATABASE_URL set to the QA container, APP_ENV=local, python -m pytest -v --tb=short -p no:cacheprovider tests/db/test_lifecycle_records.py
Result: 20 passed, 0 failed, 0 skipped, exit 0. Log: scratchpad/qa-env/g23-db-run.log
Supplementary G04 DB (approval concurrency, G02 path): tests/db/test_g04_simulated_plan_db.py: 11 passed, 0 failed, 0 skipped, exit 0. Log: scratchpad/qa-env/g23-g04db-run.log

## G02 verdict: PASS (for the T-G02 clauses)
Proven:
- Replay: unit test_replay_of_a_used_approval_is_refused; DB test_approved_plan_applies_once (second apply refused, SQLSTATE 23505).
- Expiry: unit test_expired_approval_is_refused, test_approval_never_outlives_the_plan_or_the_ttl.
- Stale commit: unit test_stale_commit_is_refused; DB test_stale_replaced_and_expired_plans_are_refused.
- Replaced artifact: unit test_replaced_artifact_is_refused...; DB same test.
- Self-approval, wrong approver, agent identity: unit + DB test_requester_cannot_approve, test_enroller_of_the_requesting_agent_cannot_approve.
- Wrong backend/target/request: unit test_wrong_backend_target_or_request_is_refused; DB test_restricted_target_refuses_a_project_approver_without_a_target_grant.
- Concurrency of approvals: DB G04 test_a_concurrent_pair_of_approvals_makes_one_approval_and_one_result (two threads, one approval row). PASSED.
Restart: no G02 restart case exists in the tests (not in T-G02 either). Not claimed.
Caveat: DB run is sequential apart from the G04 threaded approval pair.

## G03 verdict: PARTIAL
Proven:
- One active run per state, queued second op, no cancel: unit test_second_operation_is_queued_and_the_active_run_is_not_cancelled (asserts one dispatch); DB test_one_active_run_per_state_and_one_callback (23505 on second active run).
- Duplicate callback refused, no state change: unit test_duplicate_callback_is_refused_and_changes_nothing; DB same test (23505 on duplicate callback_id).
- Partial failure: no retry, no redispatch: unit test_partial_failure_holds_the_state_and_queued_operations_without_retry (dispatch count stays 1).
- Sanitized summaries and secret-like refusal: unit test_callback_summary_must_be..., test_secret_like_callback_value_is_refused_and_never_recorded, test_timeline_is_scoped_to_its_project.
- Replay of approval: unit test_replayed_approval_is_refused_after_its_single_use.
Not proven:
- Restart: NOT PROVEN. The unit file docstring (line 18) claims "a restart recovers the hold; an in-flight run is interrupted and never re-dispatched (SQL adapter on SQLite)", but no test function exists for it, and no SQLite or restart code path is exercised (grep found only the docstring). Count: 0 cases.
- Real concurrency for G03: NOT PROVEN. The unit tests are sequential. The DB test is sequential (two inserts, the second one refused). No threaded race on dispatch exists for G03.
Defect to return to the writer: the docstring promises restart and SQLite coverage that the file does not contain. Either add the tests or remove the claim.

## Cases not proven (explicit)
- G03 restart recovery of hold and in-flight interruption: no test.
- G03 concurrent dispatch race (two operations at once on one state): no test.
- No skips in any run. No xfail found in these files.

## Verdicts
- G02: PASS (unit 23/23, DB 20/20 file-level, G04 concurrent approval 2/2 pass). Replay, expiry and stale commit are proven. No restart case is required for G02.
- G03: PARTIAL. Replay, single active run, duplicate callback and partial-failure no-retry are proven. Restart and true concurrency are not proven.

No VERIFIED claim is made here. Closure is the main session's decision.
