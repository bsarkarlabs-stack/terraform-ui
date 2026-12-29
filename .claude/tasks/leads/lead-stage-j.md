# Lead brief: Stage J (multi-client)

Base: origin/main `87a29b8`, 29 Dec 2026. Team: `team-lead-stage-j`. Full-stack lead: one senior-developer-stage-j seat, assigned by the coordinator (no definition file exists yet). Integration branch: `int/stage-j` (not yet created).

**Status: OUTLINE ONLY.** The scope is PENDING OWNER CONFIRMATION (`docs/design/stage-j-plan.md` section 5, ten questions).

## 1. Scope

- Source: `docs/design/stage-j-plan.md` (on main, document only). Tasks J.1 to J.7.
- **No Stage J phase file exists.** `08-later.md` is a backlog list (L-1 to L-8), not a phase.
- **Acceptance IDs: 14 (proposed).** T-J1-01 to 04 (4); T-J2-01 (1); T-J3-01, 02 (2); T-J4-01 (1); T-J5-01, 02 (2); T-J6-01, 02 (2); T-J7-01, 02 (2).
- **On main:** `docs/design/stage-j-plan.md` (`ba23ba5`); H5 resolver (`security/h5-project-source`, `4188d57`: `api/app/discovery/config.py` and `api/tests/unit/test_project_source_resolution.py`, call sites not wired); `docs/design/auth.md` option A and B; `api/app/auth/identity.py` (oidc mode answers 503 today).
- **Conflicts:**
  - `team-lead-stage-j.md` assigns H5 to Stage J and names an H3 fix. `stage-j-plan.md` does not mention H5 at all. H3 (MCP lease-token exposure) is open in `status.md`; no H3 doc is on main.
  - `stage-j-plan.md` section 4 says J starts after H. TEAMS.md section 4 says Stage I and J run in parallel with E to H and gate only real use.

## 2. Owned files

New or Stage J-owned:
- `api/app/auth/oidc*.py` (new, J.1 stub issuer and token checks), `api/app/auth/identity.py`, `api/app/auth/rbac.py` (J.1 group-to-role mapping)
- `api/app/discovery/config.py` (H5 resolver, already on main)
- `api/tests/unit/test_stage_j_*.py`, `api/tests/db/test_stage_j_*.py`, `tests/fixtures/stage_j/`
- `docs/design/stage-j-*.md`

Shared, needs a contract note first:
- `api/app/services/workspace.py`: H5 wiring goes through the Phase Team Lead request rule (TEAMS.md section 4).
- `api/app/services/agent_session_auth.py` (J.5 agent identity): Stage E owns it and E23 is open. J.5 waits for Stage E.

Not owned (do not touch):
- H5 call sites in `api/app/services/inventory.py`, `api/app/routers/inventory_api.py`, `api/app/db/inventory.py` (dev-10). H5 wiring waits for dev-10 to merge.
- `api/app/services/request_queue.py`, `api/app/store/` (dev-09). J.6 (background execution) waits for dev-09.
- `api/app/main.py`, `api/app/config.py`, `api/app/db/schema.py`, `api/migrations/versions/` (PM only).
- `web/app/**`, `web/components/**` (dev-07); `web/lib/**`, `web/e2e/**` (dev-08).
- Managed PostgreSQL hosting (J.3) and TLS (SI-4) are Stage I items until the owner moves them (`stage-j-plan.md` question 9).

## 3. First three tasks, in order

1. **Owner scope answers, then the J phase file (proposed).** Record the ten answers in `docs/design/stage-j-plan.md` as a revision, then write `docs/design/stage-j-phase.md` (new) with the 14 IDs. Proof: a host-only check that every ID appears. Blocks all other work.
2. **J.1 fail-closed tests.** T-J1-02 first: while the IdP is unreachable, every admin route refuses, and nothing is anonymous outside `APP_ENV=local`. It can be written against the current 503 behaviour in `identity.py`. Then T-J1-01 (wrong audience or expired token refused with 401, stub issuer). Proof: new `api/tests/unit/test_stage_j_oidc_*.py`. Blocked until the owner answers questions 1 to 3 (company IdP, admin roles only or also members, option B fallback).
3. **J.2 offboarding.** T-J2-01: a removed member loses access on the next request, PostgreSQL 16. Proof: new `api/tests/db/test_stage_j_offboarding.py`, in the lead's own Compose project. Blocked until the offboarding rule text is written and option B is accepted.

## 4. Gates

**Blocks Stage J (real work):**
- **Owner confirms the scope**: the ten questions in `stage-j-plan.md` section 5. Notably question 5 (J.5 changes a security control, so it needs a `decisions.md` entry) and question 6 (Cursor background execution needs billing and source-code approval, I-3).
- **Stage H accepted**, if the owner keeps "J after H" (plan section 4). See the conflict in section 1.
- **Company IdP**: does one exist, and who registers the app (`auth.md` question 1). Needed for T-J1-03 real.
- **Managed PostgreSQL hosting and key owner** (J.3, J.4; OD-01, OD-02, SEC-J2). Real-only tests stay "built, awaiting real test".
- **Client list and contracts** (J.7). Needed before any multi-client test.
- **H5 wiring**: the `repo_ref` schema decision (`team-lead-stage-j.md`), and dev-10's merge.

**Steward role.** The lead keeps the J question register current (question, answer, date, what it blocks) and sends changes to the coordinator. The lead does not answer owner questions. The `steward` skill is not this role.

## 5. Start conditions

- Now: the owner's answers to the ten questions, and design documents only.
- Code: scope confirmed, the J phase file exists with its IDs, and the Stage H gate is decided (question 10).
- Real IdP, real database or real Cursor: owner setup done, and the test marked "built, awaiting real test" until then.

## 6. Parallel plan

- No shared files with G or H.
- Stage I: J.3 and J.4 overlap SI-4 and SI-5. Settle the owner boundary before either starts.
- Stage E: J.5 waits for E23 and the session rules in `agent_session_auth.py`.
- Testing lead: runs T-J tests only when the owner says go.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines: branch, SHA, tests run with exact results, open owner questions.
- Merge only into `int/stage-j`, with `--no-ff` and the `continuous-integration` gate. Never into `int/project` or `main`. Never push.
- Commit locally with the trailer `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
