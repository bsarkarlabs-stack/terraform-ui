# Evidence ledger

Observed results only. Newest at the bottom.

## 2026-12-30, revision 3a7e01f
- R01: branch main = origin/main ref; one worktree; master plan modified, supplied docs untracked; 15 stopped containers and 18 volumes from earlier work, one foreign container running (all untouched).
- R03 (partial): Docker engine 29.6.2; Python 3.12.10; Node 26.15.1 on host (images use Node 24); terraform, tflint, trivy not on host; 16 threads, 11.6 GB RAM, ~0.9 GB free.
- R06: job list output `8ea6d945 — 9,29,49 * * * * (recurring) [session-only], next run Dec 30 4:15am`. First firing not yet observed.
- Naina initial review (fallback general agent), 04:11: aligned on fresh baseline; 5 corrections: (1) R04 provisional until R03, done; (2) log this ledger, done; (3) record timer output, done, firing pending; (4) narrow R02, D-007; (5) tell user files were authored not supplied, done.
- 04:12 PyYAML validation: 22 agents, 32 skills, 32 mapped, 0 errors; naina-kapoor tools Read/Grep/Glob. All 22 agent types now listed by the runtime.
- Launched registered agents: omkar-gupta (F02 toolchain, writes validator/ only), kavya-rao (read-only gap analysis). Outcome pending.
- 04:16 First API baseline stopped at ~20% by its owner: tests service mounted only api/, so repo-file tests could not pass. Fixed in docker-compose.yml (repo mounted read-only at /srv/repo); rerun started.
- Kavya gap analysis (static, no tests): F runtime wiring and validator, G runs/approval, F05 promotion missing; I01 compose runs services as root; D03 subnet uses mock data; A02 has no security group; K04 missing. Full table in the 04:1x session report; tasks stay UNVERIFIED.
- Launched priya-iyer (GAP-17/18, MCP failures) and aditya-bose (inventory and visibility failures). Outcomes pending.
- 04:15 Timer job 8ea6d945 fired on its own (first observed firing). Launched registered agent naina-kapoor for the scheduled review.
- Assignment ledger (base 3a7e01f): priya-iyer, E01/R05, cases T-E01/T-R05, paths api/app/mcp_server.py, services/mcp_arg_guard.py, services/workspace*, tests/contract/test_mcp_*, tests/db/test_mcp_db.py, scripts/make-mock-source.sh; failures test_exposed_tools_are_exactly_the_reviewed_set, test_submit_reads_the_change_from_the_clone_and_commits_nothing, test_t_b5_05. aditya-bose, D01/B02, cases T-D01/T-B02, paths services/inventory*, discovery/, routers/inventory_api.py, targets.py, auth/, services/project_context.py and 3 named tests; failures B7 x2, B12, test_c5_02, test_t_b2_15. No path overlap.
- Code diff hash (api, web, compose) shortly after baseline2 start: 44e84430b14c2824; compare at end (D-009).
- Naina scheduled review: aligned with 4 corrections; applied (D-008, D-009, this ledger, status.md rewrite).
- aditya-bose returned (not yet independently verified): 5 inventory/visibility failures were stale tests (non-hex fixture ids; 403/400 expected where master 17.6 requires 404). Only 3 tests/db files changed; no app code. His run: 140 passed, 6 failed, exit 1. The 6 are tests/unit/test_target_and_event_visibility.py, written for an old events_api; GAP-20 stays OPEN.
- Queued: GAP-20 unit test rewrite to the current API (sana-khan) when a test slot frees; independent check of Aditya's diff (aman-singh).
- priya-iyer returned (not yet independently verified): 3 MCP failures were stale tests; only 3 test files changed; 72 passed, 2 xfailed, exit 0. T-E01 NOT passed: xfails are E23-1 (lease_token is still a tool argument and claim output) and no session verification call in mcp_server.py (master 17.5). Zoya to confirm the two added tool names.
- Launched sana-khan for GAP-20 (rewrite of stale visibility unit tests).
