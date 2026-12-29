# Design: validator isolation (Stage F.13)

Status: **PROPOSED, owner review pending (no code written).** Nothing in this document is built until the owner
decides the items in section 11 and Stage F starts. Owner inputs are shown as `<OWNER-INPUT: name>`. No limit in this
document is a recommended number, except the one already recorded as provisional in
[docs/decisions.md](../decisions.md) (per-step time limit 120 s, 28 Dec 2026).

Related: [02f phase file, section F.13 and Stage F rules](../../.claude/tasks/02f-stage-f-validation-and-local-branch.md),
[docs/design/secrets-and-credentials.md](secrets-and-credentials.md) section 12 (SEC-F1 to SEC-F3),
[docs/decisions.md](../decisions.md) (Stage F technical choices).

## 1. Purpose and threat model

The Cursor agent writes Terraform code. That code is untrusted input, even when it comes from a trusted tool.
Terraform itself can run code: providers, provisioners, `external` data sources and module init all execute on the
machine that runs them. The validator therefore must not be able to:

- reach the network, cloud APIs, the instance metadata service or any other host;
- read or write anything outside its own disposable workspace;
- see any credential, broker output, `.env` value or session token;
- run longer or use more CPU, memory, disk or output than the owner has allowed;
- change the trusted inputs: the pinned tools, the provider binary, the lock file rule or the base repository.

The static checks in F.1 and F.8 read files only and run before any Terraform process starts. The isolation in this
document applies to every step that executes a tool.

## 2. Execution unit

- **Validator image** (proposed name `sbe-validator`). A dedicated image, separate from `api/Dockerfile`. It holds:
  the pinned `terraform` CLI, the pinned `tflint` CLI with the pinned AWS ruleset, the pinned `trivy` CLI with the
  check data it needs offline, and the pinned AWS provider binary in a filesystem mirror (section 6).
- **One short-lived container per step** (proposed). Steps are: `tflint`, `trivy config`, `terraform fmt -check`,
  `terraform init -backend=false`, `terraform validate`. Each step starts a new container from the image digest, runs
  one command, and is removed when it ends. A step cannot leave a process behind for the next step. The trade-off is a
  few seconds of container start per step. Owner may choose one container per run instead (section 11, O-F13-6).
- **Same Docker host** as the `api` service (phase F13-1). The platform starts the container. The platform process
  keeps the only knowledge of the run and reads the result.
- **Test fallback.** If Docker is not available in a test environment, the phase file allows a subprocess with the same
  limits. A subprocess cannot enforce "no network" or "read-only root" by itself. A test that proves network isolation
  (T-F13-01) must run in the container. A fallback run is recorded as "not isolated" and is never used in production
  (section 11, O-F13-5).

## 3. Disposable workspace per run

- Each validation creates a **fresh directory** under the platform work folder (proposed path
  `work/_validation/<run-id>/`, git-ignored, like `work/` today). `<run-id>` is a new random id, never reused.
- The directory receives an **export of the stack only**: the files of the target stack and its local module
  dependencies (F.6), at the base commit, with the candidate diff applied. The export contains **no `.git` directory**,
  no other stacks, no other requests, no `work/_diffs` content of other runs and no broker output.
- The validator receives the workspace as the only writable path (section 4). Terraform's data directory, plugin
  cache and any temporary files stay inside the workspace.
- The workspace is **deleted after the run in all cases**: success, failed check, timeout, or platform error
  (`finally` semantics). Deletion removes the directory tree and checks that it is gone.
- **Restart recovery** (F12-3): on startup, the platform removes the workspace of every `validation_runs` row still
  `running`, and stops and removes any container with the platform's validation label whose run is not active.
- **Size limit** on the export and on the workspace while it runs: `<OWNER-INPUT: workspace size limit>`. The diff size
  limit is already in the F.1 validation rules (see docs/design/validation.md, F0-1, not yet written).

## 4. Restricted filesystem paths

| Path inside the container | Source | Mode | Purpose |
|---|---|---|---|
| `/` (image root) | validator image digest | read-only root filesystem | No writes to the image |
| `/workspace` | the run's disposable workspace | read-write | Stack copy, Terraform data directory, step output |
| `/tmp` | tmpfs, size `<OWNER-INPUT: tmpfs size>` | read-write, `noexec` | Scratch space for tools |
| `/opt/sbe-validator/providers` (proposed) | provider mirror in the image | read-only | Offline provider mirror (section 6) |
| Everything else | none | not mounted | No host paths, no Docker socket, no home directory, no `.aws`, no `.ssh`, no Git credentials, no `.env` |

Further controls:

- The process runs as a **non-root user** fixed in the image. The container drops all Linux capabilities and does not
  gain new privileges. It is not privileged.
- The platform never mounts the source repository, the bare local repository (F3-1) or the `work/` root. Only the run's
  own workspace is mounted.
- The workspace path is generated by the platform, never taken from the agent's text (F6-1).
- Terraform is configured to use no CLI configuration file from the host. The image supplies its own CLI configuration.
- A candidate file named `.terraform.lock.hcl` is handled by F.1 and F.7 (protected, never written by the validator).
  Terraform may update the lock file during `init`. The validator must compare the lock file with the pinned provider
  hash **before** and **after** `init`, and refuse the run if the file changed. The copy in the workspace is discarded
  with the workspace, so the change never reaches the base or the request branch.

## 5. Network

- The validator container starts with **network disabled** (no interface other than loopback, no DNS, no route).
  Metadata endpoints and cloud APIs are unreachable for the same reason.
- The provider mirror is inside the image (section 6), so `terraform init -backend=false` needs no network. This meets
  the rule "no network except the offline provider mirror" in the simplest form: the mirror is a local directory.
- Network is needed only at **image build time**, to fetch the pinned binaries. Build-time network is not part of any
  validation run.
- Option (not chosen): an internal mirror service on an internal-only Docker network with no external egress. It would
  need a new service, so it is not proposed unless the owner asks (section 11, O-F13-3).
- Tests: T-F13-01 (a network call from inside the validator fails) and T-F7-04 (`init` succeeds with the network
  disabled, using only the mirror).

## 6. Image build and pinning

Build inputs, all pinned:

1. **Base image**: pinned by digest, not by tag. Digest value: `<OWNER-INPUT: base image digest>`.
2. **Terraform CLI**: exact version `<OWNER-INPUT: terraform version>`, downloaded from the official release and checked
   against its published SHA-256.
3. **tflint** and its **AWS ruleset**: exact versions `<OWNER-INPUT: tflint and ruleset versions>`, each checked by
   SHA-256.
4. **trivy**: exact version `<OWNER-INPUT: trivy version>`. Its check data for `config` scans must be included in the
   image, because validation runs without network. Whether the data is bundled or a snapshot is an open item
   (section 11, O-F13-4).
5. **AWS provider binary**: exact version `<OWNER-INPUT: AWS provider version, see O-2>`, placed in the filesystem mirror
   layout under `/opt/sbe-validator/providers`. The Terraform CLI is set to install providers from this mirror only,
   with direct installation from the public registry disabled.

**SHA-256 verification at image build:**

- A manifest file lists the name, version and SHA-256 of every binary above. The manifest is committed to the repository
  and changed only through a reviewed change.
- The build computes the SHA-256 of each downloaded file and compares it with the manifest. **Any mismatch fails the
  build.** The build never falls back to an unverified file, and never accepts a hash from the download itself.
- The manifest values are **not** written in this document. They are recorded when the owner approves the pins.
- The provider hash in the manifest must match the provider hash that the committed `.terraform.lock.hcl` files expect
  (F7-3). The exact hash form used by the lock file (for example the `h1:` package hash) must be confirmed during the
  Stage F build, because it decides how the mirror is laid out (open technical check, section 11).

**Run-time use of the image:**

- Validation runs refer to the image by **digest**. A tag is never used in a validation run.
- The digest is set in configuration, proposed name `SBE_VALIDATOR_IMAGE` (value is a digest, not a tag). It is not
  hard-coded in code paths the agent can choose.
- A pin change (new Terraform, tflint, trivy or provider version) is a new reviewed change to the manifest and the
  digest. It is never automatic. A **provider upgrade** also needs the separate, owner-approved validator action
  described in F7-3.
- The build output is a new digest. Old digests stay available for rollback. Owner decides how long (O-F13-7).

## 7. No cloud credentials

- The container environment is built from an **allowlist**, not inherited from the platform process. Proposed list:
  `PATH` (image value), `HOME` (set to `/workspace`), `TMPDIR` (`/tmp`), `TF_IN_AUTOMATION=1`, `TF_INPUT=0`,
  `TF_CLI_CONFIG_FILE` (image value), and nothing else. Every other variable is dropped, including all `AWS_*`,
  `TF_VAR_*`, `TF_TOKEN_*`, `GITHUB_*`, `SBE_*` and `*_TOKEN`, `*_KEY`, `*_SECRET` variables.
- Variables for environment-specific checks (F.9) come from the candidate `*.tfvars.example` file, which has no real
  values. They are never passed through the environment. Secret values are referenced by name only (SEC-F2).
- No host credential path is mounted: no `~/.aws`, no SSH agent socket, no Git credential helper, no `.netrc`.
- No broker output and no inherited variable reaches a validator (SEC-F1, SEC-T07). The network is disabled, so
  instance metadata credentials are also unreachable (section 5).
- Tests: T-F13-02 (a cloud credential variable set in the platform process is absent in the validator). Proposed extra
  test T-F13-05: the validator environment equals the allowlist exactly.

## 8. Execution time limit

- **Per-step time limit: 120 s** (provisional, [docs/decisions.md](../decisions.md), 28 Dec 2026, "tunable by owner").
- **Whole-run time limit** (all steps together, including the static checks that run in the platform):
  `<OWNER-INPUT: whole-run time limit>`.
- On timeout the platform stops the container (graceful stop, then kill after `<OWNER-INPUT: stop grace period>`),
  removes it, and records the failed check as the short code `validation_timeout`. No partial output is treated as a
  pass.
- Enforcement is in two places: the platform's own timer (authoritative), and the container's runtime stop. The
  process tree inside the container is killed with the container, so no child process survives the step.
- Test: T-F13-03 (a runaway step is killed at the time limit and returns `validation_timeout`).

## 9. Resource limits

Each step container has these limits. Values are owner inputs:

| Limit | Value |
|---|---|
| CPU share or count | `<OWNER-INPUT: CPU limit>` |
| Memory (hard limit, no swap beyond it) | `<OWNER-INPUT: memory limit>` |
| Process count (PIDs) | `<OWNER-INPUT: PID limit>` |
| Open files | `<OWNER-INPUT: open-files limit>` |
| Workspace size (on disk) | `<OWNER-INPUT: workspace size limit>` |
| tmpfs size (`/tmp`) | `<OWNER-INPUT: tmpfs size>` |
| Captured output per step, before storage | `<OWNER-INPUT: output cap>` |
| Dashboard log excerpt (F12-2) | `<OWNER-INPUT: excerpt cap>` |

Rules that do not depend on the numbers:

- A limit that is hit is a failed check with a short code (for example `validation_resource_limit`). It is not
  silently ignored.
- Output is **truncated for display only, and says so** (a notice marks the cut). Validation decisions never use a
  truncated output: a check that cannot be read completely fails with a structured code.
- The output is passed through the redaction filter (SEC-F3) before storage. Stored text holds short codes and capped
  excerpts, never full file contents.

## 10. Results and cleanup

- Each step's exit code and time are recorded on its `validation_runs` attempt (F10-2). The stored error list uses the
  F10-1 shape: `{check, code, file, line, message, hint}`, with messages capped at 200 characters and sanitized.
- The platform reads the output file, redacts it, caps it, and then deletes the workspace (section 3).
- Container removal is checked. A container that cannot be removed is recorded as an incident event (short code only)
  and the platform does not start a new run until the leftover is cleaned up (proposed).

## 11. Owner decisions (all PENDING)

| ID | Decision | Status | Input needed |
|---|---|---|---|
| O-F13-1 | Exact pinned versions: Terraform, tflint and AWS ruleset, trivy, AWS provider (also O-2 in the dynamic catalog) | PENDING | Versions and their SHA-256 values, recorded in the manifest |
| O-F13-2 | Resource limits and the whole-run time limit (section 8 and 9) | PENDING | Every `<OWNER-INPUT: ...>` value in those sections. Per-step 120 s is provisional, not yet confirmed |
| O-F13-3 | Network model: no network with a bundled mirror (proposed) or an internal mirror service on an internal-only network | PENDING | Owner choice. The proposal adds no service |
| O-F13-4 | trivy check data: bundled in the image (proposed) or a reviewed snapshot updated by hand | PENDING | Owner choice, and the check-data update policy |
| O-F13-5 | Whether a subprocess fallback is allowed in test environments at all | PENDING | Owner choice. The fallback can never be used as production evidence |
| O-F13-6 | One container per step (proposed) or one container per run | PENDING | Owner choice |
| O-F13-7 | Retention of old image digests for rollback | PENDING | Number of digests and retention period |
| O-F13-8 | Image signing and an SBOM for the validator image | PENDING | Owner choice. Not in the current Stage F scope |
| O-F13-9 | Who approves the manifest and digest change, and where the approval is recorded | PENDING | Owner names the approver and the audit location |
| O-F13-10 | Work folder location for validation workspaces (proposed `work/_validation/`) | PENDING | Owner confirmation |

Technical checks that are not owner decisions, to be confirmed in the Stage F build:

- The lock file hash form and the mirror layout that Terraform accepts offline (section 6).
- Whether `terraform init -backend=false` rewrites the lock file in the workspace, and whether the before and after
  comparison in section 4 catches it.
- Container runtime flags in practice on the target Docker host (read-only root, no new privileges, dropped
  capabilities, network disabled, labels for cleanup).

## 12. Tests for F.13 (from the phase file, plus proposed additions)

| Test | Source | What it proves |
|---|---|---|
| T-F13-01 | phase file | A network call from inside the validator fails |
| T-F13-02 | phase file | A cloud credential variable set in the platform process is absent in the validator |
| T-F13-03 | phase file | A runaway step is killed at the time limit and returns `validation_timeout` |
| T-F13-04 | phase file | The workspace is deleted after the run (success and failure) |
| T-F13-05 | proposed | The validator environment equals the allowlist exactly |
| T-F13-06 | proposed | The root filesystem is read-only and writes outside `/workspace` and `/tmp` fail |
| T-F13-07 | proposed | A manifest hash mismatch at image build fails the build; no image is produced |
| T-F13-08 | proposed | A change to the lock file during a run is detected and the run is refused |
| T-F13-09 | proposed | A resource-limit hit returns a structured code, and truncated output never counts as a pass |
| T-F7-04 | phase file | `init` succeeds with the network disabled, using only the mirror |
| SEC-F1, SEC-F3 | secrets design | Scrubbed environment; redaction on stdout and stderr |

Tests run against the validator image with the network disabled. A test that cannot run in the container is reported
as "not isolated", never as a pass.

## 13. Out of scope

- Terraform plan or apply, and any AWS or GitHub call. Those stages keep their own isolation rules.
- Changes to the Cursor agent, the MCP tools, or the request state machine.
- A new service, queue, framework or AI provider. The validator stays a container run by the existing platform.
