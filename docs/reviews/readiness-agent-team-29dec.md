# Readiness check: agent registration and capacity (29 Dec 2026)

Written for: the owner and Senior Tech Lead, to decide whether the full agent team can launch.
Branch checked: `int/project` at `557fc13`. Working tree clean. No commits made, nothing pushed or merged.
Scope: read-only checks. No agent was spawned, no container was stopped, no file outside this record and `status.md` was changed.

## Verdict

**Not ready. The full team must not launch yet.** Three blockers (see below) and one count to confirm.

## 1. Registration

| Check | Result |
|---|---|
| Definition files in `.claude/agents/` | 22 files. The brief says 21: the count matches if `tech-lead` (the main session) is excluded. |
| `name:` in frontmatter matches the file name | Yes, for all 22 files. |
| Listed as available agent types in this session | All 22 appear, including `senior-developer-01` to `05`, `senior-reliability-developer` and `team-lead-stabilization` and `team-lead-stage-e` to `k`. |
| Spawn test (a real agent started and answered) | **Not run.** Spawning was not requested for this check, and the brief says not to launch the team before readiness is verified. |
| Owner confirmed a safe reload checkpoint (`TEAMS.md` §3, §8.2) | **Not confirmed.** The listing suggests the reload has happened, but the owner has not recorded it. |

## 2. Capacity

| Check | Result | Limit or rule |
|---|---|---|
| Logical CPUs | 16 | none stated |
| Total RAM | 11.6 GB | none stated |
| Free RAM at check time | **1.0 GB** | Full team not verified. Contributors: Memory Compression 1.16 GB, vmmemWSL 1.12 GB. |
| Free disk on C: | 80.7 GB | OK |
| Docker stack (`sbe-platform` web, api, db) | Running, all healthy, about 0.2 GB together | Dev stack |
| Other test databases running | **6 containers, all healthy and idle:** `def10-decided-dev-db-1`, `sbe-tl-int-db-1`, `sbe-h4-scan-db-1`, `qa-sd-reverify-db-1`, `sbe-tl-d7-db-1`, `sbe-d7-db-1`. About 0.3 GB together. | `TEAMS.md` §3: one concurrent Docker regression suite and one E2E stack per machine. |
| Git worktrees registered | 139 (many marked prunable) | No stated limit. Cleanup is an owner or Tech Lead decision. |
| Progress auditor watcher | **PID 8124 is not running.** `status.md` records it as the only watcher. No `audit.py` process was found. | `status.md`, 29 Dec PM checkpoint, Monitoring. |

## 3. Blockers

1. **Memory headroom.** With 1 GB free on an 11.6 GB host, 21 agents with their own Node or Python work would likely swap. Re-measure at a quiet time and set a limit before launch.
2. **Test-stack rule.** Six test databases from other worktrees are running alongside the dev stack. The one-stack-per-machine rule is not met. I did not stop them: they belong to other sessions and may be in use. The owner or Tech Lead must decide which to stop.
3. **Auditor watcher.** PID 8124 is gone. The progress-auditor policy (every four minutes, no alerts) needs a running watcher before launch, or a recorded decision that none is needed.

## 4. Items to confirm

- The brief says 21 agents; the repo has 22 definitions. This record treats `tech-lead` as the main session, not a team member. Confirm.
- Owner to confirm the reload checkpoint, if the senior developers and team-lead definitions are not already live.
- Owner to decide on the 139 worktrees: prune, keep, or set a cap.

## 5. Test databases (checked 19:12, 29 Dec)

Read-only: memory from `docker stats`, connections from `pg_stat_activity`, git state per owning worktree. No container stopped.

| Container | Owning worktree, branch | Connections | Git state | Memory | Proposal |
|---|---|---|---|---|---|
| `def10-decided-dev-db-1` | `agent-a9ae8d23fc89166e7`, `fix/def-10-decided` | 0 | Merged, clean, 0 unique commits | 61 MiB | Stop (candidate, needs approval) |
| `sbe-h4-scan-db-1` | `agent-a1b84192b0dd9b6f4`, `fix/h4-scan-before-store` | 0 | Merged, clean | 58 MiB | Stop (candidate, needs approval) |
| `sbe-d7-db-1` | `agent-a5e4ae0b167442464`, `agent/dev-02/d3-persistence` | 0 | Merged, clean | 26 MiB | Stop (candidate, needs approval). Server log shows failed logins for role `sbe`, which does not exist. |
| `sbe-tl-int-db-1` | `tl-d10-base`, `tl/d10-base-merge` | 0 | Merged, 1 uncommitted file | 61 MiB | Keep |
| `qa-sd-reverify-db-1` | `agent-ad97710d1f64f1b80`, `worktree-agent-ad97710d1f64f1b80` | 0 | Not merged, 1 unique commit | 67 MiB | Keep |
| `sbe-tl-d7-db-1` | Scratchpad `d7-src` of another session (`858084678610`) | 0 | Not a worktree of this session | 46 MiB | Not touched. Owned by another session. |

- Candidate saving: about 145 MiB container memory (61 + 58 + 26). Host RAM may recover less or later.
- Volumes stay. Stop with `docker stop` only, never `docker rm -v`.
- Free RAM before stops (19:16): 1.65 GB on 11.6 GB.

## 5a. Stop executed (19:18, approved by the owner)

- Rechecked just before stopping: 0 established connections on all three; no in-progress or pending task uses their worktrees or branches (D.2 and D.4, done, used the `sbe-d7` worktree); no doc references them.
- Stopped with `docker stop` only: `def10-decided-dev-db-1`, `sbe-h4-scan-db-1`, `sbe-d7-db-1`. Status now Exited (0). Volumes `def10-decided-dev_db-data`, `sbe-h4-scan_db-data` and `sbe-d7_db-data` still exist. Nothing removed.
- Other containers untouched: `sbe-platform` web, api and db; `sbe-tl-int-db-1`; `qa-sd-reverify-db-1`; `sbe-tl-d7-db-1`.
- Result: free host RAM 1.29–1.30 GB (19:18), not higher than before the stop. The top consumer is `vmmemWSL` at 1,457 MB, up from 1,120 MB. The freed container memory (about 145 MiB) was absorbed by the WSL VM growing, so the saving did not reach the host. Memory Compression is at 1,288 MB.
- Conclusion: stopping containers alone does not free host RAM here. The WSL VM and its git load (the auditor's cycle) need to be addressed first.

## 6. Worktree inventory (139, read-only)

Source: one pass over all 139 entries from `git worktree list`. Per-worktree columns are in `scratchpad/worktree-inventory.tsv`. No temporary agents were used: the single pass already covered every worktree, and repeating it in agents would repeat completed checks.

- Paths: 139 entries, 139 unique.
- Folder missing (stale registration): 2 — `stage-e/workspace-lifecycle` and `stage-e/context-tools`. Each has 1 unique commit not in `int/project`, not merged. Keep until the commit is reviewed.
- Detached HEAD: 2 — `agent-stagec-main-55d6d0c` and `terraform-ui-senior01-c02`.
- Uncommitted changes: 3 — `worktree-agent-a88db9bf0d3effa5d` (1 file), `tl/d10-base-merge` (1 file), and `int/project` (2 files, the readiness record and `status.md` edits from this session).
- Merged into `int/project`, clean, folder present: 63. These are cleanup candidates pending owner approval. Exclusions: the main checkout (`terraform-ui`, on `senior-01/c0-2-field-names`), the three sibling checkouts outside `.claude/worktrees`, and `preview-6a67d56` (backs the running `sbe-platform` stack).
- Not merged, with unique commits, clean: 69. Not cleanup candidates. Merge status is ancestry-based, so work integrated by cherry-pick or rebase may still show as not merged. Review before any removal.

Nothing was pruned, deleted or merged.

## 7. Watcher and reload

- Auditor: PID 8124 stopped after the cycle finishing at 17:53:47. No error is recorded in `cycles.log`. The likely cause is that the watcher was killed with its launching shell; this is not confirmed. Cycle time grew from about 60 s (09:36) to 2,771 s (17:53), so a four-minute cadence is not achievable at this worktree count. Watcher not restarted yet.
- Bottleneck: each git call runs in a new WSL login shell (about 0.9 s per call; about 550 calls per pass at 139 worktrees), and WSL memory is growing (vmmemWSL 1.46 GB). On owner direction the script stays on WSL Ubuntu git. A Windows-git variant was tried in a worktree copy, measured faster, and reverted. It is not kept.
- Timed pass: one WSL pass from the main checkout is still running (started about 19:15). Its timing will be recorded when it finishes.
- Decision needed from the owner: a four-minute cadence is not reachable on WSL at this worktree count. Options: (a) keep WSL and run every 30 minutes; (b) keep four minutes and reduce scope (for example, only worktrees in the task registry); (c) cache per-branch results by commit SHA so unchanged branches are skipped. Option (c) is a script change and needs approval.
- Reload checkpoint: not satisfied as recorded. `TEAMS.md` §3 and §8.2 require the owner to trigger the reload at a safe checkpoint, and `docs/decisions.md` and `status.md` have no entry for it. Remaining: owner records the checkpoint; spawn test for each definition in small batches; measure concurrency.

## 8. Not done

- No agent spawned. No container stopped. No worktree pruned. No merge or push.
- Launch of the full team stays blocked.
