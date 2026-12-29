# Team structure and integration rules (persistent)

Status: **effective 29 Dec 2026 on owner direction.** Sources: session 1 checkpoint (`887ad66`), session 2 handover (`9f149c2`), reconciled record (`RECONCILED-2026-12-29.md`), owner decisions rounds 2 and 3, and the owner's approved roster below. It locks no product decision. Phase files and `docs/decisions.md` still govern scope and acceptance.

**Planned, not registered.** The roster in section 2 is the planned staffing. A name counts as registered only after its definition file exists on `int/project` and a launch test passes. Section 7 shows planned, defined, registered and running counts separately.

## 1. Hierarchy

- **Project Manager and Senior Tech Lead** (definition `tech-lead`, one). Owns the architecture, the Stage A–K roadmap, cross-phase contracts, shared Alembic revisions, the integration sequence, the release candidate and the team allocation.
- **Phase Team Leads** (one per team, section 2). They manage their backlog, task allocation, code review, testing and integration into their phase branch. They report to the Project Manager. Scope, security or acceptance changes go to the Project Manager, then to the owner.
- **Senior Developers** (five per team). Implementation, architecture review, security review, integration and testing within their responsibility (section 4).
- **Developers** (one or two per team). Implementation and tests within the team's file ownership.
- **QA Tester** (`qa-tester`, reusable). Independent verification for the team's acceptance criteria. Activated by the Project Manager or a Phase Team Lead.
- **Senior Reliability Developer** (`senior-reliability-developer`, reusable). Flaky-test and test-environment failures, and reliability and concurrency bugs.
- **Progress Auditor** (`progress-auditor`, one instance). Read-only. Reports to the owner every four minutes. It does not generate monitor alerts and does not assign, stop, merge or push.
- **Infrastructure Platform Architect** (`infrastructure-platform-architect`) and **Enterprise Platform Benchmark Analyst** (`enterprise-platform-benchmark-analyst`), one each. Review only. Their recommendations enter `INFRASTRUCTURE_GAP_TASKS.md` and do not interrupt active implementation.

## 2. Roster (planned)

Eight phase teams. Every team has exactly five Senior Developer positions. Totals: 40 Senior Developers and 10 Developers, 50 in all.

Names follow the convention `senior-developer-<team>-01` to `05` and `developer-<team>-01` (and `02` where a team has two). Team slugs: `stabilization`, `stage-e`, `stage-f`, `stage-g`, `stage-h`, `stage-i`, `stage-j`, `stage-k`.

| Team | Team Lead (definition) | Senior Developers (5) | Developers | QA | Reliability |
|---|---|---|---|---|---|
| Stabilization (C/D) | `team-lead-stabilization` | senior-developer-stabilization-01, senior-developer-stabilization-02, senior-developer-stabilization-03, senior-developer-stabilization-04, senior-developer-stabilization-05 | developer-stabilization-01, developer-stabilization-02 | `qa-tester` (Stage C and Stage D seats, see note) | `senior-reliability-developer` |
| Stage E | `team-lead-stage-e` | senior-developer-stage-e-01, senior-developer-stage-e-02, senior-developer-stage-e-03, senior-developer-stage-e-04, senior-developer-stage-e-05 | developer-stage-e-01, developer-stage-e-02 | `qa-tester` | `senior-reliability-developer` |
| Stage F | `team-lead-stage-f` | senior-developer-stage-f-01, senior-developer-stage-f-02, senior-developer-stage-f-03, senior-developer-stage-f-04, senior-developer-stage-f-05 | developer-stage-f-01 | `qa-tester` | `senior-reliability-developer` |
| Stage G | `team-lead-stage-g` | senior-developer-stage-g-01, senior-developer-stage-g-02, senior-developer-stage-g-03, senior-developer-stage-g-04, senior-developer-stage-g-05 | developer-stage-g-01 | `qa-tester` | `senior-reliability-developer` |
| Stage H | `team-lead-stage-h` | senior-developer-stage-h-01, senior-developer-stage-h-02, senior-developer-stage-h-03, senior-developer-stage-h-04, senior-developer-stage-h-05 | developer-stage-h-01 | `qa-tester` | `senior-reliability-developer` |
| Stage I | `team-lead-stage-i` | senior-developer-stage-i-01, senior-developer-stage-i-02, senior-developer-stage-i-03, senior-developer-stage-i-04, senior-developer-stage-i-05 | developer-stage-i-01 | `qa-tester` | `senior-reliability-developer` |
| Stage J | `team-lead-stage-j` | senior-developer-stage-j-01, senior-developer-stage-j-02, senior-developer-stage-j-03, senior-developer-stage-j-04, senior-developer-stage-j-05 | developer-stage-j-01 | `qa-tester` | `senior-reliability-developer` |
| Stage K | `team-lead-stage-k` | senior-developer-stage-k-01, senior-developer-stage-k-02, senior-developer-stage-k-03, senior-developer-stage-k-04, senior-developer-stage-k-05 | developer-stage-k-01 | `qa-tester` | `senior-reliability-developer` |

**Count check:** 8 Phase Team Leads, 40 Senior Developers (8 × 5), 10 Developers (2+2+1+1+1+1+1+1). Total 50 developer positions, as the owner specified. Reusable roles (`qa-tester`, `senior-reliability-developer`) are shared definitions; each team seat is one instance.

**Note on QA:** the Stabilization team has two QA seats in practice, one for Stage C (QA-01) and one for Stage D (QA-02), per the owner's earlier decision. Both use `qa-tester`.

**Existing definitions that are kept or retired:**
- Kept: `tech-lead`, `progress-auditor`, `qa-tester`, `senior-reliability-developer`, `infrastructure-platform-architect`, `enterprise-platform-benchmark-analyst`, `phase-team-lead` (template), and `team-lead-stabilization`, `team-lead-stage-e` to `-k`.
- Generic, retired once the named definitions exist: `senior-developer-01` to `05` and `developer-01`, `developer-02`. They are not deleted until the named definitions pass their launch tests.

## 3. Responsibilities of the five senior developers, by team

Each senior developer owns one responsibility area. Areas are distinct within a team, so no two seats do the same work.

### Stabilization (C/D)
- **stabilization-01:** E2E stack and test environment (sbe-e2e), identity-dependent specs (T-C8, T-C9) and their run order.
- **stabilization-02:** Stage C browser acceptance (T-C10, T-C17, T-C4, T-C5, T-C7).
- **stabilization-03:** API and PostgreSQL regression on the release candidate; the 10 skipped end-to-end tests.
- **stabilization-04:** Stage D defects: D1 account-ID fix, D.10 inventory and selectors, T-D10-01 to 03.
- **stabilization-05:** security review of acceptance evidence, screenshot review (T-C13), and QA rework.

### Stage E (Cursor and MCP)
- **stage-e-01:** enrollment and migration chain (E.backend, E.12 rebase, schema sync, `0005` and `0006` reconciliation).
- **stage-e-02:** sessions and E23 Cursor authentication (transport decision, dummy-credential test, session binding).
- **stage-e-03:** workspace and path mapping, sanitizer (E.13, E.14).
- **stage-e-04:** lease fencing and feedback contract (E.16, E.17).
- **stage-e-05:** MCP tools, HashiCorp MCP configuration (E.21), fixtures (E.19), and integration of E.20 labels.

### Stage F (validation and Git)
- **stage-f-01:** static checks and security scanning (F1, F8, SEC-F1 to F3).
- **stage-f-02:** validator runner and isolation (F2, F2-2), retry limit (F10-2).
- **stage-f-03:** stack detection and trusted sources (F6, F7).
- **stage-f-04:** local request branch, GitHub pusher, commit path (F11, F11-5, F.3, F.4).
- **stage-f-05:** events, restart recovery, progress UI, end-to-end F5-1 (F12, F13).

### Stage G (approval, apply, import)
- **stage-g-01:** plan generation and plan parsing.
- **stage-g-02:** approval binding and plan hash (L7).
- **stage-g-03:** apply job and portal approval API.
- **stage-g-04:** import and drift.
- **stage-g-05:** policy engine decision (OPA, Sentinel or YAML) and its tests.

### Stage H (integrated pilot)
- **stage-h-01:** pilot fixtures and project setup.
- **stage-h-02:** Cursor-to-dashboard request workflow, end to end.
- **stage-h-03:** dashboard-to-Cursor request workflow, end to end.
- **stage-h-04:** plan and apply path integration tests.
- **stage-h-05:** concurrency and load tests for the pilot.

### Stage I (production readiness and security)
- **stage-i-01:** multi-process concurrency (SI-1), process-local lock (D16), two-process tests (T-SI-01 to 04).
- **stage-i-02:** TLS and encryption at rest.
- **stage-i-03:** secrets and credentials (centralized design).
- **stage-i-04:** AWS account identity, H2 wiring (O-1, D4 AssumeRole with external ID).
- **stage-i-05:** security review of audit logging and retention; SI-8.2 digest pins.

### Stage J (multi-client)
- **stage-j-01:** per-project source isolation (H5).
- **stage-j-02:** SSO and identity (OIDC, D5).
- **stage-j-03:** offboarding and tenant data deletion.
- **stage-j-04:** agent identity model.
- **stage-j-05:** project-scoped `repo_ref` schema and its migration.

### Stage K (onboarding and dashboard UX)
- **stage-k-01:** project admin audit (K-1) review and fixes.
- **stage-k-02:** onboarding wizard (K-2) review and rework.
- **stage-k-03:** target and stack API (K-3).
- **stage-k-04:** environment and stack forms UI (K-4).
- **stage-k-05:** security tests for onboarding (K-5).

## 4. File ownership and dependency rules

- **Shared, Project Manager only:** `status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/README.md`, all Alembic revisions, `api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`.
- **Shared, through a Phase Team Lead request:** `api/app/mcp_server.py`, `api/app/services/request_queue.py`, `api/app/services/workspace.py`, `web/lib/api/client.ts`.
- **Team-owned:** everything else under the team's listed branches (section 5).
- A change to a shared file goes to the Project Manager as a short contract note before it is made.
- **Dependencies:** Stage E before F (F depends on E.13, E.14, E.16, E.17). Stage F and E before G. E, F and G before H. Stage I and J run in parallel with E–H and gate only real use. Stage K's backend (K-3) needs the GAP migrations already on `int/project`.
- **Team boundaries:** a senior developer edits only inside the team's file list. A cross-team edit needs the Phase Team Lead of the other team to agree.

## 5. Phase status (29 Dec 2026)

Verified from the two handovers and git. "Merged" means on `int/project` at `557fc13`.

| Team | Status | Branch heads | Pending |
|---|---|---|---|
| **Stabilization (C/D)** | Active. Stage C **not accepted**; Stage D **not accepted**. | S-5 `stab/dev-01/s5-margin` `526f5dd` (lint and tsc pass). D.10 canonical `senior/d10-consolidate` `269754d`. D1 fix uncommitted in `fix-d1-account-id` (88 unit tests pass). | T-C13 screenshots. Five serial reruns on the release candidate. QA verdicts S-7. Owner acceptance S-8. The Stage C evidence run saved no logs; T-C8 and T-C9 fail; the 10 skipped end-to-end tests have not run. |
| **Stage E** | Active on branches. Nothing merged. | E.backend `agent/dev-02/e-migration-0006b` `3bdc076`. E.20 `stage-e/execution-status-labels` `9c8a7d9` (208/208, lint clean). E.12 `stage-e/enrollment` `179f13a`. E.13 `07898a4`, E.14 `229340e`, E.16 `89635f9`, E.17 `7badbb6`, E.19 `9129f1d`, E.21 `ffb053a`. E23 xfail `dev02/stage-e-session-binding` `6e54f0d`. Schema sync `dev02/stage-e-schema-sync` `376a529`. | E23 transport decision. Owner approval for the Cursor dummy-credential test. Migration comparison before the E.backend merge. E.frontend `dev01/stage-e-frontend` `769b3b1` after E.backend. |
| **Stage F** | Pure modules on rebased lines. Not wired. | Canonical base `stage-f/f1-static-checks-base` (F1 100 tests). F2 28, F6 33, F7 57, F10 47, F11 43 tests passing. | F2-2, F10-3/4/5, F11-5, F.3, F.4, F.8, F.11, F.12, F.13, F5-1. F10-2 retry limit (5 or 3). Migration `0009` (working name, confirm when Stage F starts). |
| **Stage G** | Design only. | `docs/stage-g-plan` `18920d1`. | Owner decisions P-1 to P-22 before any implementation. |
| **Stage H** | Not started. | None. | Depends on E, F, G. |
| **Stage I** | Plan and partial implementation. | SI-8.2 `stage-i/si82-digest-pins` `29e9702` (T-SI-16 fails 5/5 before, passes after). H2 check `stage-i/h2-account-check` `7374144` (19 unit tests; not wired). | H2 wiring (O-1, D4). D16 and T-SI-01 to 04. Owner decisions OD-01 to OD-20. |
| **Stage J** | Plan only. | `docs/stage-j-plan` `ba23ba5`. H5 partial on `security/h5-project-source` `4188d57`. | Ten owner questions in `docs/design/stage-j-plan.md`. |
| **Stage K** | Two units on branches. | K-1 `stage-k/k1-project-admin-audit` `6c70f71` (22 DB tests on PostgreSQL 16). K-2 `stage-k/k2-onboarding-wizard` `edde27b` (215 web tests). | Review and merge of K-1 and K-2. K-3, K-4, K-5 unassigned. |

**Duplicate lines, resolved:** E.backend (`e-sessions-lease` paused and superseded by `e-migration-0006b`); Stage F (`stage-f/static-checks` retired and contained in F1); D.10 (`senior/d10-consolidate` canonical, owner decision 20); H2 (`stage-i/h2-account-check` canonical); K-2 (`stage-k/k2-onboarding-wizard` canonical). Superseded branches are kept.

## 6. Migration chain

- **Rule:** one Alembic head at all times. Applied revisions are never edited.
- **On `int/project` (557fc13):** `0004d` to `0004i` (gap migrations), `0005_stage_e_cursor`, `0006_stage_e_cursor`. Head: `0006_stage_e_cursor`.
- **Pending migration lines:**
  - E.backend `agent/dev-02/e-migration-0006b` (`3bdc076`) reconciles the enrollment merge. Before merging, compare its `0005` and `0006` files with those on `int/project`. If they differ, choose one; the choice is the Project Manager's, with owner approval.
  - Stage F: `0009` (working name, confirm when Stage F starts). `0007_grants_hardening` is on `agent/dev-05/mustfix-enrollment-grants`; `0008_db_composite_fks` is on `agent/dev-11/db-composite-fks`.
  - Retired: `agent/dev-02/e-sessions-lease` (`0005`). Not merged.
- **Resolved (docs review):** `docs/decisions.md` (29 Dec entry) now gives Stage F as `0009 (working name, confirm when Stage F starts)`. `0006` is Stage E's.
- **Merge gate for any migration:** one head (`alembic heads`); upgrade, downgrade and re-upgrade on PostgreSQL 16; the drift check in `tests/db`.

## 7. Staffing status (counts)

| Category | Planned (this document) | Definition file exists | Registered in the session that wrote this | Running |
|---|---|---|---|---|
| Project Manager (`tech-lead`) | 1 | 1 | 1 | 0 (primary session) |
| Progress Auditor | 1 | 1 | 1 | 0 |
| Infrastructure Platform Architect | 1 | 1 | 0 | 0 |
| Enterprise Platform Benchmark Analyst | 1 | 1 | 0 | 0 |
| Phase Team Leads | 8 | 8 | 0 | 0 |
| QA Tester (`qa-tester`) | 1 shared role | 1 | 1 | 0 |
| Senior Reliability Developer | 1 shared role | 1 | 1 | 0 |
| Senior Developers (named) | 40 | 0 | 0 | 0 |
| Developers (named) | 10 | 0 | 0 | 0 |
| Generic `developer-01`, `developer-02` | (replaced by named) | 2 | 2 | 0 |
| Generic `senior-developer-01` to `05` | (replaced by named) | 5 | 0 | 0 |

**Reading the table:** a planned name is not a registered or running agent until its definition file exists and a launch test passes. Named senior and developer positions have no definition files yet, so none is registered.

**Registration blockers:**
1. The session that wrote this document registers 6 agent types. The others fail the launch test ("Agent type not found").
2. To register the rest, open the session in `d:\github-bhupendralabs-slack\terraform-ui\.claude\worktrees\int-project`.
3. Create 50 named definition files (40 senior, 10 developer) from the reusable templates, in a separate reviewed commit. Then launch-test each name.
4. Retire the generic `senior-developer-01` to `05` and `developer-01`, `developer-02` only after the named definitions pass.

**Concurrency:** verified so far, five subagents running at once in one session. Nothing higher is verified. Launch in batches no larger than the verified concurrency.

## 8. Integration sequence and approval rules

**Integration sequence (independent development approved):**
1. Phase teams work in parallel on their own branches. Phase Team Leads review and merge into their phase branch. The Project Manager integrates reviewed work into `int/project`.
2. Owner approval: merge of the E.backend migration line (section 6).
3. E.backend, then E.frontend.
4. Stage E foundations in order: E.13, E.14, E.16, E.17, E.12 (rebased), E.19, E.20, E.21.
5. Stage F modules after their Stage E dependencies, then wire them.
6. Reviewed D1 fix after ruff and mypy pass, then review. Not merged without owner approval.
7. Stage C and D acceptance (S-7, S-8) on the release candidate: five serial reruns, run once.
8. Stage G only after owner decisions P-1 to P-22.
9. Stage H end-to-end on the integrated candidate. Then Stage I and J items that gate real use.
10. Final independent QA on the integrated candidate, run once.

C/D stabilization gates only the release candidate. It does not block unrelated implementation.

**Every merge:** `--no-ff`, its own commit trailer, and a targeted test run. The full PostgreSQL suite runs once per release candidate.

**Approval rules:**
- Phase Team Leads approve developer commits inside their team and merge them into the phase branch.
- The Project Manager approves phase merges into `int/project`. Requires the Definition of Done in `engineering-standard`.
- **Owner approval required for:** the E.backend migration merge (until confirmed); any push to `origin/main` (each push needs its own authorization); any real connection to AWS, GitHub or Cursor, including the Cursor MCP configuration change for the E23 test; any change to scope, security or acceptance; Stage C and D acceptance (S-8).
- No agent merges into `main` or pushes. No agent force-pushes or rewrites a shared branch.
- `dev01/stage-d10-web` must not merge (D7-1 risk). Superseded lines stay as they are.

## 9. Capacity, Docker and reporting

- Launch in batches no larger than the verified concurrency. Each batch: launch test (reply `OK`), then assign. Do not launch a batch until the previous one reports.
- Docker: one regression suite and one E2E stack at a time per machine. Other teams run targeted unit tests only.
- Shared preview `sbe-platform` stays running. Rebuild only after the merges are verified.
- **Progress Auditor:** one instance, every four minutes, read-only. Reports to the owner in chat. Does not generate alerts. It does not write `work/_monitor/alerts.json`. It reads git and `ListAgents` directly. Covers the Project Manager and every phase team.

## 10. Stabilization backlog (C/D, kept separate from development)

| ID | Item | Owner (planned position) | Status |
|---|---|---|---|
| S-1 | T-C10 empty-project and API-error states | developer-stabilization-01 | Verified 4/4 |
| S-2 | T-C17 route guard | senior-developer-stabilization-02 | Merged (`bb4e827`) |
| S-3 | T-C4 and T-C5 live claim and diff page | senior-developer-stabilization-02 | Merged |
| S-4 | T-C7 live reconnect, alone in its own run | senior-developer-stabilization-03 | Merged; run pending |
| S-5 | T-C8 and T-C9 under requester and auditor identities | senior-developer-stabilization-01 | `526f5dd`; run pending |
| S-6 | T-D10-01 to 03 on a fresh fixture volume | senior-developer-stabilization-04 | Merged (`4db3fe4`); run pending |
| S-7 | Independent QA verdict on the release candidate | `qa-tester` (Stage C and Stage D seats) | Matrices saved; no PASS on the current head |
| S-8 | Owner acceptance of Stage C and Stage D | owner | Pending |
