# Laptop 2 handover

Writer: Laptop 2 only (Development Lead). Laptop 1 reads it and answers in `docs/TASK_REGISTER.md`. Do not paste
secrets, tokens, `.env` values, account IDs or long logs here.

## Task state

| Task ID | State (Pending, Active, Completed, Blocked) | Developer | Independent QA | Branch commit SHA | Updated |
|---|---|---|---|---|---|
| L2-SETUP | Completed | Lead | NOT RUN (development only) | 6c9f67b | 2026-12-30 18:26 IST |
| K01 | Completed | Frontend | NOT RUN | 13f026615ff52e33c3c701e8a220769607602e7f | 2026-12-30 18:32 IST |
| I03-A | Completed | Backend / Lead isolation fix | NOT RUN | f740fd9 | 2026-12-30 18:31 IST |
| I02-A | Completed | Database | NOT RUN | de108f25945b249b5e472b0fa74a0cd721623e04 | 2026-12-30 18:48 IST |
| I01-A | Completed | Lead (Reliability agent not launched; memory under 2 GB) | NOT RUN | 1e291aaafb70a7b3107186a56e776a2669dcca05 | 2026-12-30 18:55 IST |
| GRD-1 | Completed | Senior | NOT RUN | 4d391f6d02dc27136d9811e1ee127c2e7a1a9180 | 2026-12-30 18:42 IST |
| K02 | Completed | Lead (gap close; agents not launched; free memory under 2 GB) | NOT RUN | f98cb747c2f8e5573b3e507cb66ac44bac834353 | 2026-12-30 19:00 IST |
| K03 | Completed | Lead (Backend and Frontend agents not launched; free memory under 2 GB) | NOT RUN | bc6909968c4b60168596b2758e943a9b51789915 | 2026-12-30 18:51 IST |
| PERF-01 | Completed | Lead (Reliability agent not launched; memory under 2 GB) | NOT RUN | 19187e2824bef470b6bafedafa6850463c20160f | 2026-12-30 18:58 IST |
| I02-B | Blocked | - | - | - | 2026-12-30 18:54 IST |
| K04 (wave 3, closed) | Pending | - | - | - | - |
| K05 (wave 3, closed) | Pending | - | - | - | - |
| I01-B (wave 3, closed) | Pending | - | - | - | - |
| I04-PREP (wave 3, closed) | Pending | - | - | - | - |
| J02 (wave 3, closed) | Pending | - | - | - | - |

## Requests to Laptop 1

Changes needed in a restricted file, scope questions, or blockers.

| No. | Task | File or decision | Exact change needed | Blocks work? | State |
|---|---|---|---|---|---|
| 1 | L2-SETUP | Docker Desktop / Laptop 1 QA | Run Docker, container pytest, Playwright and formal QA on Laptop 1 after Wave 1 code is pushed | No for development | Open |
| 2 | L2-SETUP | Host ruff / tsc baseline | Two E501 hits and LayoutProps tsc error exist on `e90ef59`; Laptop 2 will not edit those restricted files | No | Open |
| 3 | I02-B | F04 and F05 return | TASK_REGISTER still shows F04 files not released and F05 waiting on F04. I02-B stays closed until both are returned | Yes for I02-B | Open |

## Handovers

Add the newest entry at the top. Copy this block.

### K02 gap · 2026-12-30 19:00 IST
Code commit:            f98cb747c2f8e5573b3e507cb66ac44bac834353
Based on:               a532989e70c9027283aa5954877139b6ece512a2
Developer / QA:         Lead / NOT RUN (development only; l2 agents not launched because free memory was under 2 GB)
What works now:         The stack form can enter an optional dependency as target-key:source-folder. A self dependency or a cycle is refused on the form and on POST /stacks with 400 on field depends_on. GET stacks still returns the C7 fields and also depends_on.
Files changed:          api/app/services/stack_admin.py, api/app/routers/project_admin_api.py, api/app/routers/projects_api.py, api/app/db/extensions.py, api/migrations/versions/0020_stack_dependencies.py, api/tests/unit/test_stage_k_03_targets_stacks.py, web/lib/target-stack-form.ts, web/lib/target-stack-form.test.ts, web/lib/actions/targets.ts, web/lib/actions/targets.test.ts, web/lib/api/stacks.ts, web/components/TargetForms.tsx, web/components/TargetForms.test.tsx, web/app/environments/page.tsx, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none. web/lib/api/targets.ts was not edited.
Migration:              0020_stack_dependencies, down_revision 0010_lifecycle_records. Table stack_dependencies.
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-K02 cycle helper and StackIn depends_on | test_stage_k_03_targets_stacks.py | host pytest | 7 passed | 0 | PASS |
| Neighbour K admin and account-id tests | K unit files | host pytest | 110 passed | 0 | PASS |
| Changed API lint | ruff | K02 files | clean | 0 | PASS |
| Full API types | mypy app | host mypy | 114 files | 0 | PASS |
| Form cycle, format and action refuse | target-stack-form, TargetForms, targets actions | vitest | included in 606 | 0 | PASS |
| Full web unit | npm test | vitest | 606 passed | 0 | PASS |
| Types | tsc --noEmit | web tsc | clean | 0 | PASS |
| Lint | eslint | web lint | clean | 0 | PASS |
| Live DB cycle and migration | test_target_stack_admin.py | docker pytest | - | - | NOT RUN |
| GAP-2 / GAP-3 browser | stage-k-onboarding-forms | playwright | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              7 K02 pytest, 606 vitest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: manage_project on stack create; cycle refused before insert; C7 list still member-only
Simulated parts:        host unit FakeEngine is not used for the new cycle path; helper tests cover the graph
Known defects:          a dependency may name a stack that is not created yet, so a later reverse edge can be refused as a cycle. Live migration 0020 is NOT RUN on this laptop.
Not run, with reason:   Docker, database pytest, Playwright, browser, formal QA — Laptop 1

### K03 · 2026-12-30 18:51 IST
Code commit:            bc6909968c4b60168596b2758e943a9b51789915
Based on:               55f1d9ee82b8c4a5afb668e5414b91afcddcade4
Developer / QA:         Lead / NOT RUN (development only; l2-backend and l2-frontend agents not launched because free memory was under 2 GB)
What works now:         Git, AWS, workflow and MCP connection references store a name only. Raw credentials, account IDs, ARNs and URLs are refused. A simulated test and retry answer unavailable, write a local audit row, and make zero outside calls. Flag connection_tests stays off: routes answer 404 and the accounts page shows no form.
Files changed:          api/app/services/connections.py, api/app/routers/connections_api.py, api/app/routers/extensions.py, api/tests/unit/test_stage_k_03_connections.py, web/app/accounts/page.tsx, web/app/accounts/ConnectionTests.tsx, web/app/accounts/actions.ts, web/app/accounts/page.test.tsx, web/lib/api/connections.ts, web/lib/api/connections.test.ts, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none. References stay in process memory, like I03-A.
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-K03 references, refusal, unavailable, audited retry, zero outside calls | test_stage_k_03_connections.py | host pytest | 7 passed | 0 | PASS |
| Flag off 404, flag on list/test/retry, wrong role 403, unknown project 404 | same file | host pytest | included in 7 passed | 0 | PASS |
| Neighbour I03 routes and feature flags | test_stage_i03_secrets_routes.py, test_feature_flags.py | host pytest | 35 passed with K03 | 0 | PASS |
| Changed API lint | ruff | K03 files | clean | 0 | PASS |
| Full API types | mypy app | host mypy | 114 files | 0 | PASS |
| Accounts page flag off and on | page.test.tsx | vitest | 2 passed | 0 | PASS |
| Connection client paths | connections.test.ts | vitest | 1 passed | 0 | PASS |
| Full web unit | npm test | vitest | 602 passed | 0 | PASS |
| Types | tsc --noEmit | web tsc | clean | 0 | PASS |
| Lint | eslint | web lint | clean | 0 | PASS |
| Full API lint | ruff check . | host ruff | 2 E501 in Laptop 1 F tests | 1 | FAIL (baseline, not edited) |
| Browser accounts path | Playwright | playwright | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              7 K03 pytest, 602 vitest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           connection_tests, tested off (404 / form hidden) and on in host tests. Default remains off. secret_input and token_rotation stay off.
Security and regression: manage_project on write and test; other project 404; existing GET /projects/{slug}/connections is unchanged
Simulated parts:        in-memory references; simulated test always unavailable; no outside call
Known defects:          references clear on API restart; live Git, AWS, workflow and MCP calls are not made
Not run, with reason:   Docker, container pytest, Playwright, browser, formal QA — Laptop 1

### K02 · 2026-12-30 19:05 IST
Code commit:            55f1d9ee82b8c4a5afb668e5414b91afcddcade4
Based on:               19187e2824bef470b6bafedafa6850463c20160f
Developer / QA:         Backend and Frontend / NOT RUN (development only)
What works now:         A target environment must match its AWS account. A mismatch is 400 on field environment, with no row and no audit. Project members can read GET /api/v1/projects/{slug}/stacks. The target form offers only the selected account environment. Duplicate keys, a wrong target and a missing pair are refused on the form.
Files changed:          api/app/routers/project_admin_api.py, api/app/routers/projects_api.py, api/app/services/stack_admin.py, api/tests/unit/test_stage_k_03_targets_stacks.py, api/tests/db/test_target_stack_admin.py, web/app/environments/page.tsx, web/components/TargetForms.tsx, web/components/TargetForms.test.tsx, web/lib/target-stack-form.ts, web/lib/target-stack-form.test.ts, web/lib/actions/targets.ts, web/lib/actions/targets.test.ts, web/lib/api/stacks.ts, web/e2e/stages/k/stage-k-onboarding-forms.spec.ts, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-K-04 and T-K-05 unit | test_stage_k_03 plus neighbour K admin tests | host pytest | 58 passed | 0 | PASS |
| K02 form rules and actions | target-stack-form, TargetForms, targets actions | vitest | 100 passed | 0 | PASS |
| Full web unit | npm test | vitest | 599 passed | 0 | PASS |
| Types | tsc --noEmit | web tsc | clean | 0 | PASS |
| Lint | ruff changed API files and eslint | host | clean | 0 | PASS |
| Full API types | mypy app | host mypy | 112 files | 0 | PASS |
| T-K-06 and live DB | test_target_stack_admin.py | docker pytest | - | - | NOT RUN |
| GAP-2 / GAP-3 browser | stage-k-onboarding-forms | playwright | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              58 pytest, 599 vitest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: stack list uses require_project read; other project and unknown project stay 404
Simulated parts:        unit FakeEngine for T-K-04
Known defects:          StackIn has no dependency field, so a cyclic dependency cannot be entered on the form. The M8 browser case still selects production, which a uat account no longer lists, so it stays fixme.
Not run, with reason:   Docker, database pytest, Playwright, browser, formal QA — Laptop 1

### PERF-01 · 2026-12-30 18:58 IST
Code commit:            19187e2824bef470b6bafedafa6850463c20160f
Based on:               1e291aaafb70a7b3107186a56e776a2669dcca05
Developer / QA:         Lead / NOT RUN (development only)
What works now:         Local scripts measure health response time, concurrent health calls, and a process memory sample. They refuse any host other than 127.0.0.1. The short run is a proof that the scripts work. It is not a release measurement.
Files changed:          tests/performance/localhost.py, response_time.py, concurrent_use.py, resource_use.py, run_short.py, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none. Scripts use the standard library only.

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| Short local proof | run_short.py | host python against 127.0.0.1:8000/health | short_run=ok | 0 | PASS |
| Non-local URL refused | response_time.py --base-url http://example.com:8000 | host python | ValueError | 1 | PASS |
| Script lint | ruff | tests/performance | clean | 0 | PASS |
| Release measurement | full load | Laptop 1 | - | - | NOT RUN |
| Database connection count | resource_use.py | host | connections=not_queried | 0 | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              short read-only run on the already listening local API
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: scripts refuse non-127.0.0.1 and credentials in the URL; health checks are read-only
Simulated parts:        none
Known defects:          connection use is not queried because that needs database credentials
Not run, with reason:   release measurement, Docker, formal QA — Laptop 1. Results above are not final performance numbers.

### I01-A · 2026-12-30 18:55 IST
Code commit:            1e291aaafb70a7b3107186a56e776a2669dcca05
Based on:               de108f25945b249b5e472b0fa74a0cd721623e04
Developer / QA:         Lead / NOT RUN (development only; Reliability agent not launched because free memory was under 2 GB)
What works now:         api/requirements.lock pins the current runtime versions with SHA256 hashes. The API image and the test image install from that lock. No dependency version was changed.
Files changed:          api/requirements.lock, api/Dockerfile, api/Dockerfile.test, api/tests/unit/test_stage_i_hardening.py, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none. Lock records the versions already installed.

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-SI-16 digest pin | test_every_image_reference_is_pinned_by_digest | host pytest | passed | 0 | PASS |
| T-SI-17 lock discipline | test_lock_file_added_changed_or_deleted_in_a_cursor_diff_is_rejected | host pytest | passed | 0 | PASS |
| T-SI-18 Python lock | test_python_lock_file_exists_and_the_image_build_installs_from_it | host pytest | passed | 0 | PASS |
| T-SI-15 CSP | hardening file | host pytest | 1 xfailed | 0 | xfail is not PASS |
| Lock parse on host | pip install --dry-run --require-hashes -r requirements.lock | host pip | already satisfied, versions unchanged | 0 | PASS |
| Image digest, non-root, health | docker build | docker | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              3 pytest passed, 1 xfailed
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: T-SI-16 and T-SI-17 unchanged and passing
Simulated parts:        none
Known defects:          host dry-run did not rebuild the image, so hash install inside Linux is unproven here
Not run, with reason:   Docker image proof, container pytest, Playwright, browser, formal QA — Laptop 1

### I02-A · 2026-12-30 18:48 IST
Code commit:            de108f25945b249b5e472b0fa74a0cd721623e04
Based on:               4d391f6d02dc27136d9811e1ee127c2e7a1a9180
Developer / QA:         Database / NOT RUN (development only)
What works now:         The API refuses an owner role or DDL privilege. Outside local and test it refuses a database URL without verify-full and a CA bundle. Local APP_ENV=local still starts without TLS. make_engine(url) still works with one argument.
Files changed:          api/app/startup_checks.py, api/app/db/engine.py, api/app/db/tls.py, api/app/ops/__init__.py, api/app/ops/managed_db.py, api/tests/unit/test_stage_i_database.py, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none. config.py has no CA setting; startup and engine read SBE_DB_CA_BUNDLE.
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-SI-05 to T-SI-08 host contract | test_stage_i_database.py | host pytest | 10 passed, 1 xfailed (T-SI-09) | 0 | PASS for 05-08; T-SI-09 pending |
| Local start without TLS | local/test TLS tests | host pytest | passed | 0 | PASS |
| Neighbour J.3 TLS xfail stays xfail | test_stage_j_managed_db.py | host pytest | 2 xfailed | 0 | xfail is not PASS |
| Changed API lint | ruff | changed I02 files | clean | 0 | PASS |
| Full API types | mypy app | host mypy | 112 files | 0 | PASS |
| Live migration up/down/up | managed PostgreSQL | docker | - | - | NOT RUN |
| Live restore row counts | restore drill | docker | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              10 pytest passed, 1 xfailed
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: owner and DDL refused; local stack TLS rule unchanged
Simulated parts:        migration_round_trip and restore_drill are host contracts, not a live database
Known defects:          T-SI-09 remains xfail; live role inspection is skipped for APP_ENV=local and test so the local stack can start
Not run, with reason:   Docker, live migration, restore, container pytest, Playwright, browser, formal QA — Laptop 1

RLS recommendation for Laptop 1: Keep application project filters as the primary control. Add PostgreSQL RLS later as a second fence on project-scoped tables, with the runtime role still owning nothing and holding no DDL. Do not enable RLS in this change: schema.py and migrations 0001-0019 stay with Laptop 1, and a live policy test needs Docker. Record the decision in docs/decisions.md before Stage I closes.

### GRD-1 · 2026-12-30 18:42 IST
Code commit:            4d391f6d02dc27136d9811e1ee127c2e7a1a9180
Based on:               13f026615ff52e33c3c701e8a220769607602e7f
Developer / QA:         Senior / NOT RUN (development only)
What works now:         The repository scan reports no queue, cache, search service or second AI provider. Prohibition comments and docstrings are ignored. A planted celery/redis/rabbitmq/elasticsearch/openai example is still detected.
Files changed:          api/app/guardrails.py, api/tests/unit/test_stage_i_guardrail.py, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-SI-20 repo scan, planted examples, prohibition docs | test_stage_i_guardrail.py | host pytest | 3 passed | 0 | PASS |
| Repo scan empty | forbidden_components | host python | [] | 0 | PASS |
| Changed API lint | ruff | ruff check guardrail files | clean | 0 | PASS |
| Changed API types | mypy | mypy app/guardrails.py | clean | 0 | PASS |
| Full API types | mypy app | host mypy | 112 files | 0 | PASS |
| Full API lint | ruff check . | host ruff | 2 E501 in Laptop 1 F tests | 1 | FAIL (baseline, not edited) |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              3 pytest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: planted example still detected after comment/docstring skip
Simulated parts:        none
Known defects:          none
Not run, with reason:   Docker, container pytest, Playwright, browser, formal QA — Laptop 1

### K01 · 2026-12-30 18:32 IST
Code commit:            13f026615ff52e33c3c701e8a220769607602e7f
Based on:               f740fd9b2e3fb5ae782c5b03d9a6994abd5840a9
Developer / QA:         Frontend / NOT RUN (development only)
What works now:         Onboarding drafts can be saved, reopened and cancelled. Required name, version conflict and non-admin refusal are enforced on the API. The old “There is no endpoint” copy is gone.
Files changed:          api/app/routers/project_admin_api.py, api/tests/unit/test_stage_k_01_onboarding_drafts.py, test_stage_k_04_wizard_forms.py, web/app/onboarding/**, web/components/Onboarding*, web/lib/onboarding.ts, web/lib/onboarding.test.ts, web/e2e/stages/k/stage-k-onboarding-forms.spec.ts, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| K-1/K-2 and draft unit | K stage unit files | host pytest | 90 passed | 0 | PASS |
| Draft Vitest | onboarding and draft tests | vitest | 32 passed | 0 | PASS |
| Types | tsc --noEmit | web tsc | clean | 0 | PASS |
| Lint | ruff and eslint | host | clean | 0 | PASS |
| Browser K-2 | stage-k-onboarding-forms | playwright | - | - | NOT RUN |
| Docker / formal QA | - | - | - | - | NOT RUN |

Self-test:              90 pytest, 32 vitest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           none
Security and regression: manage_project on write routes; 409 on stale version
Simulated parts:        in-process draft store
Known defects:          drafts clear on API restart
Not run, with reason:   Docker, Playwright, browser, formal QA — Laptop 1

### I03-A · 2026-12-30 18:31 IST
Code commit:            f740fd9b2e3fb5ae782c5b03d9a6994abd5840a9
Based on:               6c9f67b29ebb3b7f783be8ecb7fb99526765de3e
Developer / QA:         Backend / NOT RUN (development only)
What works now:         Write-only secret input behind `secret_input`, stub provider, leak scan, and local C3 rotation behind `token_rotation`. Flags stay off. Live MCP rotation is not claimed. References are scoped per project.
Files changed:          api/app/secrets/**, api/app/security/**, api/app/auth/token_rotation.py, api/app/routers/secrets_api.py, api/app/routers/extensions.py, web/app/secrets/**, web/lib/api/secrets.ts, web/lib/api/secrets.test.ts, api/tests/unit/test_stage_i_secrets.py, test_stage_i_security.py, test_stage_i03_secrets_routes.py, web/e2e/stages/i/secrets-no-echo.spec.ts, docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| T-SI-12/13/14/21 and route checks | I03 unit files | host pytest | 17 passed | 0 | PASS |
| Changed API lint | ruff | ruff check changed I03 files | clean | 0 | PASS |
| Changed API types | mypy | mypy changed I03 modules | clean | 0 | PASS |
| Secrets page | Vitest | vitest secrets tests | 3 passed | 0 | PASS |
| Browser no-echo | secrets-no-echo.spec.ts | playwright | - | - | NOT RUN |
| Docker / container pytest / formal QA | - | - | - | - | NOT RUN |

Self-test:              17 pytest, 3 vitest
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN
Feature flag:           secret_input and token_rotation, tested off (404 / form hidden)
Security and regression: host route tests for wrong role, wrong project, and cross-project list
Simulated parts:        stub secrets client; process-local rotation
Known defects:          in-memory references; live rotation is I03-B on Laptop 1
Not run, with reason:   Docker, container pytest, Playwright, browser, formal QA — Laptop 1

### L2-SETUP · 2026-12-30 18:26 IST
Code commit:            6c9f67b29ebb3b7f783be8ecb7fb99526765de3e
Based on:               e90ef59a58b07f201eb0ea6a0164ae8fb7e8815f
Developer / QA:         Lead / NOT RUN (development only on this laptop)
What works now:         Isolated `parallel-development` worktree at `e90ef59`. Python 3.12 venv, npm ci, ignored `.env`, mock source and work folders are in place. Docker Desktop is not used.
Files changed:          docs/handoff/LAPTOP_2_HANDOVER.md
Shared files requested: none
Migration:              none
Dependency change:      none

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|
| Branch and baseline | ancestor 98e85f1 | git merge-base --is-ancestor 98e85f1 HEAD | ancestor true | 0 | PASS |
| Shell line endings | no CRLF .sh | git ls-files --eol "*.sh" | none | 0 | PASS |
| Python deps | venv install | pip install -r api/requirements-dev.txt | installed | 0 | PASS |
| Web deps | npm ci | npm ci | 367 packages | 0 | PASS |
| .env ignored | git check-ignore .env | git check-ignore .env | .env | 0 | PASS |
| Host ruff | ruff check . | api ruff | 2 E501 in Laptop 1 test files | 1 | FAIL (baseline, not edited) |
| Host mypy | mypy app | api mypy app | 99 files | 0 | PASS |
| Host vitest | npm test | web npm test | 575 passed | 0 | PASS |
| Host tsc | tsc --noEmit | web tsc | LayoutProps missing in layout.tsx | 2 | FAIL (baseline) |
| Host web lint | npm run lint | web eslint | clean | 0 | PASS |
| Host K/I unit sample | pytest K01 and I files | host pytest | 25 passed, 11 xfailed | 0 | xfail is not PASS |
| Docker stack | compose up | docker | - | - | NOT RUN |
| Container pytest | tests service | docker compose | - | - | NOT RUN |
| Desktop browser | Playwright | playwright | - | - | NOT RUN |

Self-test:              host checks above
Independent QA:         NOT RUN
Desktop browser:        NOT RUN
Local Docker check:     NOT RUN (no Docker on this laptop; Laptop 1 owns Docker QA)
Feature flag:           none
Security and regression: host sample only
Simulated parts:        mock source
Known defects:          baseline ruff E501 in `test_stage_f_conflict_and_validator.py` and `test_stage_f_context_and_trust.py`; baseline tsc LayoutProps
Not run, with reason:   Docker, container pytest, Playwright, browser, formal QA — development only; Laptop 1 will run those


```
### <TASK ID> · <date and time IST>
Code commit:            <full SHA tested by QA>
Based on:               <full SHA of the last commit received from Laptop 1>
Developer / QA:         <role> / <different role>
What works now:         <one or two sentences>
Files changed:          <list>
Shared files requested: <list or none>
Migration:              <number and down_revision, or none>
Dependency change:      <package and version, or none>

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|

Self-test:              <counts>
Independent QA:         <verdict, by whom, on which SHA>
Desktop browser:        <counts, identity used>
Local Docker check:     <fresh start, restart, migration, logs: PASS or FAIL each>
Feature flag:           <name, tested off and on, or none>
Security and regression:<counts>
Simulated parts:        <list>
Known defects:          <list or none>
Not run, with reason:   <list or none>
```
