# Phase 02f: Stage F validation, isolated workspace and local request branch (plan)

Status: **planned, not started.** Dependencies (corrected, owner 28 Dec 2026): starts after Stage E's simulated tests pass (E.1 to E.20, see [02e-stage-e-cursor-integration.md](02e-stage-e-cursor-integration.md)). **Complete end-to-end acceptance (F.5) requires Stage E, including the real Cursor tests E11.** Independent components (F.1 to F.4) can be built and tested with the simulated agent while E11 waits for the owner.
Replaces: the validation and local-branch tasks of the earlier Stage D draft (phase 02d, now replaced).
Source: architecture section 17.13 (revised roadmap), phases M3 and M4 in [04-validation.md](04-validation.md) and [05-pr-plan.md](05-pr-plan.md).

## Rules agreed for this stage

1. **Static security and path checks run before any `terraform init`.** The static stage reads files only and rejects the diff before anything executes.
2. **Validation runs in an isolated disposable workspace** (a fresh temporary folder per validation, deleted after). It has no production or AWS credentials in its environment. Environment variables that look like cloud credentials are removed before the process starts.
3. **No network except the provider registry** for `terraform init -backend=false`. Tests run with the network disabled and prove the scan does not need it.
4. **Local only:** a local bare repository stands in for the source. Nothing is pushed to GitHub in this stage.
5. **Never `main`.** The commit goes to `req/<request-code>`. A branch name that does not match is refused.

## Flow (owner diagram, 28 Dec 2026)

Reference image: [docs/design/stage-f-flow.png](../../docs/design/stage-f-flow.png). Authoritative order:

```mermaid
flowchart TD
    A["Cursor code diff via submit_code_diff"] --> B["Static checks before init: path, type, size, symlink, deny-list, tflint, trivy config"]
    B --> C["Isolated workspace: no network, no credentials, time and size limits"]
    C --> D["terraform fmt"]
    D --> E["terraform init with offline provider mirror and locked versions"]
    E --> F["terraform validate"]
    F --> G{"All checks passed?"}
    G -- No --> H["Return structured errors to Cursor via MCP"]
    H --> A
    G -- Yes --> I["Git conflict check and base verification"]
    I --> J["Request branch req/CODE and commit"]
    J --> K["Authorized GitHub push (inactive until owner approves)"]
    K --> L["Stage G: plan, approval, apply"]
```

How the diagram's top box "Lint and Security Scan" is placed: its checks (tflint and trivy config) do not run Terraform, so they run in box B before init, as the owner requires. The "All checks passed?" gate (G) collects every result, including the failures from fmt, init and validate. Any failure goes back to Cursor; the platform never rewrites the code.

## Validation order (fixed, matches the flow above)

1. Path rules on the diff: only files inside the stack directory; no symlinks; no binary files; no path traversal; total size limit.
2. File type rules: `.tf` and `.tfvars.example` only.
3. Static deny-list (HCL parse with `python-hcl2`, no execution): provider blocks, backend overrides, `local-exec`, `external`, `file`, provisioners, `terraform` blocks that change the backend, inline secret patterns.
4. Copy of the stack into the disposable workspace, with the diff applied there.
5. `terraform fmt -check -recursive` in the workspace.
6. `terraform init -backend=false` and `terraform validate` in the workspace (no credentials, no network except the registry).
7. Result to `code_revisions.validation_status`; failed checks as short codes (no file contents). The request moves to `Validated` or `NeedsCorrection` through the existing state machine.

## Tasks

### F.0 Documentation
- [ ] F0-1 `docs/design/validation.md` with the rules above, the deny-list and the size limits.
- [ ] F0-2 Event types `request.validated`, `request.committed` and the `validation` payload format (short codes only).

### F.1 Static checks (no Terraform execution)
- [ ] F1-1 Path, type, size and symlink checks. The lock file `.terraform.lock.hcl` is protected: any add, modify or delete by the agent is refused (owner decision, 29 Dec 2026). The F.1 rule refuses it as a changed file, and the F.7 presence check requires it to exist.
- [ ] F1-2 Deny-list scan with `python-hcl2`.
- [ ] F1-3 Tests: T-F1-01 valid subnet change passes; T-F1-02 provider block rejected; T-F1-03 path outside the stack rejected; T-F1-04 `local-exec` rejected; T-F1-05 oversize diff rejected; T-F1-06 symlink rejected; T-F1-07 secret-looking value rejected.

### F.2 Isolated workspace
- [ ] F2-1 Disposable workspace per validation; environment reduced to an allowlist (PATH, HOME set to the workspace, TF_IN_AUTOMATION); cloud credential variables removed.
- [ ] F2-2 `fmt`, `init -backend=false`, `validate` run with a timeout; output truncated and filtered before storage.
- [ ] F2-3 Tests: T-F2-01 fmt violation becomes NeedsCorrection; T-F2-02 validate error becomes NeedsCorrection; T-F2-03 workspace deleted after the run; T-F2-04 credential variables absent in the child environment (test sets a fake one and proves it is not passed).

### F.3 Local request branch
- [ ] F3-1 Local bare repository `local-remote` in the work folder, created by a script, git-ignored.
- [ ] F3-2 Commit to `req/<code>` with a fixed identity (`sbe-platform-test`) and a platform-built message with the request code; never `main`.
- [ ] F3-3 Event `request.committed` and an audit entry with the commit id (no patch content).
- [ ] F3-4 Tests: T-F3-01 commit lands on `req/<code>` only; T-F3-02 `main` untouched; T-F3-03 branch-name guard.

### F.4 Conflict check (local)
- [ ] F4-1 Refuses a second open request for the same stack, and refuses an existing `req/<code>` with different content. Blocks and reports; never overrides (decisions.md).
- [ ] F4-2 Tests: T-F4-01 same stack blocked with the other request code; T-F4-02 different stack allowed.

### F.5 Simulated end-to-end
- [ ] F5-1 The simulated MCP client claims, edits the workspace copy, submits; the platform runs F.1 to F.4; the dashboard shows Validated and the commit id over SSE.
- [ ] F5-2 Screenshots reviewed by the assistant.
- [ ] F5-3 Real run in Cursor (requires E11 to be passed by the owner): the agent's diff goes through F.1 to F.4 and the dashboard shows Validated. Recorded separately from F5-1; the simulated run is never reported as the real one.

## Acceptance

All T-F tests pass on PostgreSQL where persistence is involved; the simulated end-to-end run (F5-1) passes; the real Cursor run (F5-3) passes after Stage E is accepted; the source repository is untouched; `status.md` lists M4 GitHub push, plan, approval and apply as pending with their owner inputs.

## Owner requirements added (28 Dec 2026) and their tasks

Stage F keeps every task above. These requirements are added. Schema changes for this stage go into one migration, numbered `0009` (working name, confirm when Stage F starts). `0006` is Stage E's second revision (`0006_stage_e_cursor`), and `0007` and `0008` are on feature branches. Stage D uses `0004_discovery`, Stage E uses `0005_stage_e_cursor` and `0006_stage_e_cursor`. See docs/decisions.md (29 Dec 2026 rows).

### F.6 Context detection
- [ ] F6-1 Project, target, stack and repository are taken from the request row only (never from the agent's free text). The stack directory must match a discovered root stack from Stage D.
- [ ] F6-2 A root stack is a directory with its own `terraform` configuration and backend reference name; a directory with no root or two matching roots is refused as ambiguous.
- [ ] F6-3 Dependencies are the local module calls inside the stack. Each dependency must resolve inside the repository.
- [ ] F6-4 Target environment comes from the target row (`uat`, `staging`, `production`, `other`). The environment decides which config rules F.9 applies.
- [ ] F6-5 Tests: T-F6-01 detection matches the request's stack; T-F6-02 ambiguous stack refused; T-F6-03 dependency outside the repository refused.

### F.7 Trusted sources and locked versions
- [ ] F7-1 Providers: only `registry.terraform.io/hashicorp/aws` at the pinned version in the platform (not the agent). Any other provider block is refused (also in F.1).
- [ ] F7-2 Modules: only local paths inside the repository, or sources on an allowlist. Anything else refused.
- [ ] F7-3 `.terraform.lock.hcl` is required in each applicable Terraform root stack (owner decision, 29 Dec 2026). A missing file is refused with the reason. The validator checks that its provider hash matches the pinned version. Cursor must never create, modify or delete the lock file: any such change is refused by F.1 (see F1-1). Provider upgrades are never automatic; they need a separate, owner-approved validator action.
- [ ] F7-4 Offline provider mirror: the validator image carries the pinned provider binary (filesystem mirror), verified by its SHA-256 at image build. The validator does not download providers at run time.
- [ ] F7-5 Tests: T-F7-01 module source outside allowlist refused; T-F7-02 missing lock file refused; T-F7-03 provider version other than the pinned one refused; T-F7-04 `init` succeeds with the network disabled, using only the mirror.

### F.8 Lint and one IaC scanner, compared with the baseline
- [ ] F8-1 Linter: `tflint` (with the AWS ruleset at the pinned version). Scanner: one tool only. Provisional choice: `trivy config` (Checkov is the alternative). The F.1 deny-list keeps only checks no scanner covers (provisioners, `local-exec`, `external`, backend override, inline secret patterns). This avoids duplicate checks.
- [ ] F8-2 Baseline: run the same checks on the base commit and on the candidate. A finding counts only if its rule and resource address are new, or the resource block changed. Existing legitimate blocks that the change does not touch are not reported.
- [ ] F8-3 Each reported finding is short: rule id, resource address, file, line, one sentence. No file contents.
- [ ] F8-4 Tests: T-F8-01 tflint violation in a new block returns a structured error; T-F8-02 scanner finding in an existing untouched block is not reported; T-F8-03 new scanner finding in a changed block is reported.

### F.9 Environment configuration validation without secrets
- [ ] F9-1 Variables from the candidate `*.tfvars.example` (and the target's allowed variable list) are checked against the module's `variable` blocks: unknown key, wrong type, missing required value.
- [ ] F9-2 Values that look like secrets (keys, tokens, ARNs with account numbers) are refused. The refusal message names the key only, never the value.
- [ ] F9-3 Secret values are referenced by name (`secret_refs`), never written into the diff.
- [ ] F9-4 Tests: T-F9-01 unknown variable for the environment refused; T-F9-02 secret-looking value refused and the value absent from the response and logs; T-F9-03 secret reference by name accepted.

### F.10 Structured errors, retry limits and concurrency
- [ ] F10-1 On any failed check, `submit_code_diff` returns `validation_failed` with a list of `{check, code, file, line, message, hint}`. Messages are sanitized and capped at 200 characters. The request moves to `NeedsCorrection`. The platform never rewrites the code.
- [ ] F10-2 Retry limit: at most `SBE_VALIDATION_MAX_ATTEMPTS` (default 5) per request, and at least `SBE_VALIDATION_MIN_INTERVAL_SECONDS` (default 30) between submissions. Beyond the limit the request moves to `Failed` with reason `retry_limit`. Each attempt is a `validation_runs` row.
- [ ] F10-3 Concurrency: validation and commit take a PostgreSQL advisory lock keyed by a hash of project, target and stack directory. Two runs for the same stack are serialized; other stacks are not blocked.
- [ ] F10-4 Tests: T-F10-01 structured error shape in the MCP response; T-F10-02 attempt beyond the limit → `Failed` with `retry_limit`; T-F10-03 two concurrent runs on one stack serialized (PostgreSQL); T-F10-04 runs on different stacks not blocked; T-F10-05 minimum interval refused with a retry hint.

### F.11 Base verification, idempotent branch and commit tracking
- [ ] F11-1 Before commit, the current tip of `main` in the local bare repository is compared with the base SHA recorded at claim. If it moved: re-apply the patch on the new base in the workspace. If the patch does not apply or overlaps changed files, the request moves to `NeedsCorrection` with reason `base_moved`. Nothing is overwritten.
- [ ] F11-2 Branch `req/<code>` is created idempotently. Same tree hash on rerun → reuse the existing commit, no new commit. Different content on an existing branch → conflict, reported, not overwritten.
- [ ] F11-3 Commit SHA, base SHA and branch name are stored on the request (`requests.branch_name`, `requests.commit_sha`) and on the `code_revisions` row.
- [ ] F11-4 GitHub push is prepared but inactive: a `RepositoryPusher` interface with a `LocalBareRepoPusher` (used now) and a `GitHubPusher` that returns `NotConfigured` until an authorized repository connection and owner approval exist.
- [ ] F11-5 Tests: T-F11-01 base moved, no overlap → patch re-applied, new commit; T-F11-02 base moved with overlap → `NeedsCorrection` (`base_moved`), branch untouched; T-F11-03 rerun with the same tree → same commit, no duplicate; T-F11-04 different content on the existing branch → conflict; T-F11-05 `GitHubPusher` returns `NotConfigured` and makes no network call.

### F.12 Dashboard progress, recovery and events
- [ ] F12-1 New events (migration `0005` updates the CHECK list): `request.validation_started`, `request.validation_finished`, `request.validation_failed`, `request.retry_limit`, `request.committed`, `request.conflict`. Payloads are short codes and counts only.
- [ ] F12-2 Dashboard shows: current check, sanitized log excerpt (capped), failed checks, retry history, branch name, commit SHA. Updates through SSE (Stage B.7).
- [ ] F12-3 Restart recovery: a `validation_runs` row still `running` at startup is marked `interrupted`, its workspace is removed, and the request returns to `CodeReady` with the attempt counted.
- [ ] F12-4 Tests: T-F12-01 events arrive in order including a retry; T-F12-02 restart during a run → `interrupted`, workspace removed, request retryable; T-F12-03 log excerpt has no secret-looking value.

### F.13 Isolation of the validator
- [ ] F13-1 Each validation runs in a short-lived container (`validator` image, same Docker host) or, if the container is not available in a test environment, a subprocess with the same limits. The workspace is a fresh directory, mounted read-write only; the source is mounted read-only.
- [ ] F13-2 Restrictions: network disabled, no credentials in environment (allowlist only), CPU and memory limits, per-step time limit (default 120 s), process killed on timeout, output truncated before storage.
- [ ] F13-3 Tests: T-F13-01 network call from inside the validator fails; T-F13-02 cloud credential variable set in the caller is absent in the validator; T-F13-03 runaway step killed at the time limit; T-F13-04 workspace deleted after the run.

### Step acceptance
Each F.6 to F.13 step passes its own tests before the next step starts. The simulated end-to-end run (F5-1) must include F.6 to F.12.

## Pending for later (not in this stage)

- GitHub push, PR and branch protection (needs a GitHub connection and commit identity decision Q-D).
- `terraform plan` against AWS (needs read credentials and I-2).
- Approval and UAT apply (needs owner sign-off and AWS write roles).

## Secrets for the validator path: Stage F part (proposed 29 Dec 2026, owner review pending)
Design: [secrets-and-credentials.md](../../docs/design/secrets-and-credentials.md) section 12.
- [ ] SEC-F1 Validators (fmt, validate, tflint, the scanner) run with a scrubbed environment. No broker output and no inherited variables reach them (SEC-T07).
- [ ] SEC-F2 Environment-specific checks use reference names only, never values.
- [ ] SEC-F3 Validator logs pass the redaction filter. Test: SEC-T01 on the validator's stdout and stderr.
