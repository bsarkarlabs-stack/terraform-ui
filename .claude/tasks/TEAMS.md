# Team structure and integration rules (persistent)

Status: **effective 29 Dec 2026 on owner direction.** Supersedes the earlier 29 Dec draft. Sources: session 1 checkpoint (`887ad66`), session 2 handover (`9f149c2`), reconciled record (`RECONCILED-2026-12-29.md`), owner decisions rounds 2 and 3. It locks no product decision. Phase files and `docs/decisions.md` still govern scope and acceptance.

## 1. Hierarchy

- **Senior Tech Lead and Project Manager** (the primary session, definition `tech-lead`). Owns the architecture, the Stage A–K roadmap, cross-phase contracts, shared Alembic revisions, the integration sequence, the release candidate and the team allocation.
- **Phase Team Leads** (one per phase team, section 2). They manage their own backlog, task allocation, code review, testing and integration into their phase branch. They report to the Senior Tech Lead. Scope, security or acceptance changes go to the Senior Tech Lead, then to the owner.
- **Team members:** Senior Developers, Developers, QA Testers and Senior Reliability Developers, working only inside their team's file ownership.
- **Progress Auditor** (`progress-auditor`). One independent instance. Read-only. Reports to the owner every four minutes. It does not generate monitor alerts and does not assign, stop, merge or push anything.
- **Infrastructure Platform Architect** (`infrastructure-platform-architect`) and **Enterprise Platform Benchmark Analyst** (`enterprise-platform-benchmark-analyst`). Review only. Recommendations enter `INFRASTRUCTURE_GAP_TASKS.md`. They do not interrupt active implementation.

## 2. Phase team composition

Each phase team has the same shape:

| Seat | Definition (reusable) | Instances per team |
|---|---|---|
| Phase Team Lead | `team-lead-<phase>` (template `phase-team-lead`) | 1 |
| Senior Developers | `senior-developer-01` to `05` | up to 5, allocated by workload |
| Developers | `developer-01`, `developer-02` | 2 |
| QA Tester | `qa-tester` | 1 |
| Senior Reliability Developer | `senior-reliability-developer` | 1 |

**Definitions are shared, instances are not.** The same definition can run as several instances, one per team seat, so the project is not limited to five senior developers and two developers. The number of instances that actually run at once is set by verified concurrency, not by the number of definitions. See section 7.

Eight phase teams: Stabilization (C/D), Stage E, Stage F, Stage G, Stage H, Stage I, Stage J and Stage K. Each has its own lead definition (`team-lead-stabilization`, `team-lead-stage-e` to `-k`).

## 3. Phase status (29 Dec 2026)

Verified from the two handovers and git. "Merged" means on `int/project` at `557fc13`.

| Team | Lead | Status | Work on branches | Pending |
|---|---|---|---|---|
| **Stabilization (C/D)** | `team-lead-stabilization` | Active. Stage C **not accepted**; Stage D **not accepted**. | S-5 `stab/dev-01/s5-margin` `526f5dd` (lint and tsc pass). S-1 verified 4/4. S-2, S-3, S-4, S-6 merged. D.10 canonical `senior/d10-consolidate` `269754d`. | T-C13 screenshot review. Five serial reruns on the release candidate. S-7 QA verdicts (QA-01 and QA-02 matrices saved; no PASS on the current head). S-8 owner acceptance. The Stage C evidence run saved no logs; T-C8 and T-C9 fail; the 10 skipped e2e tests have not run. |
| **Stage E** | `team-lead-stage-e` | Active on branches. Nothing merged yet. | E.backend `agent/dev-02/e-migration-0006b` `3bdc076` (ORM and migration reconciled; unit tests not written). E.20 `stage-e/execution-status-labels` `9c8a7d9` (full web suite 208/208, lint clean). E.12 `stage-e/enrollment` `179f13a` (needs rebase onto the chain). E.13 `07898a4`, E.14 `229340e`, E.16 `89635f9`, E.17 `7badbb6`, E.19 `9129f1d`, E.21 `ffb053a`. E23 xfail tests `dev02/stage-e-session-binding` `6e54f0d`. Schema sync `dev02/stage-e-schema-sync` `376a529`. | E23 transport decision (option A header or option B trusted bridge). Owner approval for the Cursor dummy-credential test. Migration comparison before the E.backend merge (section 4). E.frontend `dev01/stage-e-frontend` `769b3b1` after E.backend. |
| **Stage F** | `team-lead-stage-f` | Pure modules on rebased lines. Not wired. | Canonical base `stage-f/f1-static-checks-base` (F1 100 tests passing). F2 `f2-validator-env` 28, F6 33, F7 57, F10 47, F11 43 tests passing. The duplicate `agent/dev-02/stage-f1-static-checks` line is superseded. | F2-2 validator runner. F10-3, F10-4, F10-5. F11-5 GitHub pusher. F.3 and F.4 same-stack check and commit path. F.12 and F.13 events and restart recovery. F.8 tool execution. F5-1 end-to-end. F10-2 retry limit (owner: 5 or 3). Migration `0007_stage_f_validation` (owner to confirm). |
| **Stage G** | `team-lead-stage-g` | Design only. | `docs/stage-g-plan` `18920d1`. | Owner decisions P-1 to P-22 before any implementation. |
| **Stage H** | `team-lead-stage-h` | Not started. | None. | Depends on E, F and G. |
| **Stage I** | `team-lead-stage-i` | Plan and partial implementation. | SI-8.2 digest pins `stage-i/si82-digest-pins` `29e9702` (T-SI-16 fails 5/5 before, passes after). H2 check `stage-i/h2-account-check` `7374144` (19 unit tests; not wired). D.11 summary `stage-d/d11-summary` `c2f6e2a` (docs). | H2 wiring needs O-1 (expected-account loader) and D4 (AssumeRole with external ID). D16 process-local lock and two-process tests T-SI-01 to 04. Owner decisions OD-01 to OD-20. |
| **Stage J** | `team-lead-stage-j` | Plan only. | `docs/stage-j-plan` `ba23ba5`. H5 partial on `security/h5-project-source` `4188d57`. | Ten owner questions in `docs/design/stage-j-plan.md`. |
| **Stage K** | `team-lead-stage-k` | Two units on branches. | K-1 `stage-k/k1-project-admin-audit` `6c70f71` (22 DB tests pass on PostgreSQL 16). K-2 `stage-k/k2-onboarding-wizard` `edde27b` (215 web tests pass). | Review and merge of K-1 and K-2. K-3 target and stack API, K-4 UI, K-5 security tests: unassigned. |
| **D1 account-ID fix** | (Stage D, under the Stabilization lead) | Uncommitted in `fix-d1-account-id` (`fix/d1-account-id-format`). | `api/app/discovery/config.py`, `api/tests/unit/test_discovery_config.py`: 88 unit tests pass. | Ruff and mypy, then commit and review. Not merged without owner approval. |

**Duplicate lines, resolved:** E.backend (`e-sessions-lease` is paused and superseded by `e-migration-0006b`); Stage F (`stage-f/static-checks` is retired and contained in F1); D.10 (`senior/d10-consolidate` is canonical, owner decision 20); H2 (`stage-i/h2-account-check` is canonical); K-2 (`stage-k/k2-onboarding-wizard` is canonical). Superseded branches are kept, not deleted.

## 4. Migration chain

- **Rule:** one Alembic head at all times. Applied revisions are never edited.
- **On `int/project` (557fc13):** `0004d` to `0004i` (gap migrations), `0005_stage_e_cursor`, `0006_stage_e_cursor`. Head: `0006_stage_e_cursor`.
- **Pending migration lines:**
  - E.backend `agent/dev-02/e-migration-0006b` (`3bdc076`) reconciles the enrollment merge. Before merging, compare its `0005` and `0006` files byte-for-byte with those on `int/project`. If they differ, the merge is blocked until one line is chosen. The choice is the Senior Tech Lead's, with owner approval.
  - Stage F: `0007_stage_f_validation` (proposed). Owner to confirm.
  - The paused `agent/dev-02/e-sessions-lease` (`0005`) is retired. It is not merged.
- **Correction needed:** `docs/decisions.md` (29 Dec entry at line 108) still gives Stage F as `0006`. `0006` is now the Stage E revision. Update the decision when the owner confirms `0007`.
- **Merge gate for any migration:** one head (`alembic heads`), upgrade, downgrade and re-upgrade on PostgreSQL 16, and the drift check in `tests/db`.

## 5. Integration sequence (one release candidate, independent development)

Independent development across phases is approved. C/D stabilization gates only the release candidate. It does not block unrelated implementation.

1. **Now, in parallel:** each phase team continues on its own branch. Phase Team Leads review and merge into their phase branch. Senior Tech Lead integrates reviewed work into `int/project`.
2. **Owner approval:** merge of the E.backend migration line (section 4).
3. Merge E.backend, then E.frontend.
4. Stage E foundations, in this order: E.13 path mapping, E.14 sanitizer, E.16 lease fencing, E.17 feedback contract, E.12 enrollment (rebased), E.19 fixtures, E.20 labels, E.21 HashiCorp configuration.
5. Stage F modules after their Stage E dependencies, then wire them.
6. Reviewed D1 fix after ruff and mypy pass, then Tech Lead review. Not merged without owner approval.
7. Stage C and D acceptance (S-7, S-8) on the release candidate. Five serial reruns, run once, not after each merge.
8. Stage G only after owner decisions P-1 to P-22.
9. Stage H end-to-end on the integrated candidate. Then Stage I and J items that gate real use.
10. Final independent QA on the integrated candidate, run once.

**Every merge:** `--no-ff`, its own commit trailer, and a targeted test run. The full PostgreSQL suite runs once per release candidate.

## 6. Approval rules

- **Phase Team Leads** approve developer commits inside their team and merge them into the phase branch.
- **Senior Tech Lead** approves phase merges into `int/project`. Requires the Definition of Done in `engineering-standard`.
- **Owner approval required for:**
  - the E.backend migration merge (until confirmed);
  - any push to `origin/main` (each push needs its own authorization);
  - any real connection to AWS, GitHub or Cursor, including the Cursor MCP configuration change for the E23 test;
  - any change to scope, security or acceptance;
  - Stage C and D acceptance (S-8).
- **No agent** merges into `main` or pushes. No agent force-pushes or rewrites a shared branch.
- **Frozen branches:** `dev01/stage-d10-web` must not merge (D7-1 risk). The superseded lines in section 3 stay as they are.

## 7. Capacity and launch

- **Registered in the session that wrote this file:** 6 agent types (`developer-01`, `developer-02`, `progress-auditor`, `qa-tester`, `senior-reliability-developer`, `tech-lead`). The other 15 are not registered there (verified by launch test: "Agent type not found").
- **To register all 21:** open the session in `d:\github-bhupendralabs-slack\terraform-ui\.claude\worktrees\int-project`, where all definitions exist.
- **Verified concurrency so far:** five subagents running at once, in this session on 29 Dec 2026. Nothing higher has been verified.
- **Launch plan:** launch in batches no larger than the verified concurrency. Each batch: launch test (reply `OK`), then assign. Do not launch a batch until the previous one has reported.
- **Not yet verified:** how many instances run at once across the full roster, and whether instances of one definition can run in parallel in separate worktrees.
- **Docker:** one regression suite and one E2E stack at a time per machine. Other teams run targeted unit tests only.
- **Shared preview:** `sbe-platform` stays running. It is rebuilt only after the merges are verified.

## 8. Progress Auditor

- One instance, every four minutes, read-only.
- Reports directly to the owner in chat.
- **Does not generate alerts.** It does not write `work/_monitor/alerts.json` or any other alert file.
- Reads git (`git log`, `git worktree list`) and `ListAgents` directly. Does not depend on the monitor cycle, which has been running slowly (2771 s against a 120 s target) and is stale.
- Covers the Project Manager and every phase team.

## 9. Shared files and ownership

- **Shared, Senior Tech Lead only:** `status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/README.md`, all Alembic revisions, `api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`.
- **Shared, through a Phase Team Lead request:** `api/app/mcp_server.py`, `api/app/services/request_queue.py`, `api/app/services/workspace.py`, `web/lib/api/client.ts`.
- **Team-owned:** everything else under the team's listed branches.
- A change to a shared file goes to the Senior Tech Lead as a short contract note before it is made.

## 10. Stabilization backlog (C/D, kept separate from development)

| ID | Item | Owner (role) | Status |
|---|---|---|---|
| S-1 | T-C10 empty-project and API-error states | developer-01 | Verified 4/4 |
| S-2 | T-C17 route guard | senior-reliability-developer | Merged (`bb4e827`) |
| S-3 | T-C4 and T-C5 live claim and diff page | senior-reliability-developer | Merged |
| S-4 | T-C7 live reconnect, alone in its own run | senior-reliability-developer | Merged; run pending |
| S-5 | T-C8 and T-C9 under requester and auditor identities | developer-01 | `526f5dd`; run pending |
| S-6 | T-D10-01 to 03 on a fresh fixture volume | developer-01 | Merged (`4db3fe4`); run pending |
| S-7 | Independent QA verdict on the release candidate | QA-01 (Stage C), QA-02 (Stage D) | Matrices saved; no PASS on the current head |
| S-8 | Owner acceptance of Stage C and Stage D | owner | Pending |
