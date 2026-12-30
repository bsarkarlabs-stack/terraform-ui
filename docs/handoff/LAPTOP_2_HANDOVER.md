# Laptop 2 handover

Writer: Laptop 2 only (Development Lead). Laptop 1 reads it and answers in `docs/TASK_REGISTER.md`. Do not paste
secrets, tokens, `.env` values, account IDs or long logs here.

## Task state

| Task ID | State (Pending, Active, Completed, Blocked) | Developer | Independent QA | Branch commit SHA | Updated |
|---|---|---|---|---|---|
| L2-SETUP | Pending | - | - | - | - |
| K01 | Pending | - | - | - | - |
| I03-A | Pending | - | - | - | - |
| I02-A | Pending | - | - | - | - |
| I01-A | Pending | - | - | - | - |
| GRD-1 | Pending | - | - | - | - |
| K02 | Pending | - | - | - | - |
| K03 | Pending | - | - | - | - |
| PERF-01 | Pending | - | - | - | - |
| I02-B | Pending | - | - | - | - |
| K04 (wave 3, closed) | Pending | - | - | - | - |
| K05 (wave 3, closed) | Pending | - | - | - | - |
| I01-B (wave 3, closed) | Pending | - | - | - | - |
| I04-PREP (wave 3, closed) | Pending | - | - | - | - |
| J02 (wave 3, closed) | Pending | - | - | - | - |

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
Local Docker check:     <fresh start, restart, migration, logs: PASS or FAIL each>
Feature flag:           <name, tested off and on, or none>
Security and regression:<counts>
Simulated parts:        <list>
Known defects:          <list or none>
Not run, with reason:   <list or none>
```
