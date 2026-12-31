# Xfail, skip and deselect register

Cand5 isolated API suite triage by Meera Shah (QA Lead). Candidate: frozen tree `C:\Users\bsark\AppData\Local\Temp\sbe-cand5-full`. Suite log: `terminals/907890.txt`. Command: `docker compose -p sbe-aarav --profile test run --rm --build tests`. Result: **2223 passed, 16 skipped, 7 deselected, 116 xfailed**, exit 0, 489.03s. Skipped, deselected and xfail are not a pass. This is not a task verdict. No product code was changed. Dummy integrations only.

XFAIL lines extracted from that log: **116**. The previous static count of 132 is stale and is not used here.

Categories: **REQ** = achievable locally on C–F, so it is required work. **OBS** = obsolete assertion; rewrite to the approved contract. **STALE** = behaviour appears built; marker or placeholder body is out of date. **OPT** = optional, needs a recorded decision. **EXT** = needs a genuine external service. **HELD** = later phase G–K, released 14:36 and built in dependency order (also `request.completed`, which is G03). Owner = writer / verifier in TASKS.md.

Marker vs current code was judged by reading the test and the product path on the frozen tree. The full suite was not rerun for this register.

## Rules for closing a row

- The marker is removed and the case passes on a stated revision, verified by the second name.
- STALE F bodies still `raise NotImplementedError`. Write real assertions against the current product path first. Removing a marker is not enough.
- OBS rows keep equivalent coverage. Do not delete a case without a replacement assertion.
- HELD G bodies import `app.stage_g.*`, which is absent. Write real assertions when G opens. T5-01 still asks for UAT apply without approval and must be rewritten to D-012 at that time.
- "Owner item" reasons (OWN-1, 2, 4) do not wait for the human owner. Decide and record locally when K is unheld.

## Counts

| Category | Count |
|---|---:|
| REQ | 18 |
| OBS | 5 |
| STALE | 10 |
| OPT | 0 |
| EXT | 0 |
| HELD | 83 |
| **Total xfail** | **116** |

| Stage | Count | REQ | OBS | STALE | HELD |
|---|---:|---:|---:|---:|---:|
| A/B | 4 | 0 | 3 | 0 | 1 |
| D | 2 | 0 | 2 | 0 | 0 |
| E | 6 | 6 | 0 | 0 | 0 |
| F | 19 | 12 | 0 | 7 | 0 |
| G | 41 | 0 | 0 | 0 | 41 |
| H | 4 | 0 | 0 | 0 | 4 |
| I | 22 | 0 | 0 | 3 | 19 |
| J | 15 | 0 | 0 | 0 | 15 |
| K | 3 | 0 | 0 | 0 | 3 |
| **Total** | **116** | **18** | **5** | **10** | **83** |

A/B here means the four `test_stage_ab_*` xfails. D holds the two E.22 cases. E holds E.17 and E.20.

## Cand5 API xfail: 116 cases

| # | Test id | File | Reason | Stage/task | Category | Owner | Marker stale vs current code |
|---:|---|---|---|---|---|---|---|
| 1 | `test_t1_05_validate_accepts_vpc_name` | `unit/test_stage_ab_a_portal.py` | T1-05 says the browser sends the VPC name; the contract takes vpc_id. Owner to confirm the field. | C01 | OBS | Isha / Aman | No. Validate looks up `vpc_id`. Test posts `vpc_id="mock-main-vpc"` (the VPC name). Passing neighbour already uses `vpc-mock-01`. Rewrite to assert `vpc_id`. |
| 2 | `test_t1_07_non_member_gets_403` | `unit/test_stage_ab_a_portal.py` | T1-07 says 403 for an unauthorised user; B.2 returns 404 for non-members. Owner to reconcile. | B02 | OBS | Sana / Aman | No. Non-member is 404. Passing neighbour `test_t1_07_non_member_gets_404_not_403` already asserts the contract. Rewrite or drop this 403 assertion. |
| 3 | `test_b4_03_mcp_tool_is_named_create_request` | `unit/test_stage_ab_b_backend.py` | B.4 names the new MCP tool create_request; the code registers it as create_request_from_cursor. | E01 | OBS | Priya / Zoya | No. MCP registers `create_request_from_cursor`. Rewrite to that name. |
| 4 | `test_b7_01_every_lifecycle_event_has_an_emitter[request.completed]` | `unit/test_stage_ab_b_backend.py` | No code emits request.completed; the cycle has no completion. | G03 | HELD | Dev / Zoya | No. Frozen `api/app` has no `"request.completed"` emitter. G held. |
| 5 | `test_t_e20_01_fresh_active_session_is_connected` | `unit/test_stage_e_b_agent_status.py` | E.20 not implemented | E04 | REQ | Tanvi / Aman | No. `_status_label("active", True)` still returns `active`. |
| 6 | `test_t_e20_02_active_lease_makes_the_agent_busy` | `unit/test_stage_e_b_agent_status.py` | E.20 not implemented | E04 | REQ | Tanvi / Aman | No. `_status_label` takes no lease argument. |
| 7 | `test_t_e20_04_background_mode_shows_background_not_configured` | `unit/test_stage_e_b_agent_status.py` | E.20 not implemented | E04 | REQ | Tanvi / Aman | No. `_status_label` takes no execution-mode argument. |
| 8 | `test_t_e22_01_import_block_for_a_non_eligible_item_is_refused` | `unit/test_stage_e_b_import_config.py` | E.22 not implemented | D02 | OBS | Aditya / Zoya | No module `app.domain.import_config_rules`. Test asks the platform to build an import block. Cursor alone writes Terraform. Rewrite to a Cursor-submitted diff (eligibility). |
| 9 | `test_t_e22_02_generated_configuration_keeps_the_lock_file_pin` | `unit/test_stage_e_b_import_config.py` | E.22 not implemented | D02 | OBS | Aditya / Zoya | Same missing generator. Rewrite to check the lock pin on a Cursor-submitted diff. |
| 10 | `test_t_e17_01_submit_returns_accepted_or_validation_failed` | `unit/test_stage_e_b_validation_loop.py` | E.17 not implemented | F04 | REQ | Kabir / Zoya | No. Queue `submit_code_diff` returns a record with no `validation_outcome`. MCP starts validation and returns `queued` or `not_run`. |
| 11 | `test_t_e17_02_resubmission_creates_revision_sequence_two` | `unit/test_stage_e_b_validation_loop.py` | E.17 not implemented | F04 | REQ | Kabir / Zoya | No. First submit still closes the lease. |
| 12 | `test_t_e17_03_attempts_beyond_the_retry_limit_are_refused_at_the_mcp_layer` | `unit/test_stage_e_b_validation_loop.py` | E.17 not implemented | F04 | REQ | Kabir / Zoya | No. Test calls the queue, not MCP. Retry limit exists in `ValidationService` after submit, not as an MCP resubmit refusal. |
| 13 | `test_T_F2_01_stage_f_fmt_violation_becomes_needs_correction` | `unit/test_stage_f_conflict_and_validator.py` | F.2 not implemented | F03 | STALE | Karan / Zoya | Yes vs product. `_judge` maps fmt failure to FAILED; `next_state` is NeedsCorrection. Body still `raise NotImplementedError`. Rewrite, then remove marker. |
| 14 | `test_T_F2_02_stage_f_validate_error_becomes_needs_correction` | `unit/test_stage_f_conflict_and_validator.py` | F.2 not implemented | F03 | STALE | Karan / Zoya | Yes vs product. Same path for validate. Placeholder body. |
| 15 | `test_T_F2_03_stage_f_workspace_deleted_after_the_run` | `unit/test_stage_f_conflict_and_validator.py` | F.2 not implemented | F03 | STALE | Karan / Zoya | Yes vs product. `ValidationService._run` removes the job folder in `finally`. Placeholder body. |
| 16 | `test_T_F13_01_network_call_from_inside_validator_fails` | `unit/test_stage_f_conflict_and_validator.py` | F.13 not implemented | F02 | STALE | Omkar / Zoya | Yes vs product. `validator/run.sh` uses `--network none`. Placeholder body. |
| 17 | `test_T_F13_03_runaway_step_killed_at_time_limit` | `unit/test_stage_f_conflict_and_validator.py` | F.13 not implemented | F02 | STALE | Omkar / Zoya | Yes vs product. Worker `CHECK_TIMEOUT` default 120; wall clock on `run.sh`. Placeholder body. |
| 18 | `test_T_F13_04_workspace_deleted_after_run_on_success_and_failure` | `unit/test_stage_f_conflict_and_validator.py` | F.13 not implemented | F02 | STALE | Omkar / Zoya | Yes vs product. Job folder removed after the run. Placeholder body. |
| 19 | `test_T_F4_01_same_stack_blocked_with_the_other_request_code` | `unit/test_stage_f_conflict_and_validator.py` | F.4 not implemented | F05 | REQ | Karan / Zoya | No. Open-request uniqueness is input hash, not one open request per stack. Placeholder body. |
| 20 | `test_T_F4_02_different_stack_allowed` | `unit/test_stage_f_conflict_and_validator.py` | F.4 not implemented | F05 | REQ | Karan / Zoya | No. Same missing stack conflict check. Placeholder body. |
| 21 | `test_T_F7_04_init_succeeds_with_network_disabled_using_only_the_mirror` | `unit/test_stage_f_context_and_trust.py` | F.7 not implemented | F02 | STALE | Omkar / Zoya | Yes vs product. Validator image has `/opt/mirror`; init uses `-plugin-dir`; network none. Placeholder body. |
| 22 | `test_T_F12_01_validation_events_arrive_in_order_including_a_retry` | `unit/test_stage_f_events.py` | F.12 not implemented | F06 | REQ | Neha / Ritu | No. Frozen app has no `request.validation_*` emitter. Placeholder body. |
| 23 | `test_T_F12_01_migration_0010_adds_the_validation_event_types` | `unit/test_stage_f_events.py` | F.12 not implemented | F06 | REQ | Neha / Ritu | No. `0010_lifecycle_records.py` exists and does not contain `request.validation_started`. |
| 24 | `test_T_F12_02_restart_during_run_marks_interrupted_and_removes_workspace` | `unit/test_stage_f_events.py` | F.12 not implemented | F06 | REQ | Neha / Ritu | No. Placeholder body. Restart recovery for a running validation is not on the product path read here. |
| 25 | `test_T_F12_03_log_excerpt_is_capped_and_has_no_secret_value` | `unit/test_stage_f_events.py` | F.12 not implemented | F06 | REQ | Neha / Ritu | No. Secret-shaped detection exists; capped dashboard excerpt does not. Placeholder body. |
| 26 | `test_T_F11_01_base_moved_without_overlap_reapplies_patch_and_makes_new_commit` | `unit/test_stage_f_local_branch.py` | F.11 re-apply on a moved base is not implemented | F05 | REQ | Karan / Zoya | No. Moved base is refused (`base-moved` / NeedsCorrection). Re-apply is not built. Placeholder body. |
| 27 | `test_T_F10_01_mcp_response_shape_follows_domain_model` | `unit/test_stage_f_retry_and_errors.py` | F.10-1 shape: domain model differs (owner review) | F04 | REQ | Kabir / Zoya | Partial. Domain fields and `workspace_feedback.feedback_response` match the domain model. MCP submit still returns `queued`/`not_run`, not `validation_failed` findings. Body still raises. |
| 28 | `test_T_F10_02_request_state_becomes_failed_with_retry_limit_reason` | `unit/test_stage_f_retry_and_errors.py` | F.10 not implemented | F04 | REQ | Kabir / Zoya | No as written. Retry-limit finding exists; this test still raises and asks for a persisted Failed row. |
| 29 | `test_T_F10_03_two_concurrent_runs_on_one_stack_are_serialized` | `unit/test_stage_f_retry_and_errors.py` | F.10 not implemented | F04 | REQ | Kabir / Zoya | No. Advisory lock in `local_promotion` is per repository and request, not per stack validation run. Placeholder body. |
| 30 | `test_T_F10_04_runs_on_different_stacks_are_not_blocked` | `unit/test_stage_f_retry_and_errors.py` | F.10 not implemented | F04 | REQ | Kabir / Zoya | No. Same missing stack-keyed validation lock. Placeholder body. |
| 31 | `test_T_F10_05_minimum_interval_refused_with_retry_hint` | `unit/test_stage_f_retry_and_errors.py` | F.10 not implemented | F04 | REQ | Kabir / Zoya | No. No `SBE_VALIDATION_MIN_INTERVAL_SECONDS` on the frozen product path. Placeholder body. |
| 32 | `test_t5_01_uat_clean_plan_applies_without_approval_record` | `unit/test_stage_g_apply.py` | G.T5-01 not implemented | G02 | HELD | Kabir / Zoya | No. `app.stage_g` absent. Assertion also contradicts D-012; rewrite when G opens. |
| 33 | `test_t5_05_commit_mismatch_refused_and_replan_required` | `unit/test_stage_g_apply.py` | G.T5-05 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. Placeholder body. |
| 34 | `test_t5_06_non_main_ref_does_not_assume_apply_role` | `unit/test_stage_g_apply.py` | G.T5-06 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 35 | `test_t5_07_fork_or_pull_request_does_not_assume_apply_role` | `unit/test_stage_g_apply.py` | G.T5-07 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 36 | `test_t5_08_apply_uses_saved_plan_only` | `unit/test_stage_g_apply.py` | G.T5-08 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 37 | `test_t5_10_post_apply_verification_passes` | `unit/test_stage_g_apply.py` | G.T5-10 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. Real T5-10 stays pending. |
| 38 | `test_t5_12_second_apply_queued_and_first_not_cancelled` | `unit/test_stage_g_apply.py` | G.T5-12 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 39 | `test_t_g8_01_mismatch_recorded_as_failed_without_second_apply` | `unit/test_stage_g_apply.py` | G.T-G8-01 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 40 | `test_t_g9_01_failed_apply_starts_no_second_run` | `unit/test_stage_g_apply.py` | G.T-G9-01 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 41 | `test_t5_02_sbe_apply_refused_without_approval` | `unit/test_stage_g_approval.py` | G.T5-02 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 42 | `test_t5_03_expired_approval_refused` | `unit/test_stage_g_approval.py` | G.T5-03 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 43 | `test_t5_04_plan_hash_mismatch_refused` | `unit/test_stage_g_approval.py` | G.T5-04 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 44 | `test_t_g2_01_stored_decision_cannot_be_updated_or_deleted` | `unit/test_stage_g_approval.py` | G.T-G2-01 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 45 | `test_t_g2_02_approval_for_plan_hash_a_refused_for_hash_b` | `unit/test_stage_g_approval.py` | G.T-G2-02 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 46 | `test_t_g2_03_expired_approval_refused` | `unit/test_stage_g_approval.py` | G.T-G2-03 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 47 | `test_t_g2_04_reject_ends_approval_path_and_apply_refused` | `unit/test_stage_g_approval.py` | G.T-G2-04 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 48 | `test_t_g_imp_01_plan_with_destroy_or_replace_blocked` | `unit/test_stage_g_import.py` | G.T-G-IMP-01 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 49 | `test_t_g_imp_02_ownership_unchanged_until_state_verification_passes` | `unit/test_stage_g_import.py` | G.T-G-IMP-02 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 50 | `test_t_g5_01_duplicate_import_refused` | `unit/test_stage_g_import.py` | G.T-G5-01 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 51 | `test_t_g5_02_ambiguous_ownership_blocks_import` | `unit/test_stage_g_import.py` | G.T-G5-02 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 52 | `test_t_g6_01_raw_state_absent_everywhere` | `unit/test_stage_g_import.py` | G.T-G6-01 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 53 | `test_t_g6_02_failed_verification_keeps_ownership` | `unit/test_stage_g_import.py` | G.T-G6-02 not implemented | H03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 54 | `test_t_g3_01_plan_hash_equals_saved_plan_file` | `unit/test_stage_g_plan.py` | G.T-G3-01 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 55 | `test_t_g3_02_lock_file_gate_refuses_plan` | `unit/test_stage_g_plan.py` | G.T-G3-02 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 56 | `test_t_g3_03_no_plan_content_stored` | `unit/test_stage_g_plan.py` | G.T-G3-03 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 57 | `test_t_g3_04_ref_gate_refuses_disallowed_ref` | `unit/test_stage_g_plan.py` | G.T-G3-04 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 58 | `test_t_g4_01_replacement_highlighted_in_plan_view` | `unit/test_stage_g_plan_view.py` | G.T-G4-01 not implemented | G04 | HELD | Isha / Ritu | No. Stage G module absent. |
| 59 | `test_t_g4_02_plan_view_redacts_sensitive_values` | `unit/test_stage_g_plan_view.py` | G.T-G4-02 not implemented | G04 | HELD | Isha / Ritu | No. Stage G module absent. |
| 60 | `test_t_g4_03_plan_view_updates_live` | `unit/test_stage_g_plan_view.py` | G.T-G4-03 not implemented | G04 | HELD | Isha / Ritu | No. Stage G module absent. |
| 61 | `test_t_g1_01_unknown_plan_format_refused` | `unit/test_stage_g_policy.py` | G.T-G1-01 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 62 | `test_t_g1_02_classifier_counts_match_fixed_fixture_plan` | `unit/test_stage_g_policy.py` | G.T-G1-02 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 63 | `test_t_g1_03_stack_not_in_policy_requires_approval` | `unit/test_stage_g_policy.py` | G.T-G1-03 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 64 | `test_t5_09_replacement_requires_explicit_approval` | `unit/test_stage_g_replacement_audit.py` | G.T5-09 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 65 | `test_t5_11_audit_entry_complete_for_approval_apply_result_and_verification` | `unit/test_stage_g_replacement_audit.py` | G.T5-11 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 66 | `test_t_g10_01_every_uat_step_writes_audit_row` | `unit/test_stage_g_replacement_audit.py` | G.T-G10-01 not implemented | G03 | HELD | Dev / Zoya | No. Stage G module absent. |
| 67 | `test_t_g11_01_uat_auto_apply_with_replace_still_needs_approval` | `unit/test_stage_g_replacement_audit.py` | G.T-G11-01 not implemented | G02 | HELD | Kabir / Zoya | No. Stage G module absent. |
| 68 | `test_t_sec_g1_installation_token_lifetime_and_scope` | `unit/test_stage_g_security.py` | G.T-SEC-G1 not implemented | G01 | HELD | Dev / Zoya | No. Stage G module absent. |
| 69 | `test_t_sec_g2_oidc_trust_uses_exact_claims_and_role_per_target` | `unit/test_stage_g_security.py` | G.T-SEC-G2 not implemented | G01 | HELD | Dev / Zoya | No. Stage G module absent. Real trust stays pending. |
| 70 | `test_t_sec_g3_no_long_lived_aws_key_pattern` | `unit/test_stage_g_security.py` | G.T-SEC-G3 not implemented | G01 | HELD | Dev / Zoya | No. Stage G module absent. |
| 71 | `test_s_03_dependency_scan_has_no_unaccepted_high_finding` | `unit/test_stage_g_security.py` | G.S-03 not implemented | I04 | HELD | Vikram / Zoya | No. Stage G module absent. |
| 72 | `test_s_04_tenant_isolation_for_approvals_plans_and_apply_status` | `unit/test_stage_g_security.py` | G.S-04 not implemented | I04 | HELD | Vikram / Zoya | No. Stage G module absent. |
| 73 | `test_h_imp_1_pilot_lists_the_end_to_end_steps_in_order` | `unit/test_stage_h_import_pilot.py` | H-IMP-1 not implemented | H03 | HELD | Dev / Zoya | No. `app.services.import_pilot` absent. |
| 74 | `test_h_imp_1_a_failed_step_stops_the_pilot_before_import` | `unit/test_stage_h_import_pilot.py` | H-IMP-1 not implemented | H03 | HELD | Dev / Zoya | No. Pilot module absent. |
| 75 | `test_h_imp_2_no_import_runs_without_owner_approved_target_account` | `unit/test_stage_h_import_pilot.py` | H-IMP-2 not implemented | H03 | HELD | Dev / Zoya | No. Pilot module absent. |
| 76 | `test_h_imp_2_unverified_data_sharing_uses_sanitized_sample_source` | `unit/test_stage_h_import_pilot.py` | H-IMP-2 not implemented | H03 | HELD | Dev / Zoya | No. Pilot module absent. |
| 77 | `test_update_and_delete_on_audit_rows_are_refused_for_every_role` | `unit/test_stage_i_audit.py` | T-SI-10 not implemented | I02 | STALE | Arjun / Aman | Yes vs product. `0002` grants SELECT/INSERT only and installs append-only triggers. `test_t_b1_03_history_tables_are_append_only` already covers owner and app. Test imports missing `app.db.audit_guard`. Rewrite to the current contract. |
| 78 | `test_audit_read_is_403_for_viewer_and_requester_and_200_for_admin_and_auditor` | `unit/test_stage_i_audit.py` | T-SI-11 not implemented | I02 | STALE | Arjun / Aman | Yes vs product. `GET /{slug}/audit` uses `read_audit` = auditor, admin. DB tests already assert viewer 403 and auditor 200. Test imports missing `app.testing.stage_i`. Rewrite to the real route, including requester 403. |
| 79 | `test_ten_concurrent_claims_from_two_processes_give_one_winner_and_one_lease` | `unit/test_stage_i_concurrency.py` | T-SI-01 not implemented | B04 | HELD | Arjun / Aman | No. `app.store.coordination` absent. Two-process helper not built. I held. |
| 80 | `test_clone_removal_in_one_process_never_removes_a_folder_claimed_by_another` | `unit/test_stage_i_concurrency.py` | T-SI-02 not implemented | B05 | HELD | Tanvi / Aman | No. Coordination helper absent. |
| 81 | `test_expired_lease_is_recovered_once_with_two_processes` | `unit/test_stage_i_concurrency.py` | T-SI-03 not implemented | B05 | HELD | Tanvi / Aman | No. Coordination helper absent. |
| 82 | `test_scheduled_discovery_slot_creates_exactly_one_run_with_two_processes` | `unit/test_stage_i_concurrency.py` | T-SI-04 not implemented | D04 | HELD | Neha / Ritu | No. Coordination helper absent. D04 held. |
| 83 | `test_events_held_by_a_long_transaction_are_delivered_in_id_order_after_commit` | `unit/test_stage_i_concurrency.py` | T-SI-19 not implemented | B06 | HELD | Rohan / Aman | No. `EventHoldSimulator` absent. |
| 84 | `test_migration_round_trip_runs_through_the_migration_role_only` | `unit/test_stage_i_database.py` | T-SI-05 not implemented | I02 | HELD | Arjun / Aman | No. `app.ops.managed_db` absent. |
| 85 | `test_restore_drill_matches_source_row_counts_and_audit_rows_within_recovery_targets` | `unit/test_stage_i_database.py` | T-SI-06 not implemented | I02 | HELD | Arjun / Aman | No. Restore helper absent. |
| 86 | `test_application_role_has_no_ddl_and_the_api_refuses_an_owner_role` | `unit/test_stage_i_database.py` | T-SI-07 not implemented | I02 | HELD | Arjun / Aman | No. `app.startup_checks` absent. Frozen `main.py` has no owner-role refusal. |
| 87 | `test_plain_or_unverified_database_connection_is_refused_outside_local_development` | `unit/test_stage_i_database.py` | T-SI-08 not implemented | I02 | HELD | Arjun / Aman | No. `app.db.tls` absent. |
| 88 | `test_storage_and_backup_encryption_flags_are_recorded_as_status_only` | `unit/test_stage_i_database.py` | T-SI-09 not implemented | I02 | HELD | Arjun / Aman | No. `app.ops.encryption_status` absent. Live encryption evidence stays pending. |
| 89 | `test_content_security_policy_is_set_on_every_web_response` | `unit/test_stage_i_hardening.py` | T-SI-15 not implemented | I01 | HELD | Omkar / Zoya | No. `web/next.config.ts` sets other headers and states CSP is not set. |
| 90 | `test_lock_file_added_changed_or_deleted_in_a_cursor_diff_is_rejected` | `unit/test_stage_i_hardening.py` | T-SI-17 not implemented | F01 | STALE | Karan / Zoya | Yes vs product. `iac_static_checks` refuses lock add/change/delete. Passing `test_F1_1_lock_file_change_by_agent_is_refused_by_a_lock_rule` already covers this. Test imports missing `check_lock_file_diff`. Rewrite to `check_stack_files`. |
| 91 | `test_python_lock_file_exists_and_the_image_build_installs_from_it` | `unit/test_stage_i_hardening.py` | T-SI-18 not implemented | I01 | HELD | Omkar / Zoya | No. No `requirements.lock` or `uv.lock` under `api/`. |
| 92 | `test_write_only_endpoint_refuses_an_oversized_body_and_returns_the_fingerprint_only` | `unit/test_stage_i_secrets.py` | T-SI-12 not implemented | I03 | HELD | Sana / Zoya | No. `app.secrets.write_only` absent. |
| 93 | `test_sentinel_in_secrets_manager_stub_never_leaks_and_a_revoked_reference_is_refused` | `unit/test_stage_i_secrets.py` | T-SI-13 not implemented | I03 | HELD | Sana / Zoya | No. Secrets Manager stub modules absent. |
| 94 | `test_secret_leak_scan_finds_planted_sentinels_and_reports_zero_on_clean_trees` | `unit/test_stage_i_secrets.py` | T-SI-14 not implemented | I03 | HELD | Sana / Zoya | No. `app.security.secret_scan` absent. |
| 95 | `test_guardrail_finds_no_queue_cache_search_or_second_ai_provider` | `unit/test_stage_i_security.py` | T-SI-20 not implemented | I04 | HELD | Vikram / Zoya | No. `app.guardrails` absent. |
| 96 | `test_old_mcp_token_and_old_agent_session_are_refused_after_rotation` | `unit/test_stage_i_security.py` | T-SI-21 not implemented | I03 | HELD | Sana / Zoya | No. `app.auth.token_rotation` absent. |
| 97 | `test_architect_review_reports_no_open_high_or_critical_finding` | `unit/test_stage_i_security.py` | T-SI-22 not implemented | I04 | HELD | Vikram / Zoya | No. `docs/reviews/architect-review.md` absent. Passes only on real independent sign-off. |
| 98 | `test_stage_i_gate_and_qa_acceptance_are_recorded_in_decisions` | `unit/test_stage_i_security.py` | T-SI-23 not implemented | I04 | HELD | Vikram / Zoya | No. `docs/decisions.md` has no Stage I gate acceptance. Never self-recorded. |
| 99 | `test_t_j5_01_company_identity_session_expires_and_is_refused_after_revocation` | `unit/test_stage_j_agent_identity.py` | J.5 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `issue()` takes no `identity=` argument. |
| 100 | `test_t_j5_02_shared_mcp_token_never_appears_in_a_tool_argument` | `unit/test_stage_j_agent_identity.py` | J.5 not implemented; no phase file | J02 | HELD | Sana / Aman | No. Arg guard matches `sbe_agent_` session credentials only, not a shared MCP token sentinel. |
| 101 | `test_t_j6_01_retried_or_cancelled_twice_gives_one_execution_and_one_audit_trail` | `unit/test_stage_j_background_runs.py` | J.6 not implemented; no phase file | J01 | HELD | Kabir / Zoya | No. `app.services.background_runs` absent. |
| 102 | `test_t_j6_02_run_past_its_timeout_is_stopped_marked_failed_and_releases_its_lease` | `unit/test_stage_j_background_runs.py` | J.6 not implemented; no phase file | J01 | HELD | Kabir / Zoya | No. Background runner absent. |
| 103 | `test_t_j7_01_two_clients_share_no_state_key_role_credential_or_audit_namespace` | `unit/test_stage_j_client_isolation.py` | J.7 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `app.services.clients` absent. |
| 104 | `test_t_j7_02_onboarding_creates_separate_references_and_refuses_a_duplicate_name` | `unit/test_stage_j_client_isolation.py` | J.7 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `app.services.client_onboarding` absent. |
| 105 | `test_t_j3_01_managed_connection_without_verified_tls_is_refused` | `unit/test_stage_j_managed_db.py` | J.3 not implemented; no phase file | J02 | HELD | Sana / Aman | No. Engine path has no managed TLS refusal. |
| 106 | `test_t_j3_02_migrations_go_up_and_down_on_a_clean_instance_with_runtime_role` | `unit/test_stage_j_managed_db.py` | J.3 not implemented; no phase file | J02 | HELD | Sana / Aman | No. Body is `pytest.fail` asking to move to `tests/db`. |
| 107 | `test_t_j2_01_removed_member_loses_access_on_the_next_request` | `unit/test_stage_j_offboarding.py` | J.2 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `app.services.offboarding` absent. |
| 108 | `test_t_j1_01_wrong_audience_or_expired_token_is_refused_with_401[wrong-audience]` | `unit/test_stage_j_oidc_identity.py` | J.1 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `auth_mode=oidc` still answers 503. |
| 109 | `test_t_j1_01_wrong_audience_or_expired_token_is_refused_with_401[expired]` | `unit/test_stage_j_oidc_identity.py` | J.1 not implemented; no phase file | J02 | HELD | Sana / Aman | No. Same 503 path. |
| 110 | `test_t_j1_02_unreachable_identity_provider_refuses_every_admin_route` | `unit/test_stage_j_oidc_identity.py` | J.1 not implemented; no phase file | J02 | HELD | Sana / Aman | No. OIDC verifier absent. |
| 111 | `test_t_j1_03_mapped_group_gives_admin_and_unmapped_group_gets_no_role` | `unit/test_stage_j_oidc_identity.py` | J.1 not implemented; no phase file | J02 | HELD | Sana / Aman | No. Group mapping absent. |
| 112 | `test_t_j1_04_project_isolation_is_unchanged_for_oidc_users` | `unit/test_stage_j_oidc_identity.py` | J.1 not implemented; no phase file | J02 | HELD | Sana / Aman | No. OIDC identity absent. |
| 113 | `test_t_j4_01_audit_output_contains_no_database_credential` | `unit/test_stage_j_secrets_audit.py` | J.4 not implemented; no phase file | J02 | HELD | Sana / Aman | No. `clean_detail` still keeps a short allow-listed string, including a credential URL. |
| 114 | `test_stage_k_03_t_k_04_target_environment_must_match_its_account_and_is_refused_with_400` | `unit/test_stage_k_03_targets_stacks.py` | K-3 waits on OWN-1 owner item | K02 | HELD | Ananya / Ritu | No. `add_target` stores `body.environment` and does not compare it with the account environment. |
| 115 | `test_stage_k_03_t_k_05_a_read_only_stack_list_route_exists_under_the_project_path` | `unit/test_stage_k_03_targets_stacks.py` | K-3 waits on OWN-2 owner item | K02 | HELD | Ananya / Ritu | No. `projects_api` has no `GET /api/v1/projects/{slug}/stacks`. POST stacks exists on project admin. |
| 116 | `test_stage_k_04_t_k_09_pending_integrations_no_longer_say_there_is_no_endpoint` | `unit/test_stage_k_04_wizard_forms.py` | K-4 waits on OWN-4 owner item | K01 | HELD | Sana / Ritu | No. `web/lib/onboarding.ts` still contains both stale pending strings. |

## STALE and OBS: close by rewriting assertions

These 15 cases can be closed without new product work, by rewriting the test to the current contract and then running it on a stated revision. Xfail remains not a pass until that run.

| Test id | Category | Rewrite to |
|---|---|---|
| `test_t1_05_validate_accepts_vpc_name` | OBS | Assert `vpc_id` (`vpc-mock-01`), refuse a VPC name |
| `test_t1_07_non_member_gets_403` | OBS | Assert 404; keep the existing 404 neighbour |
| `test_b4_03_mcp_tool_is_named_create_request` | OBS | Assert `create_request_from_cursor` |
| `test_t_e22_01_import_block_for_a_non_eligible_item_is_refused` | OBS | Cursor-submitted diff; refuse a non-eligible import |
| `test_t_e22_02_generated_configuration_keeps_the_lock_file_pin` | OBS | Cursor-submitted diff keeps the lock pin |
| `test_T_F2_01_stage_f_fmt_violation_becomes_needs_correction` | STALE | Real assertion on ValidationService / worker fmt → NeedsCorrection |
| `test_T_F2_02_stage_f_validate_error_becomes_needs_correction` | STALE | Real assertion on validate → NeedsCorrection |
| `test_T_F2_03_stage_f_workspace_deleted_after_the_run` | STALE | Job folder absent after success and failure |
| `test_T_F13_01_network_call_from_inside_validator_fails` | STALE | `--network none` on the validator run |
| `test_T_F13_03_runaway_step_killed_at_time_limit` | STALE | Per-step timeout / wall clock |
| `test_T_F13_04_workspace_deleted_after_run_on_success_and_failure` | STALE | Job folder removed on success and failure |
| `test_T_F7_04_init_succeeds_with_network_disabled_using_only_the_mirror` | STALE | Offline init from `/opt/mirror` with network disabled |
| `test_update_and_delete_on_audit_rows_are_refused_for_every_role` | STALE | Current append-only grants and triggers (T-B1-03) |
| `test_audit_read_is_403_for_viewer_and_requester_and_200_for_admin_and_auditor` | STALE | Real `GET /{slug}/audit` with `read_audit` |
| `test_lock_file_added_changed_or_deleted_in_a_cursor_diff_is_rejected` | STALE | `check_stack_files` lock-file rule (F1.1) |

F02 and F03 on cand5 are provisional PASS on other tests. These STALE rows are still xfail until the placeholder bodies are replaced and independently run.

## C–F REQ xfails that block acceptance

18 cases. Accepted C–F remains 0/19 while these stay xfail. F04 is returned and unverified.

| Test id | Task |
|---|---|
| `test_t_e20_01_fresh_active_session_is_connected` | E04 |
| `test_t_e20_02_active_lease_makes_the_agent_busy` | E04 |
| `test_t_e20_04_background_mode_shows_background_not_configured` | E04 |
| `test_t_e17_01_submit_returns_accepted_or_validation_failed` | F04 |
| `test_t_e17_02_resubmission_creates_revision_sequence_two` | F04 |
| `test_t_e17_03_attempts_beyond_the_retry_limit_are_refused_at_the_mcp_layer` | F04 |
| `test_T_F4_01_same_stack_blocked_with_the_other_request_code` | F05 |
| `test_T_F4_02_different_stack_allowed` | F05 |
| `test_T_F12_01_validation_events_arrive_in_order_including_a_retry` | F06 |
| `test_T_F12_01_migration_0010_adds_the_validation_event_types` | F06 |
| `test_T_F12_02_restart_during_run_marks_interrupted_and_removes_workspace` | F06 |
| `test_T_F12_03_log_excerpt_is_capped_and_has_no_secret_value` | F06 |
| `test_T_F11_01_base_moved_without_overlap_reapplies_patch_and_makes_new_commit` | F05 |
| `test_T_F10_01_mcp_response_shape_follows_domain_model` | F04 |
| `test_T_F10_02_request_state_becomes_failed_with_retry_limit_reason` | F04 |
| `test_T_F10_03_two_concurrent_runs_on_one_stack_are_serialized` | F04 |
| `test_T_F10_04_runs_on_different_stacks_are_not_blocked` | F04 |
| `test_T_F10_05_minimum_interval_refused_with_retry_hint` | F04 |

C–F OBS (5) and C–F STALE F rows (7) also keep the suite from a clean pass. They are listed above, not in this REQ table.

## G–K HELD xfails

83 cases. Released on 2026-12-30 at 14:36 (D-029); they stay expected failures until built. T-SI-19 is now in `test_stage_i_event_hold.py`, T-SI-20 in `test_stage_i_guardrail.py`, T-SI-22 and 23 in `test_stage_i_signoff.py`. `request.completed` is G03 and is included.

G (41): T5-01, T5-05, T5-06, T5-07, T5-08, T5-10, T5-12, T-G8-01, T-G9-01, T5-02, T5-03, T5-04, T-G2-01, T-G2-02, T-G2-03, T-G2-04, T-G-IMP-01, T-G-IMP-02, T-G5-01, T-G5-02, T-G6-01, T-G6-02, T-G3-01, T-G3-02, T-G3-03, T-G3-04, T-G4-01, T-G4-02, T-G4-03, T-G1-01, T-G1-02, T-G1-03, T5-09, T5-11, T-G10-01, T-G11-01, T-SEC-G1, T-SEC-G2, T-SEC-G3, S-03, S-04. Plus `request.completed` (row 4).

H (4): H-IMP-1 list steps, H-IMP-1 failed step stops, H-IMP-2 unapproved account, H-IMP-2 sanitized sample.

I HELD (19): T-SI-01, 02, 03, 04, 05, 06, 07, 08, 09, 12, 13, 14, 15, 18, 19, 20, 21, 22, 23. T-SI-10, T-SI-11 and T-SI-17 are STALE, not HELD.

J (15): J.5 ×2, J.6 ×2, J.7 ×2, J.3 ×2, J.2 ×1, J.1 ×5, J.4 ×1.

K (3): T-K-04 OWN-1, T-K-05 OWN-2, T-K-09 OWN-4.

## API skips: 16 (not a pass)

Confirmed from the same cand5 `-ra` summary. Skip line counts sum to 16.

| Group | Count | File | Reason on cand5 | Task | Category |
|---|---:|---|---|---|---|
| `users.status` has no runtime update path | 1 | `db/test_m6_users_update_column_grant.py::test_m6_4` | no runtime user-update function; `test_m6_3` now runs the migration 0007 `status` grant (B01, container run pending) | B02 | REQ (decision), SEC |
| Real validator worker not opted in | 1 | `db/test_validation_app_real.py` | no real validator worker (`SBE_REAL_VALIDATOR_WORK`) | F03 | REQ |
| Real validator worker not opted in | 2 | `unit/test_validation_real_validator.py` | no real validator worker (`SBE_REAL_VALIDATOR_WORK`) | F03 | REQ |
| E2E opt-in (`SBE_E2E=1` not set) | 10 | `e2e/test_t_c15` (2), `c16` (1), `c4` (1), `c5` (2), `c9` (4) | acceptance stack not running | C02 / C03 | REQ, SEC |
| Windows path compare | 1 | `unit/test_e2e_mount_check.py` | Windows paths are compared case-insensitively | R03 | REQ |

T-C15 e2e was NOT RUN on this isolated suite.

## API deselected: 7 (not a pass)

`api/pyproject.toml` addopts: `-m 'not cursor_real'`. Seven tests in `unit/test_stage_e_a_session_gate.py` are marked `cursor_real` and also skipped with reason E.11 needs the owner's Cursor setup:

- `test_e11_1_owner_opens_terraform_ui_in_cursor_and_the_mcp_status_is_connected`
- `test_e11_2_cursor_agent_claims_edits_the_stack_directory_and_submits`
- `test_e11_3_cursor_instruction_creates_a_cursor_origin_request_visible_on_the_dashboard`
- `test_e11_4_real_test_results_are_recorded_with_the_owners_confirmation`
- `test_t_e_real_01_dashboard_request_to_cursor_to_diff`
- `test_t_e_real_02_cursor_request_appears_on_the_dashboard`
- `test_t_e_real_03_stopping_the_agent_leads_to_lease_expiry_not_a_platform_crash`

Task E02. Category EXT. Owner Priya / Zoya. Genuine Cursor IDE run. Pending.

## Out of this API count

Playwright fixme and skip cases are not in the 116. They stay a separate browser register. Conditional skips that must not fire on a release run still include no database URL, missing web mount, no symlink and no git.
