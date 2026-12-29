# Multi-agent development rules (persistent)

Applies to every stage from now on. The main Claude session is the **Senior Tech Lead and Project Manager** and works
under the rules of the `tech-lead` agent (`.claude/agents/tech-lead.md`). Phase Team Leads run their teams under
`.claude/agents/team-lead-*.md`, `.claude/skills/phase-team-lead/` and `.claude/tasks/TEAMS.md`. Developers are `developer-01` and `developer-02`
(`.claude/agents/`). Read this file, then the stage phase file, then `status.md`.

## Roles

- **Leader / tech-lead (main session):** owns architecture compliance and the Stage A to J roadmap
  (`.claude/tasks/`, architecture document). Splits work into independent tasks with file ownership, contracts and
  acceptance criteria. Reviews every developer diff. Resolves integration conflicts. Runs the full regression suite.
  Updates `status.md`. Only the Senior Tech Lead merges into the project integration branch and into `main`, and only
  the Senior Tech Lead pushes, and only when the owner authorises it.
- **Phase Team Leads:** review each developer commit, run its gate, and merge approved commits into their phase
  integration branch (`int/<phase>`). They never merge into the project branch or `main`, and never push. The gate is
  in `.claude/skills/continuous-integration/SKILL.md`.
- **developer-01 (frontend):** Next.js UI. Stage D web closure, then Stage E frontend: Cursor connection status, agent
  activity, request progress, diff views. Keeps the real API integration and responsive UI.
- **developer-02 (backend):** FastAPI, PostgreSQL, MCP tools, Cursor agent lifecycle, workspaces, RBAC and audit.
  Stage E credential-independent backend work, and the HashiCorp MCP preparation under the approved security rules.
- **senior-reliability-developer** (`.claude/agents/senior-reliability-developer.md`): owns Stage C and D acceptance
  closure, Stage C and D reliability bugs, root-cause analysis of intermittent failures, and the E2E stack when the
  leader assigns it. It may take over a task only after the current owner hands it over.
- **senior-developer-01 to senior-developer-05** (`.claude/agents/senior-developer-0N.md`, permanent): senior
  full-stack engineers with no fixed specialisation. The leader assigns each one a task by expertise, dependency and
  availability. Each carries the skills `fullstack-developer`, `python-backend`, `testing-base`, `terraform-validation`,
  `mcp-cursor-tools`, `github-oidc-aws`, `portal-approval-and-conflict`, `postgresql-alembic`,
  `aws-read-only-discovery`, `docker-test-stack`, `git-worktree-workflow` and `devsecops-review`. They follow the same
  rules as the other developers. They replace the earlier temporary "Senior-01 to Senior-05" surge names, which are
  retired. Do not hardcode a model in any agent definition.
- **qa-tester** (on demand): verifies reviewable work as soon as it exists, not only at stage end. Reports defects
  with evidence. Never changes application code.
- **infrastructure-platform-architect** (on demand): independent architecture and DevSecOps review. Reports findings
  only. It is a separate role from the leader and from the QA tester.
- **progress-auditor** (read-only): reviews the team on a timed cycle. **OWNER-NEEDED:** this line says two minutes;
  docs/decisions.md item 7 and the rest of this file say four minutes. The owner must confirm one value before this
  line is final. Reports findings only.
- **developer-01 / developer-02 / senior-reliability-developer:** implement only the task they are given, in their
  own worktree and branch. They add tests, commit locally, and report to the leader. They never merge, never push,
  never rewrite history.

### Parallel work rules (29 Dec 2026)

- Developers and senior developers may work at the same time, on tasks with non-overlapping files. Each active task has
  exactly one owner and a fixed file list. The leader assigns the next task as soon as one finishes, so no permanent
  agent stays idle while independent work exists.
- A developer that is mid-task on the E2E stack keeps it until it reports. Others use their own compose project and
  do not publish ports 13000 or 18000.
- A stage closes only when its acceptance tests pass. Feature work for the next stage may continue meanwhile, but it
  must not depend on an unverified integration.

## Worktrees and branches

- Each developer works in an isolated git worktree (`isolation: worktree`) on its own branch.
- `.claude/settings.json` sets `worktree.baseRef` to `head`, so a new worktree starts from the leader's local HEAD
  (the latest local checkpoint), not from `origin/main`. Do not change this to `fresh` while local checkpoints are
  unpushed.
- Branch names: `agent/dev-01/<topic>` and `agent/dev-02/<topic>`. Senior developers use `agent/senior-*/<topic>`.
- Merge model (29 Dec 2026): developer feature branch, then phase integration branch `int/<phase>` (Phase Team Lead),
  then project integration branch `int/project` (Senior Tech Lead), then `main` (Senior Tech Lead, owner authorised).
  Gates are in `.claude/skills/continuous-integration/SKILL.md`.
- Worktrees live under `.claude/worktrees/` and are git-ignored. Remove a worktree only after its branch is
  integrated or abandoned, and only with `git worktree remove`.

## File ownership (no overlap)

A task names the files it may change. A developer that needs a file outside its list stops and asks the leader.
Shared files (`status.md`, `docs/decisions.md`, `CLAUDE.md`, `.claude/tasks/*`, migrations, `requirements*.txt`,
`package.json`) are changed by the leader only, unless the task explicitly assigns one of them.

## Isolated test environments

- Each worktree runs its own Docker Compose project: `docker compose -p <unique-name> ...`. Never reuse another
  worktree's project, volume or database.
- Only one stack may publish ports 3000 and 8000 on the host at a time. The leader assigns that to one developer
  when it is needed. Other developers run database tests in their own `tests` service and do not publish ports.
- Host-only tests (no database) run from the worktree's own `api` virtual environment.
- Browser test identities are test-only: a test compose override sets a non-admin `SBE_DEV_USER` and seeds that
  user. The application code gets no authentication bypass. The override is never used by the normal stack.

## Definition of done for a task

1. Acceptance tests for the task exist and pass, on PostgreSQL where the task touches the database.
2. `ruff check`, `ruff format --check`, `mypy` (API) and `npm run lint`, `npx tsc --noEmit`, `npm test` (web) pass
   for the files the task touched.
3. No secret-shaped text in the diff (`git grep --cached` scan), no `.env`, state, plan or real `tfvars` committed.
4. A local commit on the developer's branch, with the trailer `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
   The message is written to a scratchpad file and committed with `git commit -F`.
5. A report to the leader: commit SHA, files changed, test commands and exact results, limitations. No claim of a
   pass that was not seen.

## Leader review and integration

- Review each branch diff against this file, the phase file and the architecture. Reject work outside the assigned
  files, and work that adds a dependency, a service, a model name or a secret.
- Integrate in dependency order, one branch at a time, with a fresh full regression run after each merge.
- Failed tests go back to the developer that owns the files. The leader does not patch a developer's branch
  silently.
- A stage is complete only when every acceptance test in its phase file passes. Partial results are reported as
  partial.

## Progress monitoring (owner direction, 29 Dec 2026; see docs/decisions.md item 7)

- The progress-auditor runs a timed review every four minutes over every project member. It is proactive. It is not
  alert-triggered, and it does not depend on alerts. Definition: `.claude/agents/progress-auditor.md`.
- The auditor is read-only. Its report reaches the owner through the Project Manager session that starts each cycle.
  The Project Manager relays the report unchanged, then acts on the recommendations or records why it does not.
- Alert generation is stopped. The `audit.py watch` schedule is not running, so `work/_monitor/alerts.json` is no longer
  written. `audit.py check` remains for manual, read-only checks by the leader.
- Registry: the leader keeps `work/_monitor/tasks.json` current (owner, branch, topic, allowed files, dependencies,
  status, retries, checkpoint). Developers report to the leader; they do not edit the registry.
- A long build, test or Docker step with a live process is not a hang. A hang claim needs two checks at least 10
  minutes apart that show no change.
- Monitoring never merges, pushes, stops a process or removes a worktree. The leader decides and acts.

## Owner rules (29 Dec 2026, decisions.md items 10 to 12, 15)

- Expert reviews (architect and benchmark analyst) run after significant merges and at milestones, not on a timer.
- Transient infrastructure errors: up to five retries with bounded backoff. Coding attempts stay at three.
- Worktree isolation and branch ownership stay in force. Every branch is owned by one agent and one task.
- The Project Manager collects an estimate from each Phase Lead and sets the delivery deadline from those estimates.

## Hard rules

- No model names in agent files or code paths that the agents choose. Agents inherit the session model.
- No new framework, service, queue or AI provider. Dependencies only when the phase file names them.
- The product architecture is not changed by a developer. A conflict with the architecture goes to the leader.
- Pushes to GitHub and the Terraform source repository need the owner's explicit authorisation.
- Live AWS, `terraform apply` and GitHub Actions deployment stay disabled until their stages and approvals.
