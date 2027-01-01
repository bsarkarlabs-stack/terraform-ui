# Checkpoint: Laptop 1, branch dev

Read this first in any new IDE, session or agent. It is the single place for the current status. Detail lives in `docs/TASK_REGISTER.md` (status per task), `docs/EVIDENCE.md` (test runs with hashes) and `docs/decisions.md` (rules). If this file disagrees with those files, the committed decisions win and this file must be corrected in the same commit.

Written 2026-12-31 (IST) for Laptop 1 under D-042 (approved). Update it in the same commit as every verification change.

## 0. Current status (2027-01-01, Milestone 1 under the three-developer guide)

- dev HEAD: `c3dbb97` (web deploy of the same commit in progress at the time of writing). Live localhost: web at `6aa9dde`, then `c3dbb97` when that deploy finishes; api and validator at `dd4dd72` (their inputs did not change since).
- Developers and IDs (guide section 1): Main developer (M) F01, F03, F04, F06, E03. Full-Stack 1 (D1) K04, K05, G02, G03, G04. Integrator (D2) B02, B06, C03, F02, R04.
- Validation contract (API side, M): `docs/VALIDATION_CONTRACT.md`. Exit 6 = dependency not prepared, which is `unavailable` and charges no attempt. Validator side (D2) pending.
- Withdrawal (D-043): API verified (several requests, history kept). UI: the "keep" browser test passed; the "withdraw" test is re-running on a new request after the test-id fix in `c3dbb97`.
- Done on dev by M in this session, reviewed by no one yet: withdraw UI (`6aa9dde`, author M, reviewer pending D1), exit-6 judge (`956ec5e`, pending D2 review).
- Cursor IDE E2E: pending (quota). Not verified.
- G04 DB tests and GAP-20 tenant isolation (PostgreSQL, clean `2aa2fa8` archive): 22 passed, exit 0 (`docs/EVIDENCE.md`, 2027-01-01 entry). Host-level G04 and rejection-audit tests are also on dev.
- Blocker (2027-01-01): the G04 localhost run needs a request whose validation PASSES. Every dummy-payments stack has a provider block, and that rule stays unchanged, so the seeded request `req-9a5b6b54` went to NeedsCorrection (simulate: 409 no_local_commit, correct). Needed: a benign dummy fixture, outside the platform repo, or an approved passing project. Decision pending with the owner.
- Active (2027-01-01): D2 mirror matrix v4 on `56c0623` (after image rebuild), then cleanup; D2 R04 and C03 web check after it. D1 mocked UI tests for stale and not-current plan states, GAP-38 test dedupe review. Main: correction feedback, cancellation UI, lease recovery checks.
- Not verified: G04 simulate, approve, reject on localhost (D1, needs a seeded request). Offline mirror before and after rebuild (D2, matrix3 running; `22a6056`, `5e227f8`, `da548ba` not integrated until `MATRIX_EXIT=0`).

## 1. Repo state

- HEAD when this section was written: `765860a` (B05 fix). `origin/dev`: `96ad9b3`. Local dev was 28 commits ahead before the docs commit that adds this file. Run `git log --oneline -3 dev` for the current HEAD. The commit that contains this file is the checkpoint.
- Nothing pushed since `96ad9b3`. Push waits for section 6.
- Working tree has uncommitted changes from other agents. Commit only with explicit paths: `git commit --only -- <paths>`. Never `git add -A`, never reset, never force.
- Author per command: `GIT_AUTHOR_NAME=bsarkarlabs-stack GIT_AUTHOR_EMAIL=... GIT_COMMITTER_NAME=bsarkarlabs-stack GIT_COMMITTER_EMAIL=...`. Trailer: `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
- Laptop 2 (`parallel-development`, `ea595a7`) is paused. Not touched.

## 2. Verification status (D-042)

Counts. The task IDs C and D belong to both A–D and C–F, so they are counted once in the overall total.

| Scope | VERIFIED | Notes |
|---|---|---|
| Phase R | 1 of 6 | R01 (`a0931c4`). R03 PASS-WITH-GAPS, VERIFIED withheld until its record has SHA, command and counts |
| A–D (19) | **3 of 19** | B03, B06, D01 (B01, B02, B04, B05 withheld, see 2a) |
| C–F (19) | **0 of 19** | F02 downgraded: T-F13-01 and T-F7-04 have no independent PASS |
| Unique task IDs VERIFIED | 4 | R01, B03, B06, D01. The "/57" total is not reconciled yet (Naina item). Do not quote a percentage. |
| Formal acceptance (milestones) | 0 | Unchanged rule. |

### 2a. Restored or verified under D-042 (basis and evidence)

| Task | Status | Basis | Evidence |
|---|---|---|---|
| R03 | withheld | Aman PASS-WITH-GAPS: PostgreSQL 16.16, migrate to head `0021_merge_bind_stack_deps`, role checks. Tests image built `--no-cache`, uid 10001, `pip check` clean | EVIDENCE 2026-12-31 |
| B01 | withheld | Container, archive of `885cc95`: 13 passed, 1 skipped (`test_m6_4`, gated placeholder, not in T-B01 wording, backlog B-B01-2). Deps: R03 VERIFIED; A01 sequencing | EVIDENCE Aman queue |
| B03 | VERIFIED | Archive of `c160734` (includes `034f447`): 9 + 4 + 2 + 4 + 6 + 2 passed, 0 failed, 0 skipped | EVIDENCE restoration entry |
| B04 | withheld | Archive of `5273c2f`: 5 + 8 + 14 passed (+1 xfail T-SI-09, not a B04 case), 0 failed | same |
| B06 | VERIFIED | Archive of `c160734`: 4 + 2 + 4 passed, 0 failed, 0 skipped. Dep B03 VERIFIED | same |
| B02 | withheld | Archive of `2ad1c57`: `test_b02_default_deny.py` 9 passed. `test_auth_rbac.py` 13 passed on `5bdf705`. Dep B01 VERIFIED | EVIDENCE Aman queue batch 2 |
| B05 | withheld | Archive of `765860a`: `test_recovery.py` 11 passed, `test_sweep_loop.py` 2 passed. Dep B04 VERIFIED | EVIDENCE Aman queue batch 1 |
| D01 | VERIFIED | Archive of `2ad1c57`: 167 passed, exit 0. Working copy differs only by CRLF | EVIDENCE Aman queue batch 3 |
| F02 | withheld | Restored, no retest: QA PASS 17:57 with hashes still matching. E04 edge is sequencing (section 9) | EVIDENCE restoration entry |

### 2b. The six tasks VERIFIED on 2026-12-30 (re-evaluated under D-042)

| Task | Result | Reason |
|---|---|---|
| C01 | Not restored | Dep A02 (browser QA pending). Technical edge (section 9). Dep B03 is now VERIFIED. |
| D02 | Not restored | Dep D01 is not VERIFIED (technical). A tag-only container case was added at `5d3d6b0`, its PASS is pending. |
| F01 | Not restored | QA PASS 17:10 lists no file hashes, so the run cannot be matched to a revision. Targeted re-run needed. |
| F02 | Withheld, 2026-12-31 | Naina item 4: T-F13-01 and T-F7-04 have no independent PASS. |
| F03 | Not restored | Dep F01 must be re-run first. F.4 diffs do not touch its validator cases. |
| F05 | Not restored | Affected cases changed: `requests_db.py`, `stack_conflict.py`, the F.4 test file (`034f447`, `c160734`). 7 T_F4 functions need a re-run. Meera's list is in EVIDENCE. |

F04 was withdrawn earlier because `workspace.py` changed. Its current state: QA PASS on dirty hashes, retry-limit test is now non-vacuous (`d5940b5`), 7 targeted cases passed. Full case check and E04 still open.

### 2c. Withdrawal reason (2026-12-30 → 2026-12-31)

The six 2026-12-30 VERIFIED statuses were withdrawn on 2026-12-31 because their listed dependencies had no VERIFIED status (strict reading, Naina audit V1–V9, NOT ALIGNED). The withdrawal was written only in uncommitted files while the committed ledger still said 6/19. That contradiction is why this file exists. D-042 replaced the strict reading with technical vs sequencing dependencies.

## 3. Open work, owners and next gates

| Item | Owner | Status | Next gate |
|---|---|---|---|
| B05 sweep and recovery | Tanvi / Aman | Withheld: dep B04 QA PASS partial. Own tests PASS on `765860a` | Development follow-up only |
| B02 default-deny | Sana / Aman | Withheld: dep B01 QA PASS partial. Own tests PASS on `2ad1c57` | Development follow-up only |
| B07 Compose boot and restart | Nikhil / Aman | Committed `5bdf705` (host 18 checks pass) | Container boot and restart run, project `sbe-aarav-b07` |
| D01 current-hash QA | Aditya / Aman | VERIFIED on `2ad1c57` | Development follow-up only |
| D02 S4 classification | Aditya / Zoya | Tag-only container case committed `5d3d6b0` | Container run of `test_s4_classification.py -k T_D02` on `5d3d6b0`, after D01 VERIFIED |
| D03 target-VPC binding | Ananya / Ritu | Archive of `2e41d07`: 8 + 32 passed | Dep A02 VERIFIED (browser), then re-check |
| A01 review screens | Neha / Ritu | `69f6193`, `8a4bd32` | Ritu browser QA (fresh stack) |
| A02 EC2/subnet/SG review, VPC selector | Ananya / Ritu | `d04b103` | Ritu browser run on d2483f6: FAIL (CSP nonce defect, Omkar fixing) |
| A03 target change, focus | Isha / Ritu | `9bd0a78` | Ritu browser run on d2483f6: FAIL (CSP nonce defect, Omkar fixing) |
| C02 events (SSE) | Isha / Ritu | `2c861d3`, `3da1689`, spec `341e8ce` | Browser run on d2483f6: FAIL (CSP nonce defect blocks hydration; Omkar fixing) |
| C03 direct-URL tests | Sana / Ritu | `dc1f71b` (22 vitest passed) | Browser run |
| D04 inventory | Neha / Ritu | `ed49406`, `09e3c9d` | Browser run after C02, D02, D03 VERIFIED |
| C01 | Isha | QA PASS 19:59 (historical) | Re-QA after A02 VERIFIED |
| F01 | Zoya / Aman | QA PASS 17:10, no hashes | Targeted re-run, record hashes, then F03 |
| F03 | Zoya | QA PASS 18:00 | Restore after F01 re-run |
| F05 | Meera | QA PASS 18:16, affected | 7 T_F4 functions on archive of HEAD |
| F04 | Kabir / Meera | `d5940b5` | Full F04 case check, E04 |
| GRD-1 guardrails | Omkar | `e9015eb` | Independent QA |
| secret_check (Stage J) | Sana / Kavya | `d2483f6` | Independent QA. Known FN (`#`, `?`) and FP (path colon-at) pinned |
| D-041 web | Neha | `ca5e260` | Independent QA |
| K02, K04 | Ananya, Zoya | `8a9d8c7`, `5a34e95` | QA. K04 held, not in A–D |
| R04 baseline | Meera | `4d18df6` | Recount at candidate SHA |
| R02 | Naina | PASS-WITH-GAPS | Naina verify |

Active agents at this checkpoint (last report): Ritu (browser A02, A03, C02 on fresh stack). Aman has finished his queue batches Q1, Q2, Q4 and is waiting for B05's SHA (now `765860a`). Two runners at most.

## 4. Hashes (checked 2026-12-31)

- `api/tests/unit/test_validation_real_validator.py`: `8E881A34…` (matches F02 record)
- `validator/check.sh`: `7FF35CB1…` (matches)
- `validator/worker.sh`: `A742F6E8…` (matches)
- `api/app/services/validation.py`: `7472ABD4…` (matches)
- `api/app/services/requests_db.py`: changed by `034f447`, `c160734`. F05 record is stale.
- `api/app/services/stack_conflict.py`: changed by `c160734`. F05 record is stale.
- `api/tests/unit/test_stage_f_conflict_and_validator.py`: T_F4 functions changed by `c160734`. F05 record is stale.
- `workspace.py` (F04): `5879C963…` (record AC8F6A99 is older)
- `api/app/services/inventory.py`: working copy (CRLF) sha256 `6CEFFA5C…`. Git blob of the working file (normalised) equals the HEAD blob `605e6b4a`. That is why D01 needs a clean archive run on a commit SHA instead of this working-tree hash.

## 5. Known defects and blockers

- CRITICAL: web chunk scripts miss the CSP nonce, so React does not boot and no client screen works (Ritu, d2483f6). Omkar fixing. Blocks manual testing.
- B04 has no injected-failure rollback case (TEST_PLAN:41). B04 QA PASS partial.
- B01 885cc95 run lacks the 0009 inspection and the ORM-consistency case. B01 QA PASS partial.
- F02 T-F13-01 and T-F7-04 have no independent PASS. F02 QA PASS partial.
- R03 record needs archive SHA, command and counts.

- Host collection fails for any module that imports `app.main`, `hcl2` or `requests_db` (regex DLL blocked by Application Control). Host collection errors are not passes. Container runs are the only DB results.
- A02 and C02 browser runs have not passed on current commits.
- F01 has no file hashes recorded. F05 record is stale.
- F04: full case list not checked. Browser F10-1 and F10-2 are `fixme` (not passes).
- E04 browser run: T-E20-04 is `fixme`. E04 cannot be PASS until it runs.
- R02 and R04 counts are not reconciled. The "/57" total is not reconciled.
- Docs with stale text: `docs/TRACEABILITY.md:24` says "mock source script missing". The script exists (`scripts/make-mock-source.sh`, `855b4e4`). `docker-compose.e2e.yml` CRLF comment may be stale (B07 agent).
- Naina's push-gate hold (on `979bec5`): (a) 6/19 claim in TESTING_BACKLOG line 53 (fixed in the docs commit); (b) this file's section 1 and 6 were stale (fixed here); (c) register and EVIDENCE "awaiting push" text for `2f907ca`, `5a34e95`, `63e9e61`, `40d1297` is stale, they are ancestors of `origin/dev` (fixed in the docs commit); (d) commit metadata not inspected by Naina yet.

## 6. Push to origin/dev

- Local is ahead of `origin/dev` by the commits listed in section 1 (from `96ad9b3` onward). None of them is VERIFIED because of the push. Each is recorded with its own status in section 2 and in the register.
- Push is fast-forward only, no force. Before push: (1) run `git log --format='%h %an <%ae> | %s' origin/dev..dev`, check author; (2) `git log --format='%h %B' origin/dev..dev`, check trailer; (3) `git diff --name-status 96ad9b3 dev`, check paths; (4) grep for `VERIFIED` claims in the diff; (5) Naina re-check PUSH-OK on the exact HEAD; (6) owner go-ahead.
- Pushing is outward-facing. Do not push without (5) and (6).

## 7. Decisions pending owner

- **D-042:** APPROVED 2026-12-31, in `docs/decisions.md`. Proposal file marked approved.
- **B01 m6_4:** not in T-B01 wording. Excluded from the required set, moved to backlog B-B01-2. Owner may object.
- Product items, parked to backlog (not dependency-blocked): A02 instance selector contract, K05 clean cancel, mock-source `128141d`, 42 legacy deletions (needs a D-entry), Sana DSN trade-off (`#`, `?` FN), path colon-at FP, D-039 consequence (keys stored before the change are not replayed), managed-DB destructive guard (database-name check), orphan `/settings` route, B-C02-1 malformed-cursor 400 decision.

## 8. How to resume

1. `git status` and `git log --oneline -10 dev`. Confirm HEAD. If it moved, update section 1 in the same commit.
2. Read the register row for the task, then its EVIDENCE entries.
3. Before any QA run, compare file hashes with section 4 or the record. Re-run only if a hash changed or the record is missing a commit.
4. Do not repeat a test whose commit and environment are unchanged. Cite the earlier entry.
5. Container runs use `git archive <sha>` into a fresh directory, a project named `sbe-<agent>-<task>`, and `docker compose -p ... down` with the exact volume only. Never `-v` on another project.
6. Record each result in `docs/EVIDENCE.md` with commit SHA and file hashes. Then update sections 2 and 3 here in the same commit.

## 9. Dependency classification (D-042)

Method: source imports (`from app...`), shared files and commit stat. Unclassified edges are technical until checked.

| Edge | Class | Evidence |
|---|---|---|
| F02 → E04 | Sequencing | F02 tests import source_hosts, local_promotion, validation, tests.validation_support. No import of platform_api, store, or agent modules. Validator scripts have no agent or heartbeat reference |
| F01 → E04 | Sequencing | validation.py uses a lease field, but that is B-chain code, not E04 |
| F03 → F01 | Technical | Same file `validation.py` for pre-init and the five-phase pipeline |
| F03 → F02 | Technical | Shared validator path (F02 VERIFIED, so satisfied) |
| F04 → F01 | Technical | F04 imports validation |
| F05 → F03 | Technical | local_promotion imports validation |
| F05 → F04 | Sequencing for F05 cases; F.4 cases affected by D-041 | Only the T_F4 functions use requests_db |
| B03 → B02 | Sequencing | `22cbe18` adds tests only; B03 code does not depend on B02 |
| B04 → B03 | Sequencing | test_two_process_claim imports leases, store, db.schema; not requests_db |
| B06 → B03 | Technical | test_sweep_and_live imports requests_db, which B03 changed |
| B01 → R03 | Technical | Container and PostgreSQL infrastructure |
| B01 → A01 | Sequencing | B01 tests have no web imports |
| B02 → B01 | Technical (default, not yet checked) | B02 is marked dependent in TASKS.md; B01 is VERIFIED, so satisfied either way |
| D01 → C01 | Sequencing | D01 tests import app.config, discovery, integrations, services.inventory; none imports routers, schemas, web or requests_db |
| D01 → B02 | Sequencing | `22cbe18` adds tests only |
| D02 → D01 | Technical | HTTP case runs the real discovery path |
| C01 → A02 | Technical (intent; confirm with Isha) | Form files (NewChangeForm, A02 files) |
| D03 → A02 | Technical (TASKS.md) | Selector and form files |
| E01–E04, G, H, J, Z | Not classified this turn | Default technical until checked |

## 10. Time-based schedule (planning targets, IST, not guarantees)

Constraints: two runners at most (Ritu on browser; one container runner). One heavy job at a time. Free RAM floor 50 MB. Estimates are targets. They depend on each run passing.

| Time | Item | Owner | Depends on | Output |
|---|---|---|---|---|
| 17:30 | Docs commit (this file, register, EVIDENCE, TASKS, BACKLOG, decisions) | PM | none | commit SHA recorded here |
| 17:35 | Naina push-gate re-check on new HEAD | Naina | docs commit | PUSH-OK or hold list |
| 17:30–17:50 | B05 full `test_recovery.py` on `765860a` | Aman | Tanvi fix (done) | PASS → B05 VERIFIED candidate (dep B04 VERIFIED? B04 is VERIFIED, so yes) |
| 17:50–18:00 | B02 `test_b02_default_deny.py` | Aman | none | PASS → B02 VERIFIED |
| 17:50–18:20 | A02/A03/C02 fresh-stack browser (running) | Ritu | fresh stack | A02, A03, C02 VERIFIED or FAIL |
| 18:00–18:15 | D02 tag case on `5d3d6b0` | Aman | D01 for VERIFIED only | PASS recorded; VERIFIED waits D01 |
| 18:15–18:35 | D01 clean archive run on docs commit SHA, sha256 lines | Aman | none | D01 VERIFIED if PASS |
| 18:35–18:50 | F05 7 T_F4 functions on archive of HEAD | Meera | none | F05 restore candidate |
| 18:50–19:10 | F01 targeted re-run with hashes, then F03 | Zoya | none | F01 and F03 restore candidates |
| 18:20–18:50 | A01 browser (fresh stack) | Ritu | A02 not required (A01 deps R03, B01) | A01 VERIFIED or FAIL |
| after A02 VERIFIED | C01 re-QA, D03 re-check | Isha, Ananya | A02 | C01, D03 candidates |
| after C02, D02, D03 VERIFIED | D04 browser | Ritu | those | D04 VERIFIED or FAIL |
| 19:10–19:30 | B07 Compose boot and restart on HEAD | Aman | B01, B05, B06 | B07 VERIFIED candidate |
| 19:30+ | F04 full case check | Meera | F01 | may slip past 19:43 |
| 19:43 | Checkpoint report | PM | all above | updated sections 2 and 3, commit |

Realistic outcome by 19:43 if all runs pass: about 4 more A–D tasks (B02, B05, B07, D01 or D02, A-tasks after browser). Not all 19. Failures move their row to FAIL and are reported as such.
