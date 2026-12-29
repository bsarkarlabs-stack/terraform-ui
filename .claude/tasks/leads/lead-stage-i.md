# Lead brief: Stage I (production readiness and security)

Base: origin/main `87a29b8`, 29 Dec 2026. Team: `team-lead-stage-i`. Full-stack lead: one senior-developer-stage-i seat, assigned by the coordinator (no definition file exists yet). Integration branch: `int/stage-i` (not yet created).

**Status: DRAFT plan, every decision open (OD-01 to OD-20 all PENDING).** SI-1 is blocked.

## 1. Scope

- Source: `docs/design/stage-i-plan.md` (on main, DRAFT). Tasks SI-1 to SI-12.
- **No Stage I phase file exists.** The plan proposes `.claude/tasks/02i-stage-i-production.md`, not yet written.
- **Acceptance IDs: 23.** T-SI-01 to T-SI-23 (plan section 7).
- **On main:** `docs/design/stage-i-plan.md`; SI-8.2 digest pins (`stage-i/si82-digest-pins`, `29e9702`, which changes `api/Dockerfile`, `docker-compose.yml`, `web/Dockerfile`, `scripts/check-image-digests.sh`); H2 account adapter (`stage-i/h2-account-check`, `7374144`, and `security/h2-account-identity`, `5fb2017`), not wired; F-7 lock-file rule (`81a2e9b`, which the plan says is missing from base and is in fact on main).
- **Conflict:** `team-lead-stage-i.md` and TEAMS.md list these branches as open. Git shows them as ancestors of origin/main. Coordinator to confirm.

## 2. Owned files

New or Stage I-owned:
- `api/app/integrations/secret_provider*.py` (SI-6, new)
- `api/app/services/audit_retention.py` (SI-5, new)
- `api/app/integrations/account_identity.py` (H2, wiring after O-1 and O-4)
- `api/tests/security/` (SI-7 scan, new), `scripts/leak-scan.sh` (new)
- `web/next.config.ts` (SI-8.1, CSP and headers only)
- `api/Dockerfile`, `web/Dockerfile`, `scripts/check-image-digests.sh` (SI-8.2 is already on main; SI-8.3 changes these)
- `docs/design/stage-i-*.md`

Shared, needs a contract note first:
- `docker-compose.yml`: also the sbe-e2e override and the `tests` service, which the testing lead uses. Coordinator agrees the change.
- `api/app/db/engine.py` (SI-3.4 role start-up check): not in any fix list, but dev-11 owns the DB layer. Agree with dev-11 first.

Not owned (do not touch):
- `api/app/services/request_queue.py` and `api/app/store/` (dev-09). SI-1 changes the claim and sweep paths in these files, so SI-1 waits for dev-09 to merge.
- `api/app/services/inventory.py`, `api/app/db/inventory.py`, `api/app/routers/inventory_api.py` (dev-10).
- `api/app/db/schema.py`, `api/migrations/versions/`, `api/app/main.py`, `api/app/config.py` (PM only).
- `web/app/**`, `web/components/**` (dev-07); `web/lib/**`, `web/e2e/**` (dev-08). `web/proxy.ts` is the route guard from S-2, not Stage I.

## 3. First three tasks, in order

1. **SI-8.1 CSP and security headers, and SI-8.2 re-check.** Policy in `next.config.ts` only (OD-16: the lead drafts, the owner reviews). Proof: a unit test of the header set (new, host-only); the SI-8.2 check script re-run for T-SI-16 (already passing on main); T-SI-15 browser run (no CSP violation on the main pages) is run by the testing lead when the owner says go. Not blocked by the OD list beyond OD-16.
2. **SI-5 audit immutability and read access.** T-SI-10 (UPDATE and DELETE refused for every role; row count does not drop) and T-SI-11 (viewer and requester get 403; admin and auditor get 200). Proof: PostgreSQL 16 tests in `api/tests/db/` (new `test_stage_i_audit_*.py`), in the lead's own Compose project. Not blocked: the pilot roles are fixed (F-5, OD-05 only for production retention).
3. **SI-6 secret store, write-only entry, disconnect.** T-SI-12 (oversized body refused; success returns the fingerprint only) and T-SI-13 (sentinel never in responses, logs or audit rows; revoked reference refused). Proof: stub provider tests, no real AWS. **Blocked until OD-09 (provider) and OD-10 (secret policies O-1 to O-7) are decided.**

SI-1 (multi-process concurrency, T-SI-01 to 04) is the mandatory item, but it is blocked: OD-03 and OD-20 are PENDING, OD-20 says no claim or sweep change while Stage E is open, and dev-09 owns those files.

## 4. Gates

**Blocks Stage I (real work):**
- **Owner decisions OD-01 to OD-20, all PENDING.** The ones that block the first tasks: OD-03 and OD-20 (SI-1), OD-09 and OD-10 (SI-6), OD-16 (SI-8.1), OD-05 and OD-06 (SI-5, production only), OD-14 and OD-15 (SI-9).
- **Real-only tests:** T-SI-06, T-SI-09 and the T-SI-13 real provider are "built, awaiting real test" until OD-01, OD-02 and OD-09 are decided.
- **Stage I gate sign-off** (SI-12.3). The owner decides whether Stage I blocks G and H. `stage-i-plan.md` section 1 says it does. `lead-stage-g.md` section 4 and TEAMS.md section 4 do not agree. Owner to resolve.

**Steward role.** The lead keeps the OD register current (ID, status, reason, what it blocks) and sends changes to the coordinator. The lead does not decide OD items. The `steward` skill is not this role.

## 5. Start conditions

- Now: SI-8.1 (after OD-16 draft), SI-5 (T-SI-10, T-SI-11), and every design document.
- After decisions: SI-6 after OD-09 and OD-10. SI-9.1 after OD-14. SI-2 to SI-4 after OD-01, OD-02, OD-07 and OD-08. SI-1 after OD-03, OD-20 and dev-09's merge.
- No real AWS, GitHub or Cursor call in any test (plan section 8).

## 6. Parallel plan

- SI-8 and SI-9 can run while Stages E and F are open, because they do not touch the claim path (plan section 5).
- SI-9.3 (lock-file check per root stack) meets Stage G's G3-3. Stage G owns the plan-side check, Stage I owns the release check.
- Stage J overlaps SI-4 (TLS, J.3) and SI-6 (secret rotation, J.4). The owner settles the boundary (`stage-j-plan.md` question 9).
- Testing lead runs T-SI tests when the owner says go, using the stack queue. This lead does not start a stack.

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines: branch, SHA, tests run with exact results, open OD items.
- Merge only into `int/stage-i`, with `--no-ff` and the `continuous-integration` gate. Never into `int/project` or `main`. Never push.
- Commit locally with the trailer `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
