# Progress audit: procedures

## Cadence

- `audit.py watch --every 120` runs one pass every 120 seconds. A pass costs one WSL git call per worktree and one
  PowerShell process list. It uses no AI and no tokens.
- The AI auditor runs only after a pass sets `invoke_auditor: true`. A standing alert is not sent again until its
  30-minute cooldown ends.

## Task lifecycle

`planned` → `active` → (`blocked` ↔ `active`) → `review` → `done`

- `review`: the developer has committed and reported; the leader has not yet accepted or integrated it. No idle alert
  is raised for `review`. Use it instead of leaving a finished task as `active`.
- `done`: accepted by the leader and integrated, or on `main`. A `done` task with uncommitted files raises
  `done_but_dirty`, so use `branch: null` for work the leader integrated.

The leader updates `work/_monitor/tasks.json`:

- when a task is assigned (`planned` → `active`, with owner, branch, topic, allowed files and dependencies);
- when a developer reports a block (`blocked`, with `blocked_since` and `blocked_reason`);
- when a retry is made (`retries` +1);
- when a branch is integrated or the task is accepted (`done`, with `checkpoint` set to the commit SHA).

A `done` task is not analysed again unless its branch becomes dirty (`done_but_dirty`).

## Task registry format

```json
[
  {
    "id": "T-C4",
    "owner": "developer-01",
    "branch": "agent/dev-01/c4-acceptance",
    "topic": "modify-form-e2e",
    "status": "active",
    "allowed": ["api/tests/e2e/**", "web/e2e/acceptance/**"],
    "depends_on": [],
    "shared_ok": false,
    "retries": 0,
    "checkpoint": null
  }
]
```

Fields `blocked_since` and `blocked_reason` are added only while `status` is `blocked`. Keep entries short. Do not put
file contents, secrets, configuration values or command lines in them.

## Leader procedure, each time an alert arrives

1. Run `audit.py check` (or read the latest `alerts.json` if `watch` is running).
2. If `invoke_auditor` is false, do nothing more. Resolved alerts are information only.
3. If it is true, read `alerts.json` and the registry entries it names. Read only the cited files or log lines.
4. Decide. Invoke the progress-auditor only if the cause is unclear from the evidence. Do not invoke it for a
   finding that is already clear.
5. Act yourself or send the developer the exact finding. Record the decision in the registry, not in chat.

## Auditor report

One short entry per anomaly:

- type and subject (task, branch or file)
- evidence: the alert line, the registry field, the file path, timestamps
- elapsed minutes since first seen
- confidence: confirmed or likely (and what would confirm it)
- recommended action: wait, ask for a progress report, rerun one named check, reassign ownership, split the task,
  or none. The Tech Lead chooses and performs any stop.

Do not repeat the snapshot. A hang is claimed only with evidence from two checks at least 10 minutes apart.

## Tests

`reference` and `tests/fixtures/*.json` hold the five scenarios: `active`, `idle`, `blocked`, `conflicting`,
`completed`, plus `scope` for scope, shared-file and dependency rules. Add a fixture before adding a rule.
