---
name: reliability-triage
description: Triage procedure for failing, intermittent or unhealthy tests and test stacks on the SBE platform, including the one-minute health watch during a run. Use when a test container turns unhealthy, a browser or API suite fails without a clear cause, a spec passes on one run and fails on another, or a stack must be brought up or torn down.
---

# Reliability triage

Scope: diagnosis of test and stack failures. It adds no service and no retry wrapper. Stack rules are in
`docker-test-stack`. Test rules are in `testing-base`.

## Health watch during any run

- While a stack or suite runs, check every 60 seconds: container health (`docker inspect` health status), the API
  `/health` response, and the web response for the port in use.
- An unhealthy or exited container is reported to the Team Lead within the same minute, with the last 50 log lines
  that contain no secret. Do not wait for the suite to finish.
- The watch is read-only. It does not restart a container. Restarting needs the Team Lead's decision, because a restart
  can change the result of the run.

## Triage order

1. Preserve the evidence first: container state, the health log, the tail of the failing service's log, the failing
   test name and the first error line. Keep it in the scratchpad or the `work/` folder, not in Git.
2. Classify the failure as one of: harness (ordering, identity, environment or a missing setup), data (fixture or seed),
   real defect in the product, or environment (ports, volumes, stale image). Name the evidence for the class.
3. Rerun the same failing test at most twice with identical inputs. After two identical failures, stop rerunning and
   diagnose.
4. Specs that stop or restart the API (the outage spec) run alone with `--workers=1`. Specs that need an identity run
   after the identity switch, not under the default admin identity.
5. Only one E2E stack and one Docker regression run per machine. Check that none is running before starting one.

## Rules

- Never weaken an assertion, skip a test, or add a sleep to hide a race. A race is fixed by waiting on a visible
  condition, or by fixing the state it depends on.
- A failure that cannot be reproduced is reported as intermittent, with the runs that passed and failed. It is not
  reported as passed.
- Never print a token, password, lease token or secret while collecting logs. Redact the log before sharing it.

## Report

Test ID, class (harness, data, defect, environment), first error line, evidence path, the owner of the fix, and
whether the failure blocks an acceptance ID.
