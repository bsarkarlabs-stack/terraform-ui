---
name: sbe-disposable-qa
description: Run any automated write (requests, plans, approvals, projects, fixtures) only in the verified disposable QA stack, never on the live localhost.
---

# sbe-disposable-qa

Use this before any test that creates, approves, rejects, withdraws or commits. Live localhost (ports 3000 and 8000,
project `sbe-aarav-live`, dummy-payments) is the owner's running app: read-only checks only.

## Where writes go

- Disposable QA stack: Compose project `sbe-e2e`, web `127.0.0.1:13000`, API `127.0.0.1:18000`. Started by
  `python -m tests.e2e.stack up --identity admin` from a clean `git archive` of dev HEAD (run it with `PYTHONPATH=.`
  from the archive's `api/` folder, NOT with `python -I`, which ignores PYTHONPATH).
- Seeded synthetic identities (`api/tests/e2e/seed_e2e_identities.sql`): `e2e-requester` (requests), `e2e-auditor`,
  `e2e-admin` (admin). Requester and approver must be different users; self-approval is refused by design.
- Never touch `sbe-aarav-live-*`, `sbe-aarav-kabir-db-1`, or another agent's containers and volumes. Cleanup of Docker
  networks or volumes belongs to the owner.

## Before a write is trusted

1. Read `GET .../requests/<code>` and `GET .../validation`. A request needs a passed validation before commit.
2. A stack needs `state_key_ref` before simulate (`state_identity_missing` otherwise). On a disposable stack, set it
   with the stack-setup tooling, not by editing rows by hand on the live database.
3. Record every status code and body; a refused step is a result, not a reason to retry blindly.

## Fixtures

- A root stack must have a `provider` block or a `terraform` block with `required_providers` or `backend`
  (`api/app/domain/stack_detection.py`). Otherwise the result is `no_stack`.
- Stack files may not hold a provider block when the provider-block rule applies (validation finding). Keep
  fixtures synthetic and benign: no AWS credentials, no remote state, no live resources.

## Commits (git)

- Commit with explicit paths only: `git commit --only -- <paths>` after `git add -- <paths>` for new files.
- Author and committer: the repository HEAD identity, plus the `Co-Authored-By` trailer.
- Never `git add -A`, never `--no-verify`, never a `safe.directory=*`.
- For a fixture repo you do not want to check out, use plumbing (`read-tree`, `update-index`, `write-tree`,
  `commit-tree`, `update-ref` with the old value) and never disturb its working tree.

## Reporting

Say which environment (QA or live), which commit, and the exact codes and bodies. Do not call a live-localhost read
"verified QA".

## Identity and role changes (added after the 2027-01-01 session)
- A QA-only membership change (for example giving an identity the approver role) is allowed only on the disposable QA stack. Record the
  before and after role, and revert it in the same run. Report the revert with a GET.
- Run at most two automated runners at once. Never run a second heavy QA job while another is active.
