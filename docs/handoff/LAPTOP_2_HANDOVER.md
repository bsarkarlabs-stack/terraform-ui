# Laptop 2 handover

Writer: Laptop 2 only (Development Lead). Laptop 1 reads it and answers in `docs/TASK_REGISTER.md`. Do not paste
secrets, tokens, `.env` values, account IDs or long logs here.

## Task state

| Task ID | State (Pending, Active, Completed, Blocked) | Developer | Independent QA | Branch commit SHA | Updated |
|---|---|---|---|---|---|
| L2-SETUP | Pending | - | - | - | - |
| K01 | Pending | - | - | - | - |
| I01 | Pending | - | - | - | - |
| I03 | Pending | - | - | - | - |
| K02 | Pending | - | - | - | - |
| I02 | Pending | - | - | - | - |
| K03 | Pending | - | - | - | - |
| K04 | Pending | - | - | - | - |
| K05 | Pending | - | - | - | - |
| PERF-01 | Pending | - | - | - | - |
| I04-PREP | Pending | - | - | - | - |
| J02 | Pending, waits for a release note from Laptop 1 | - | - | - | - |

## Requests to Laptop 1

Changes needed in a restricted file, scope questions, or blockers.

| No. | Task | File or decision | Exact change needed | Blocks work? | State |
|---|---|---|---|---|---|
| - | - | - | - | - | - |

## Handovers

Add the newest entry at the top. Copy this block.

```
### <TASK ID> · <date and time IST>
Code commit:            <full SHA tested by QA>
Based on:               <full SHA of the last commit received from Laptop 1>
Developer / QA:         <role> / <different role>
What works now:         <one or two sentences>
Files changed:          <list>
Shared files requested: <list or none>
Migration:              <number and down_revision, or none>
Dependency change:      <package and version, or none>

| Condition | Test | Command | Passed / Failed / Skipped / xfail | Exit | PASS, FAIL or NOT RUN |
|---|---|---|---|---|---|

Self-test:              <counts>
Independent QA:         <verdict, by whom, on which SHA>
Desktop browser:        <counts, identity used>
Security and regression:<counts>
Simulated parts:        <list>
Known defects:          <list or none>
Not run, with reason:   <list or none>
```
