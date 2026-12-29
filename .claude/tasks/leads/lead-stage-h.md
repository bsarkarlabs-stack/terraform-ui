# Lead brief: Stage H (integrated pilot)

Base: origin/main `87a29b8`, 29 Dec 2026. Team: `team-lead-stage-h`. Full-stack lead: one senior-developer-stage-h seat, assigned by the coordinator (no definition file exists yet). Integration branch: `int/stage-h` (not yet created).

**Status: NOT STARTED.** Stage H starts only after Stages E, F and G are accepted. Until then the lead writes fixtures and test plans only.

## 1. Scope

- Sources: `.claude/tasks/07-pilots.md` (labelled Phase M6, UAT only) and `team-lead-stage-h.md` (end-to-end request, validation, branch, plan, approval, apply and dashboard across E, F and G).
- **No Stage H phase file exists.** The request workflows in `team-lead-stage-h.md` have no test IDs at all.
- **Acceptance IDs: 5 numbered, plus 3 unnumbered.**
  - Numbered: T6-01 to T6-05. These are the M6 pilot tests (EC2 stack, policy scan, SG impact view, shared-rule refusal, pilot scenarios 1 to 3). They do not test the request workflow. This is a conflict, see section 4.
  - Unnumbered (need IDs before work starts): H-IMP-1 (import pilot end to end), H-IMP-2 (acceptance: no real import before owner approval), SEC-H1 (account check before any plan; SEC-T03 is the reference).
- **On main:** `07-pilots.md`, `team-lead-stage-h.md`, the H2 account adapter (`api/app/integrations/account_identity.py`, and `api/tests/unit/test_account_identity.py`, ancestor `7374144`), which SEC-H1 uses.
- **On a branch:** nothing for Stage H. No Stage H branch exists.

## 2. Owned files

New paths only:
- `docs/design/stage-h-*.md` (new pilot plan; the leader places it in the phase set)
- `tests/fixtures/pilots/` (sanitized fixtures; fake IDs such as `vpc-0000test`)
- `api/tests/pilot/` (new pilot test package)

Not owned (do not touch):
- Every Stage E, F and G path (see the Stage G and E briefs).
- `api/app/integrations/account_identity.py` (H2, Stage I owns it).
- `web/app/**`, `web/components/**` (dev-07); `web/lib/**`, `web/e2e/**` (dev-08). Stage H UI waits for those merges.
- `api/app/services/inventory.py` and related files (dev-10); `request_queue.py` and `api/app/store/` (dev-09); `api/app/db/schema.py` and migrations (dev-11, PM).
- `.claude/tasks/*` is shared and PM-owned. The lead proposes text; the PM writes it.
- No real repository, no real AWS account, no real Cursor session. Sanitized sample sources only.

## 3. First three tasks, in order

1. **Assign IDs (H0).** Write `docs/design/stage-h-pilot-plan.md` (new). Give H-IMP-1, H-IMP-2 and SEC-H1 test IDs, and add IDs for each request workflow in `team-lead-stage-h.md`: Cursor to dashboard, dashboard to Cursor. Proof: a host-only check that every ID appears in the pilot plan.
2. **Sanitized pilot fixtures (stage-h-01).** Under `tests/fixtures/pilots/`: a valid subnet and bad variants, with fake IDs only. Proof: `scripts/check-hcl.sh` passes on the new fixtures, and a grep finds no real account ID, ARN or host name.
3. **SEC-H1 account gate.** Before any plan, the target account is verified; a wrong account is refused and nothing runs. Use the H2 adapter with a stub STS response. Proof: `api/tests/unit/test_account_identity.py` (already on main) plus a new `api/tests/pilot/test_sec_h1_account_gate.py`. Blocked on the owner decision where the expected account ID is stored (secrets design O-1, open in `status.md`).

## 4. Gates

**Blocks Stage H (real work):**
- **Stage E, F and G acceptance.** None is accepted today (see `lead-stage-g.md` section 4 and TEAMS.md section 5).
- **Stage I gate.** `stage-i-plan.md` section 1 says Stage I blocks G and H. TEAMS.md section 4 says Stage I runs in parallel and gates only real use. Owner to resolve.
- **Owner approval of the target account and the data-sharing decision** (H-IMP-2; `decisions.md`). Until then the pilot uses sanitized source only.
- **Owner sign-off to make AWS changes** (P-19; `06-approval-apply.md`, "Blocked by").
- **Conflict in the phase numbering.** `07-pilots.md` is M6 (EC2 pilot). The request workflows in the Stage H scope have no phase file. The coordinator must decide whether T6-01 to T6-05 are Stage H acceptance IDs.

**Steward role.** The lead keeps the Stage H gate list current and sends changes to the coordinator. The lead does not decide gates. The `steward` skill is not this role.

## 5. Start conditions

- Now: the H0 pilot plan, the fixtures, and the SEC-H1 test design. None of these calls AWS, GitHub or Cursor.
- Code and workflow runs: Stages E, F and G accepted, the Stage H phase IDs assigned, and the owner's sign-off for the target account and AWS changes.

## 6. Parallel plan

- Runs in parallel with the Stage G design. Shares no file with G, because G owns approvals and plans and H owns fixtures and pilot tests.
- Uses the stack queue owned by the testing lead. H does not start a Docker stack itself.
- The pilot tests read the Stage G plan-JSON contract only after G1-2 is merged in `int/stage-g`.
- Stage J items that are "multi-project" wait for H (`stage-j-plan.md` section 4).

## 7. Reporting

- Report to the Senior Tech Lead (coordinator) in at most 10 lines: branch, SHA, tests run with exact results, open gates.
- Merge only into `int/stage-h`, with `--no-ff` and the `continuous-integration` gate. Never into `int/project` or `main`. Never push.
- Commit locally with the trailer `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
