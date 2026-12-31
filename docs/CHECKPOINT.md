# Checkpoint: Laptop 1, branch dev

Read this first in any new IDE, session or agent. It is the single place for the current status. Detail lives in `docs/TASK_REGISTER.md` (status per task), `docs/EVIDENCE.md` (test runs with hashes) and `docs/decisions.md` (rules). If this file disagrees with those files, the committed decisions win and this file must be corrected in the same commit.

Written 2026-12-31 for Laptop 1. Not a rule change.

## 1. Repo state at this checkpoint

- Local `dev` HEAD: `d2483f6`. `origin/dev`: `96ad9b3`. Local is 22 commits ahead, nothing pushed since `96ad9b3`.
- Push is not done. Push waits for the gates in section 6.
- Working tree: uncommitted changes from other agents. Commit only with explicit paths (`git commit --only -- <paths>`). Never `git add -A`, never reset, never force.
- Commit author: `bsarkarlabs-stack`, set per command. Trailer: `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.

## 2. Verification status (D-037 as written today)

C–F VERIFIED: **0 / 19**. Formal acceptance: **0 / 19**.

The six C–F tasks recorded as VERIFIED on 2026-12-30 were withdrawn on 2026-12-31 because their listed dependencies had no VERIFIED status. This is the interpretation used by the register, not the D-037 text. See `docs/proposals/D-042_TASK_VERIFICATION_PROPOSAL.md`, which asks the owner to decide it.

| Task | Own QA | Commit or hash | Dependency (TASKS.md) | Restorable now without retest? |
|---|---|---|---|---|
| R01 | VERIFIED on `a0931c4` (Naina PASS-WITH-GAPS) | in dev | none | Yes, already VERIFIED, not a C–F task |
| F02 | QA PASS 17:57: Zoya T-F13-03 3 passed (17:56), Ritu test_worker 31 passed (17:14) | files last committed `fb8eb02`; hashes match today (see 4) | **E04** | No under the current rule. Candidate only if the owner reads "dependency" as technical, not sequencing. E04 has no full PASS (browser is fixme) |
| F01 | QA PASS 17:10: 81 + 5 passed, hashes match | not re-checked today | E04 | No |
| F03 | QA PASS 17:59 case map | not re-checked today | F01, F02 | No (F01 blocked) |
| F05 | QA PASS 18:16 case map | F04 file hash moved (`workspace.py` AC8F6A99 to 5879C963) | F03, F04 | No. F04 needs re-QA |
| D02 | QA PASS 19:14 | depends on D01 | D01 | No |
| C01 | QA PASS 19:59 | depends on B03 and A02, neither has QA PASS | B03, A02 | No |
| F04 | QA PASS 39 passed on dirty hashes; retry test vacuous, PG failed-claim test missing; targeted re-run on `d5940b5`: 7 passed | moved hash | E04 | No |
| D01 | Old PASS on `inventory.py` hash `4A4896BB`. That hash is not in the git history of the file (LF and CRLF, last 60 commits) | current `6CEFFA5C` (CRLF working copy) | C01, B02 | No. Re-QA needed |
| T-SI-19 (Stage I) | QA PASS 16:45, 1 passed | | B06 (Open) | No. Not a C–F task |

Result: **0 restorable today under the current rule.** One candidate (F02) under a different reading of "dependency". Everything else needs its dependency QA PASS or a re-run on the current hash.

## 3. Open work, owners and next gates

| Item | Owner | Status | Next gate |
|---|---|---|---|
| R03 container readiness (Postgres 16, tests image, uid 10001) | Aman | PASS-WITH-GAPS, not VERIFIED (image not proven) | Tests image build and uid check |
| B01 denial tests | Arjun | commit `fcf6a92`, QA PASS on `2aafd15`, 2 skipped | Container run on `fcf6a92`. Skips must be resolved to pass |
| B02 default-deny | Sana | commit `22cbe18` | Container run (`tests/db/test_auth_rbac.py`, 13 tests) |
| B03 origin idempotency (D-039) | Rohan | commit `034f447` | Container run (9 tests) |
| B04 two-process claim gaps | Arjun | commit `5273c2f` | Container run |
| B05 sweep loop and recovery | Tanvi | commit `c382f10` | Container run (`sbe-aman-b05`) |
| B06 + D-041 disclosure | Rohan | commit `c160734` | Container run (4 + 2 + sweep cases) |
| A01 review screens | Neha | commit `69f6193`, `8a4bd32` | Ritu browser QA |
| A02 EC2/subnet/SG review, VPC selector | Ananya | commit `d04b103` | Ritu browser QA (running) |
| A03 target change, focus | Isha | commit `9bd0a78` | Ritu browser QA (running) |
| C02 events (SSE) | Isha / Neha | commits `2c861d3`, `3da1689`; spec `341e8ce` | Fresh-stack browser run (running). Last full run was FAIL 6/6 |
| C03 direct-URL tests | Sana | commit `dc1f71b` (22 vitest passed) | Browser run |
| D03 target-VPC binding | Ananya | commit `2e41d07` | Container run for 3 env tests and DB selector tests |
| D04 inventory | Neha / Ananya | commits `ed49406`, `09e3c9d` | Browser run after C02 and D02/D03 are VERIFIED |
| D01 current-hash QA | Aditya / Aman | docs entry `78f791f` | Container run on current hash. Commands in `docs/EVIDENCE.md` |
| F04 retry and failed-claim | Kabir / Meera | commit `d5940b5` (7 passed, targeted gate) | Full F04 case check and E04 |
| GRD-1 guardrails | Omkar | commit `e9015eb` | Independent QA |
| secret_check (Stage J) | Sana / Kavya | commit `d2483f6` | Independent QA. Known false negative (`#`, `?`) and known false positive (path colon-at) are pinned |
| R04 baseline | Meera | commit `4d18df6` | Recount at candidate SHA. Counts were grep-only, at `96ad9b3` |
| K02, K04 | Ananya, Zoya | commits `8a9d8c7`, `5a34e95` | QA. K04 held, not in A–D |

Active agents at this checkpoint: Aman (container queue) and Ritu (browser QA on A02, A03, C02 spec). Two runners at most.

## 4. Hashes used in this checkpoint (checked 2026-12-31)

- `api/tests/unit/test_validation_real_validator.py`: `8E881A34…` (matches F02 record)
- `validator/check.sh`: `7FF35CB1…` (matches)
- `validator/worker.sh`: `A742F6E8…` (matches)
- `api/app/services/validation.py`: `7472ABD4…` (matches)
- `api/app/services/inventory.py` working copy: `6CEFFA5C…` (CRLF). Committed blob `00360294…` (LF). Line endings only, per Aditya's check. Core autocrlf is on.
- `workspace.py` (F04): `5879C963…` (record AC8F6A99 is older)

## 5. Known defects and blockers

- Container runs for B01 to B06 and D03 env tests have not run. Host collection fails for any module that imports `app.main` (regex DLL blocked by Application Control). Host collection errors are not passes.
- A02 and C02 browser runs have not passed on current commits.
- D01 PASS is on a hash that does not match a commit.
- F04: vacuous retry-limit check fixed in `d5940b5`, PG failed-claim test added, but the full F04 case list has not been checked.
- E04 browser run: T-E20-04 is fixme. E04 cannot be PASS until it runs.
- Ledger and EVIDENCE contradictions (6/19 on committed lines) are being corrected in the commit that adds this file.
- Register dependency for F02 says "-", TASKS.md says E04. Owner to reconcile.

## 6. Push to origin/dev

- 22 local commits (from `96ad9b3` to `d2483f6`) are not pushed. They are NOT VERIFIED.
- Push is fast-forward only, no force. The owner's rule for the last push was: push with Naina's review and the PM decision recorded. Repeat that for this push: Naina re-check on the exact SHA, then push.
- Pushing is outward-facing. Do not push without that re-check and the owner's go-ahead.

## 7. Decisions pending owner

- **D-042 proposal:** `docs/proposals/D-042_TASK_VERIFICATION_PROPOSAL.md`. Not in force.
- Product items, parked in backlog (not dependency-blocked): A02 instance selector contract, K05 clean cancel, mock-source `128141d`, 42 legacy deletions, Sana DSN trade-off (`#`, `?` false negative), `http://host:8080/path:x@y` false positive, D-039 consequence (keys stored before the change are not replayed), managed-DB destructive guard, orphan `/settings` route.

## 8. How to resume

1. `git status` and `git log --oneline -10 dev`. Confirm HEAD matches section 1, or update section 1 first.
2. Read `docs/TASK_REGISTER.md` rows for the task you are on, then the matching `docs/EVIDENCE.md` entries.
3. Before any QA run, compare file hashes with section 4 or the task's record. Re-run only if a hash changed.
4. Do not repeat a test whose hash and environment are unchanged. Cite the earlier entry.
5. Record every result in `docs/EVIDENCE.md` with the commit SHA and file hashes, then update section 2 and section 3 here in the same commit.
