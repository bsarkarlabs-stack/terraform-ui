# Xfail, skip and fixme register

Static triage by Meera Shah (QA Lead), base `66f539c` plus uncommitted edits. No tests were run. This is not a verdict on any task.

Categories: **REQ** = achievable locally, so it is required work. **EXT** = needs a genuine external service. **OBS** = obsolete, rewrite to the approved contract. **STALE** = behaviour appears built, marker is out of date. **OPT** = optional, needs a recorded decision. **SEC** = security relevant. Owner = writer / verifier of the task in TASKS.md.

## Rules for closing a row

- The marker is removed and the case passes on a stated revision, verified by the second name.
- Many F and G bodies are placeholders (`NotImplementedError`, `_stage_g`), and fixme specs may be unproven. Write real assertions first. Removing a marker is not enough.
- OBS rows keep equivalent coverage. Do not delete a case without a replacement assertion.
- "Owner item" reasons (OWN-1, 2, 4, 6) do not wait for the human owner. Decide and record locally.

## API xfail: 132 static instances

| Group | Count | Files (under api/tests) | Task | Category | Owner | Exit condition |
|---|---:|---|---|---|---|---|
| **E23-1** session credential: token in tool arguments and claim output, no per-session check | 5 | contract/test_mcp_session_binding (2), db/test_stage_e_a_session_audit (2), unit/test_stage_e_a_session_gate (1) | E01 | REQ, SEC | Priya / Zoya | Credential issued once, stored as SHA-256, required by every tool, refused across projects, absent from arguments, output and logs |
| Terraform MCP entry in `.cursor/mcp.json` | 1 | contract/test_hashicorp_mcp_config | E01 | OPT | Priya / Zoya | Add read-only isolated entry, or retire with a recorded decision |
| Old contract wording: `vpc_name` vs `vpc_id` | 1 | unit/test_stage_ab_a_portal | C01 | OBS | Isha / Aman | Assert `vpc_id` |
| Old contract wording: non-member 403 vs 404 | 1 | unit/test_stage_ab_a_portal | B02 | OBS, SEC | Sana / Aman | Assert 404 (master 17.6) |
| Old tool name `create_request` | 1 | unit/test_stage_ab_b_backend | E01 | OBS | Priya / Zoya | Assert `create_request_from_cursor` |
| `request.completed` has no emitter | 1 | unit/test_stage_ab_b_backend | G03 | REQ | Dev / Zoya | Emitted after simulated apply and verification |
| E.17 validation feedback loop | 3 | unit/test_stage_e_b_validation_loop | F04 | REQ | Kabir / Zoya | Outcome returned, resubmit is sequence 2, retry limit enforced |
| E.20 agent status labels | 3 | unit/test_stage_e_b_agent_status | E04 | REQ | Tanvi / Aman | connected, busy, background_not_configured |
| E.22 platform builds import blocks | 2 | unit/test_stage_e_b_import_config | D02 | OBS, SEC | Aditya / Zoya | Tests ask the platform to generate Terraform, which is forbidden. Rewrite to check a Cursor-submitted diff (eligibility, lock pin) |
| F.1 lock file change refused | 1 | unit/test_stage_f_static_checks | F01 | REQ, SEC | Karan / Zoya | Lock rule refuses the agent diff |
| F.2 fmt, validate, workspace removal | 3 | unit/test_stage_f_conflict_and_validator | F03 | REQ | Karan / Zoya | Check-only validators drive NeedsCorrection |
| F.13 validator isolation | 3 | unit/test_stage_f_conflict_and_validator | F02 | REQ, SEC | Omkar / Zoya | No network, time limit, cleanup |
| F.7 offline init from mirror | 1 | unit/test_stage_f_context_and_trust | F02 | REQ, SEC | Omkar / Zoya | Init passes with network disabled |
| F.3, F.11 local branch and base movement | 5 | unit/test_stage_f_local_branch | F05 | REQ, SEC | Karan / Zoya | Commit only on request branch, overlap refused, no network push |
| F.4 one open request per stack | 2 | unit/test_stage_f_conflict_and_validator | F05 | REQ | Karan / Zoya | Same stack blocked, other stack allowed |
| F.10 retry, serialization, response shape | 5 | unit/test_stage_f_retry_and_errors | F04 | REQ | Kabir / Zoya | Includes a recorded decision on the F10-1 shape |
| F.12 events, restart, log excerpt | 4 | unit/test_stage_f_events | F06 | REQ, SEC | Neha / Ritu | Ordered events, interrupted run cleaned, excerpt has no secret |
| G policy, approval, plan, replacement gate | 16 | unit/test_stage_g_policy, _approval, _plan, _replacement_audit (T5-09, T-G11-01) | G02 | REQ, SEC | Kabir / Zoya | Default deny, write-once, bound, expiring approval (D-012). Reword T-G11-01 without auto-apply |
| G apply, verification, audit chain | 10 | unit/test_stage_g_apply (8), _replacement_audit (T5-11, T-G10-01) | G03 | REQ, SEC | Dev / Zoya | Simulated exact saved apply, serialized, audited. Real T5-10 stays pending |
| T5-01 UAT applies without approval | 1 | unit/test_stage_g_apply | G02 | OBS, SEC | Kabir / Zoya | Contradicts D-012. Replace with "UAT without approval is refused" |
| G plan view and redaction | 3 | unit/test_stage_g_plan_view | G04 | REQ, SEC | Isha / Ritu | Replace highlighted, values redacted, live update |
| G import and ownership | 6 | unit/test_stage_g_import | H03 | REQ, SEC | Dev / Zoya | No destroy or replace, no raw state, ownership changes only after verification |
| G token, OIDC trust, key scan | 3 | unit/test_stage_g_security | G01 | REQ, SEC | Dev / Zoya | Test-only identities. Real trust stays pending |
| G S-03 dependency scan, S-04 tenant isolation | 2 | unit/test_stage_g_security | I04 | REQ, SEC | Vikram / Zoya | Offline scan data or recorded pending, isolation proven |
| H import pilot | 4 | unit/test_stage_h_import_pilot | H03 | REQ, SEC | Dev / Zoya | Synthetic pilot. Stops on failed step or unapproved target |
| T-SI-01 claim race | 1 | unit/test_stage_i_concurrency | B04 | REQ | Arjun / Aman | Two processes on PostgreSQL, one lease |
| T-SI-02, 03 clone race and expiry | 2 | unit/test_stage_i_concurrency | B05 | REQ | Tanvi / Aman | Two-process proof |
| T-SI-04 scheduled discovery slot | 1 | unit/test_stage_i_concurrency | D04 | REQ | Neha / Ritu | Exactly one run |
| T-SI-19 late commit event order | 1 | unit/test_stage_i_concurrency | B06 | REQ | Rohan / Aman | Id order after commit |
| T-SI-05 to 11 database, TLS, encryption status, audit | 7 | unit/test_stage_i_database (5), _audit (2) | I02 | REQ, SEC | Arjun / Aman | Real local PostgreSQL. Live encryption evidence stays pending |
| T-SI-15, 16, 18 CSP, image digests, lock file | 3 | unit/test_stage_i_hardening | I01 | REQ, SEC | Omkar / Zoya | SI-16: pin the digest or remove the optional placeholder service |
| T-SI-17 lock file in Cursor diff | 1 | unit/test_stage_i_hardening | F01 | REQ, SEC | Karan / Zoya | Add, change and delete refused |
| T-SI-12 to 14, 21 secrets and token rotation | 4 | unit/test_stage_i_secrets (3), _security (1) | I03 | REQ, SEC | Sana / Zoya | Sentinels never leak, old token refused |
| T-SI-20, 22, 23 guardrail and gate records | 3 | unit/test_stage_i_security | I04 | REQ, SEC | Vikram / Zoya | 22 and 23 pass only on real independent sign-off, never self-recorded |
| J.1 to J.5, J.7 identity, offboarding, DB, audit, client isolation | 13 | unit/test_stage_j_oidc_identity (5), _offboarding (1), _managed_db (2), _secrets_audit (1), _agent_identity (2), _client_isolation (2) | J02 | REQ, SEC | Sana / Aman | Fake OIDC. Move T-J3-02 to tests/db. Real IdP and managed DB stay pending |
| J.6 background runs | 2 | unit/test_stage_j_background_runs | J01 | REQ | Kabir / Zoya | Idempotent cancel, timeout releases lease |
| K-3 target environment rule, stack list route | 2 | unit/test_stage_k_03_targets_stacks | K02 | REQ, SEC | Ananya / Ritu | Decide OWN-1 and OWN-2, then build |
| K-4 stale pending text | 1 | unit/test_stage_k_04_wizard_forms | K01 | REQ | Sana / Ritu | `web/lib/onboarding.ts` corrected |
| K-5 ASIA temporary key refusal | 4 | unit/test_stage_k_05_onboarding_security | K03 | STALE, SEC | Sana / Aman | `contains_secret` already matches ASIA on all four paths. Confirm XPASS, remove marker |

Totals: REQ 121, OBS 6, STALE 4, OPT 1, EXT 0.

**Reconciliation gap.** The diagnostic run reported 127 xfailed, 5 fewer than this static count. The 4 STALE cases should be strict XPASS failures (probably among the 30 failed, not checked). One case is unexplained. Recount from the next run's `-rxX` output.

## API skips and deselections

The split of the 13 skips is inferred from the markers for a Windows host run. Confirm with `-rs`.

| Group | Count | Files | Task | Category | Owner | Exit condition |
|---|---:|---|---|---|---|---|
| E2E opt-in (`SBE_E2E=1` not set) | 10 | e2e/test_t_c4, c5, c9, c15, c16 | C02 | REQ, SEC | Neha / Ritu | Run against the local stack |
| `users.status` has no runtime update path | 2 | db/test_m6_users_update_column_grant | B02 | REQ (decision), SEC | Sana / Aman | Keep grant absent and assert refusal, or add with J02 offboarding |
| fd-based rmtree, not on Windows | 1 | unit/test_workspace_cleanup | B05 | REQ | Tanvi / Aman | Pass in the Linux container |
| `cursor_real` deselected (E11, T-E-real) | 7 | unit/test_stage_e_a_session_gate | E02 | EXT | Priya / Zoya | Genuine Cursor IDE run. Pending |

Conditional skips also exist and must not fire on the release run: no database URL (tests/db, tests/security), web folder not mounted (contract/test_web_api_contract, 3), no symlink, no git.

## Playwright: 74 fixme declarations and 4 conditional skips (not in the API counts)

| Group | Count | Files (under web/e2e) | Task | Category | Owner | Exit condition |
|---|---:|---|---|---|---|---|
| Agent views needing API fields | 5 | acceptance/t-e-agent-views | E04 | REQ | Tanvi / Aman | Fields served, specs pass |
| Cursor journeys, enrollment, revoke, heartbeat, simulated creates | 17 | stages/e/stage-e-cursor | E02 (also E01, E04, J01) | REQ, SEC | Priya / Zoya | Simulated agent in browser |
| Owner-run Cursor (T-E-real-01 to 03) | 3 | stages/e/stage-e-cursor | E02 | EXT | Priya / Zoya | Genuine IDE. Pending |
| Validation panel | 11 | stages/f | F06 | REQ, SEC | Neha / Ritu | Real validator results in UI |
| F5-3 real Cursor run | 1 | stages/f | F06 | EXT | Neha / Ritu | Genuine E and isolated runner |
| Approval, apply, import, tenant isolation | 14 | stages/g | G04 | REQ, SEC | Isha / Ritu | Simulated flow in browser |
| T5-01 apply without approval | 1 | stages/g/approval-decisions | G04 | OBS, SEC | Isha / Ritu | Rewrite per D-012 |
| Pilots and account check | 8 | stages/h | H01 to H03 | REQ, SEC | Ananya, Aditya, Dev | Synthetic targets |
| CSP (2), secrets echo (1), audit read (1) | 4 | stages/i | I01, I03, I02 | REQ, SEC | Omkar, Sana, Arjun | Local stubs |
| SSO, offboarding, client onboarding | 6 | stages/j | J02 | REQ, SEC | Sana / Aman | Fake OIDC |
| Onboarding forms, environment mismatch | 4 | stages/k | K02 | REQ | Ananya / Ritu | Forms built |
| Skip: seeded target has no VPC | 3 | flows.spec | C02 | REQ | Neha / Ritu | Seed a fixture VPC so they run |
| Skip: mock API port not set | 1 | acceptance/gap2-target-stack-forms | K02 | REQ | Ananya / Ritu | Run with the mock configured |

Fixme totals: REQ 69, EXT 4, OBS 1.
