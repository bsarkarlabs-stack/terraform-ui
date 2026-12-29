# Decision register (fresh baseline, 2026-12-30)

Earlier decision logs are superseded. Source of truth: master plan sections 17-18 and OWNER_AUTHORITY.md.

| ID | Decision | Rationale | Reversal trigger |
|---|---|---|---|
| D-001 | Fresh management baseline. Old docs, roles and status in Git history are not reused | Owner instruction | Owner says otherwise |
| D-002 | The supplied kit ZIP is not on this machine; `.claude/`, TEAMS.md, runbooks and missing docs are authored from the supplied root documents | 12 files supplied, 100 described | Original kit appears: diff and reconcile |
| D-003 | Kit prompts and KIT_VALIDATION.md stay untracked via `.git/info/exclude` | Kit rule: never commit staging prompts | - |
| D-004 | Named agents were not registered at first (initial Naina review ran as a fallback agent); the runtime listed all 22 later in the same session. Use registered types from then on | Honest activity reporting | - |
| D-005 | Own test resources use compose project `sbe-aarav`; all earlier containers and volumes are left untouched | Preserve data | - |
| D-006 | Local `.env` with random throwaway values, git-ignored | Required by compose; not a real credential | - |
| D-007 | R02 looks at Git history only for code and defect evidence; old decisions, tasks and roles are not reviewed or reused (narrows the R02 wording) | Owner instruction on fresh baseline | - |
| D-008 | F02/F03 toolchain and F01 code may be built by omkar-gupta before E04 closes; Karan keeps writing F01/F03 product code and Zoya verifies. All stay UNVERIFIED until E04 and verification | Master 17.13 permits independent build against local adapters | - |
| D-009 | API run "baseline2" uses a live read-only mount while fixers edit: it is a non-snapshot diagnostic, not a candidate verdict. Release verdicts come only from a committed, unchanged SHA | Naina finding 1 | - |
| D-010 | HashiCorp Terraform MCP is optional, read-only registry, off by default (task N03). sbe-infrastructure stays mandatory. Outdated file tests are updated to that contract without losing checks | Owner answer Q1 | - |
| D-011 | Manual Cursor IDE is primary; background execution is built and simulated under J | Owner Q2 | - |
| D-012 | Independent approval in every environment including UAT, bound, expiring, stale-aware | Owner Q3; supersedes any auto-apply | - |
| D-013 | Keep working EKS support; priority subnet, EC2, security group, import; unsupported operations are labelled | Owner Q4 | - |
| D-014 | GitHub and Bitbucket adapters, tested with local Git only (N04) | Owner Q5 | - |
| D-015 | First one complete subnet journey, then the rest in parallel | Owner Q6 | - |
| D-016 | Platform repository uses `main` only: no other branches or agent worktrees; only Aarav commits. `req/<code>` exists only in isolated fixture repositories | Owner directive | - |
| D-017 | Five-minute blocker rule: a stall watcher on logs and agent transcripts raises events; the main session reviews as the responsible lead (subagents cannot dispatch). No second cron job | Keeps one scheduled monitor | Watcher proves unreliable |
| D-018 | No git identity is configured here. Commits reuse the established author of origin/main via per-command environment variables; no config is changed | GAP-30: preconfigured author, nothing invented | Owner configures another identity |
