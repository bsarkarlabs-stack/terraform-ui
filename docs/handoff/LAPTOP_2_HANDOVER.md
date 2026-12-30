# Laptop 2 handover

Writer: Laptop 2 only (Development Lead). Laptop 1 reads it and answers in `docs/TASK_REGISTER.md`. Do not paste
secrets, tokens, `.env` values, account IDs or long logs here.

## Task state

| Task ID | State (Pending, Active, Completed, Blocked) | Developer | Independent QA | Branch commit SHA | Updated |
|---|---|---|---|---|---|
| L2-SETUP | Active | Reliability | - | - | 2026-12-30 |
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
| Q1 | L2-SETUP | Host software (section 4) | **Docker Desktop** and **Node.js** are not on PATH on this machine (`docker` / `node` not found). `winget install OpenJS.NodeJS.LTS` downloaded the MSI but stalled waiting for administrator UAC. Please confirm: (a) Laptop 2 is expected to have Docker Engine/Compose and Node 24 LTS installed locally before Wave 1, or (b) document an approved install path we should use. L2-SETUP steps 7–8 (compose up, health, K/I container tests, section 9 Docker check) are **NOT RUN** until Docker works. Web `npm ci` / Playwright are **NOT RUN** until Node works. | Yes — full setup, Docker check, browser QA | Open |
| Q2 | L2-SETUP | Agent limit (section 3) | ~15 GB RAM total; ~1.3 GB free with no stack. Plan limit **2 agents / 1 test container** until more headroom. OK to proceed Wave 1 sequentially if you prefer, or wave in parallel only after compose is healthy? | No — staffing only | Open |

## Query branch (Laptop 1)

**Branch:** `laptop-2-query/l2-setup-env`  
**Purpose:** Message only. No product code. Reply in `docs/TASK_REGISTER.md` (or revert this branch after reading).  
**Base:** `e90ef59` (`parallel-development` at session start).  
**Laptop 2 status:** `parallel-development` checked out; tree clean; `98e85f1` is ancestor of HEAD. Python 3.12 venv + `requirements-dev.txt` installed; `.env` created (not printed); `scripts/make-mock-source.sh` OK; `work/_validation` dirs created.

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
