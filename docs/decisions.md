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
| D-017 | Five-minute blocker rule: a stall watcher reads file changes in each task's write paths and test logs, with a per-task assignment time (agent transcripts do not update while running). Main session reviews as the lead. No second cron job | Keeps one scheduled monitor | Watcher proves unreliable |
| D-018 | No git identity is configured here. Commits reuse the established author of origin/main via per-command environment variables; no config is changed | GAP-30: preconfigured author, nothing invented | Owner configures another identity |
| D-019 | Tests run from api/Dockerfile.test with dev requirements built in; no per-run pip download | Network failures and lost time observed | - |
| D-020 | The API never gets the Docker socket. It writes a validation job folder to the work volume; a long-running validator container (network none, non-root, no credentials) processes it and writes a typed result file | Master 17.14 isolation; simplest option without a socket | Queue needs more than one worker |
| D-021 | User priority: finish stages E and F (local, simulated Cursor) before other work. P1 security fix continues. Preview stopped to free memory (host 0.2 GB free) | User instruction | E and F verified locally |
| D-022 | Two teams: A-D (lead Isha) and E-F (lead Kabir), see docs/TEAM_PLAN.md. At most 8 concurrent agents | Owner directive; host memory | Memory headroom changes |
| D-023 | User directive supersedes the D-021 ordering: security blockers and red tests first, then C-F completion. Max 8 concurrent agents, one slot reserved for verification; every handback passes docs/runbooks/DEFINITION_OF_DONE.md. |
| D-024 | Gate exit 3 (incomplete) is acceptable only when independent QA covers each uncovered item on the same content hash. Use BASE=<frozen revision> while C-F is uncommitted. Every gate exit code is logged in docs/EVIDENCE.md. |
| D-025 | Restore the historical TEST-ONLY `docker-compose.e2e.yml` from `855b4e4^` so T-C15 and the acceptance stack can run. `stack.py` and LOCAL_TESTS still require it. Laptop stack stays on 3000/8000. Reversal: if a later owner decision keeps extra compose files removed. |
| D-026 | Current release is desktop and laptop only. Mandatory browser acceptance is Playwright `--project=desktop` at 1280 px, plus desktop stages when those stages are in scope. Mobile projects (`mobile`, `mobile-acceptance`, `@mobile`, 390 px) stay in the tree as optional checks and are out of scope for this release. Reversal: a later release that names phone or tablet users. |
| D-027 | Enable `aws_vpc` in the catalog so D.10-3 / S4 configuration-only modify of a Git-defined VPC can open the form. Inventory already maps `vpc` to `aws_vpc` and offers Request a change. A requested type that is not enabled must not silently fall back to another enabled type. This is a D03/T-D10-03 bug fix, not a new resource journey. IAM/KMS stay blocked. Reversal: a later catalog decision that removes VPC modify. |
