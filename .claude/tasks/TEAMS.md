# Team structure and integration rules (persistent)

Status: **proposed, effective 29 Dec 2026 on owner direction.** Written as a planning document. It locks no product decision. Phase files and `docs/decisions.md` still govern scope and acceptance.

Change proposed on 29 Dec 2026 (pending owner confirmation): one phase team lead per phase is replaced by a **Full-stack Lead**, assigned only where a phase has parallel work. Sections 1, 2, 3, 4 and 8 item 5 carry the change.

## 1. Hierarchy

- **Senior Tech Lead and Project Manager** (the main session). Owns the architecture, the Stage A–K roadmap, cross-phase contracts, shared Alembic migrations, the integration sequence and the release candidate. Reports to the owner.
- **Full-stack Lead (assigned per active phase, not per phase).** A developer who knows both the frontend and the backend. Assigned only when a phase has two or more parallel workers. A phase with one worker has no lead: that worker reports to the Senior Tech Lead directly. The Full-stack Lead is a working developer too: it writes code in its own worktree and branch, reviews the team's branches, and merges approved developer commits into that phase's `int/<phase>` branch. It reports to the Senior Tech Lead, not to the owner, for routine engineering decisions. Decisions that change scope, security or acceptance go to the Senior Tech Lead, then to the owner. Only the Senior Tech Lead merges into the project integration branch and `main`.
- **Developers, Senior Developers, QA Testers, Senior Reliability Developer.** Work only inside their team's file ownership.
- **Progress Auditor.** Read-only monitoring across all teams.
- **Infrastructure Platform Architect and Enterprise Platform Benchmark Analyst.** Review only. Their recommendations enter a backlog and do not interrupt active implementation.

## 2. Teams

The "Lead" column names the definition file of the lead used when the phase is run with a lead. Under this proposal a `team-lead-stage-*` file is used only when its phase has parallel work and the owner has assigned a Full-stack Lead. Until then the phase is run by the Senior Tech Lead, and the file is kept as reference.

| Team | Lead (definition file) | Scope | Phase file | Current status |
|---|---|---|---|---|
| Stabilization (C/D) | `team-lead-stabilization` (no separate lead until the reload; run by the Senior Tech Lead) | Confirmed Stage C and D defects, browser and API acceptance, release-candidate evidence | `02c`, `02d` | Active. Browser run in progress on `tl/d10-base-merge` (`4a4f07b`). Open: T-C10, T-C17, T-C4, T-C5, T-C7, T-C8, T-C9 (identity), T-D10-01 to 03. |
| Stage E Cursor and MCP | `team-lead-stage-e` (no separate lead until the reload; run by the Senior Tech Lead) | Enrollment, sessions, claims, workspaces, Cursor workflows, MCP tools, H3 | `02e` | Branches exist, none merged. Next: merge order after the migration chain is fixed. |
| Stage F validation and Git | Full-stack Lead, only if F gets parallel workers | Static checks, trusted sources, isolated validator, local request branch, progress | `02f` | Pure modules on branches. Not wired. Depends on E.13, E.14, E.16, E.17. |
| Stage G approval, apply, import | Full-stack Lead, only if G gets parallel workers | Plan, approval, apply, import through the approved pipeline | `06-approval-apply.md` | Design only. Blocked on owner decisions P-1 to P-22. No implementation until those are decided. |
| Stage H integrated pilot | Full-stack Lead, only if H gets parallel workers | End-to-end workflows across E, F and G | `07-pilots.md` | Not started. Depends on E, F and G. |
| Stage I production readiness and security | Full-stack Lead, only if I gets parallel workers | Multi-process concurrency (SI-1), TLS and encryption, secrets, AWS account identity (H2) | `docs/design/stage-i-plan.md` | Plan only. H2 interface on branch. |
| Stage J multi-client | Full-stack Lead, only if J gets parallel workers | Per-project source isolation (H5), SSO, offboarding, agent identity | `docs/design/stage-j-plan.md` | Plan only. H5 partial on branch. Scope awaits owner confirmation. |
| Stage K onboarding and dashboard UX | Full-stack Lead, only if K gets parallel workers | Onboarding wizard, environment and stack forms (GAP-2), dashboard UX | `08-later.md` and the Stage K scope from the owner | Wizard and GAP-2 web on branches. No phase file yet. |

## 3. Capacity and activation

- The permanent developer agents are `developer-01` and `developer-02`. The Senior Developers `senior-developer-01` to `05` are only **registered after a session reload**. The owner must trigger that reload at a safe checkpoint. The phase team-lead definitions stay on disk as reference and are not activated by default.
- Until the reload, active work uses only `developer-01`, `developer-02` and `senior-reliability-developer`.
- A Full-stack Lead is an existing developer given the role for one phase. It does not add an agent to the count. Assignment is by the Senior Tech Lead and recorded in `status.md`.
- Limit of one concurrent Docker regression suite and one E2E stack per machine. Other teams run targeted unit tests only.
- Machine memory: each concurrent agent adds RAM load. Run at most as many agents at once as the free memory allows (see the RAM check in the session notes). Build and Docker steps run one at a time.

## 4. Initial allocation (until the reload)

| Team | Lead | Developers | QA | Reliability | Current task |
|---|---|---|---|---|---|
| Stabilization | Senior Tech Lead (no separate lead) | developer-01 | qa-tester (on request) | senior-reliability-developer | Stage C browser defects T-C10, T-C17, T-C4, T-C5; identity specs T-C8/T-C9; T-C7 alone; T-D10-01 to 03 |
| Stage E | Senior Tech Lead (no separate lead) | developer-02 | qa-tester (after merge) | senior-reliability-developer (on request) | Resolve the migration chain: one `0005` (`stage-e/enrollment`), retire or rebase `e-sessions-lease` |
| Stage F | Full-stack Lead only if parallel work starts | (developer-02 after Stage E items) | qa-tester | — | Waits for E.13, E.14, E.16, E.17 |
| Stage G | Full-stack Lead only if parallel work starts | senior-developer-03 | qa-tester | — | Design only, owner decisions first |
| Stage H | Full-stack Lead only if parallel work starts | senior-developer-05 | qa-tester (second) | — | Not started |
| Stage I | Full-stack Lead only if parallel work starts | senior-developer-04 | infrastructure-platform-architect (review) | — | H2 review, SI-1 design |
| Stage J | Full-stack Lead only if parallel work starts | senior-developer-02 | qa-tester (second) | — | H5 completion after the schema decision |
| Stage K | Full-stack Lead only if parallel work starts | senior-developer-01 | qa-tester | — | Wizard and GAP-2 web review, then rebase on the GAP backend |

Candidate for the Full-stack Lead role: `senior-reliability-developer`, whose definition describes it as a senior full-stack engineer. The owner chooses the agent for each phase.

## 5. Shared files and ownership

- **Shared, Senior Tech Lead only:** `status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/README.md`, all Alembic revisions, `api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`.
- **Shared, through a Full-stack Lead or the Senior Tech Lead:** `api/app/mcp_server.py`, `api/app/services/request_queue.py`, `api/app/services/workspace.py`, `web/lib/api/client.ts`.
- **Team-owned:** everything else under the team's listed branches.
- A change to a shared file goes to the Senior Tech Lead as a short contract note before it is made.

## 6. Migration chain

- Single head at all times. The chain is `0004i` (GAP backend) then `0005_stage_e_cursor` (enrollment, `stage-e/enrollment`).
- Any other branch that adds a migration rebases to the next free number.
- The paused `agent/dev-02/e-sessions-lease` branch adds a `0005` too. It is retired or rebased to `0006` before merging.

## 7. Integration sequence (one release candidate)

1. Stabilization closure on `tl/d10-base-merge`: browser and API acceptance, QA verdict, owner acceptance of Stages C and D.
2. Merge the GAP backend chain (`gap/backend-followup` `f551fcc`), with its DEF-10 gate reconciled.
3. Merge Stage E foundations in this order: E.13 path mapping, E.14 sanitizer, E.16 lease fencing, E.17 feedback contract, E.12 enrollment, E.19 fixtures, E.20 labels, E.21 config.
4. Merge Stage F modules after their Stage E dependencies, then wire them.
5. Stage G only after the owner decides P-1 to P-22.
6. Stage H end-to-end on the integrated candidate, then Stage I and J items that gate real use.
7. Final independent QA on the integrated candidate, run once, not after each merge.

Every merge uses `--no-ff`, its own commit trailer, and a targeted test run. The full PostgreSQL suite runs once per release candidate.

## 8. Shared decisions needed

1. **Naming:** security items are labelled H1 to H5 in `docs/decisions.md`, but Stage H is now the integrated pilot. Proposal: rename the security items to SEC-1 to SEC-5 in tracking. Owner to confirm.
2. **Reload:** owner to confirm a safe checkpoint for the session reload, so `senior-developer-01` to `05` register.
3. **Stage J scope:** owner to answer the 10 questions in `docs/design/stage-j-plan.md`.
4. **Stage E and F launch gate:** owner direction of 29 Dec allows independent implementation on separate branches. Record it in `status.md` once confirmed.
5. **Full-stack Lead model (proposed 29 Dec 2026):** replace one phase team lead per phase with a Full-stack Lead assigned only where a phase has parallel work. Owner to confirm, and to name the agent for each phase that needs one.

## 9. Stabilization backlog (C/D final acceptance)

Kept separate from development. It is worked on only by the stabilization team.

| ID | Item | Owner | Gate |
|---|---|---|---|
| S-1 | T-C10 empty-project and API-error states | developer-01 | Browser pass |
| S-2 | T-C17 route guard for non-members and signed-out visitors | senior-reliability-developer | Browser pass |
| S-3 | T-C4 and T-C5 live claim and diff page | senior-reliability-developer | Browser pass |
| S-4 | T-C7 live reconnect, alone in its own run | senior-reliability-developer | Browser pass |
| S-5 | T-C8 and T-C9 under the requester and auditor identities | qa-tester | Browser pass |
| S-6 | T-D10-01 to 03 on a fresh fixture volume | developer-01 | Browser pass |
| S-7 | Independent QA verdict on the release candidate | qa-tester | QA verdict |
| S-8 | Owner acceptance of Stage C and Stage D | Senior Tech Lead | Owner |
