# Offline Terraform validator (F02 toolchain)

Terraform, TFLint with the AWS ruleset and Trivy in one container. Nothing is installed on the host.
Run from the repository root (Git Bash).

## Build (needs network; one build at a time)

```bash
docker build -t sbe-aarav-validator:local validator
```

## Run (no network)

```bash
bash validator/run.sh tests/fixtures/hcl/valid-subnet   # expect exit 0
bash validator/run.sh tests/fixtures/hcl/bad-subnet     # expect exit 1
```

`run.sh` applies: `--network none`, `--read-only`, uid 10001, `--cap-drop ALL`, `no-new-privileges`,
768 MiB memory with no extra swap, 1 CPU, 256 pids, two size-capped tmpfs, source mounted `:ro`,
no host environment or socket. Each tool is stopped after `CHECK_TIMEOUT` seconds (default 120).
The host kills the container after `SBE_WALL` seconds (default 600), exit 137.
Overrides: `SBE_MEMORY`, `SBE_CPUS`, `SBE_PIDS`, `SBE_IMAGE`, `CHECK_TIMEOUT`, `SBE_WALL`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | all checks passed |
| 1 | findings, tool failure, timeout or checksum mismatch |
| 3 | tool, mirror entry, ruleset or lock file missing |
| 4 | sandbox assertion failed |
| 5 | source rejected before init |

Any other non-zero code (for example 137, out of memory) is also a failure. Nothing is skipped.

## Worker (compose service `validator`)

`worker.sh` processes the job folders that `api/app/services/validation.py` writes under `work/_validation`.
One whole job has a wall-clock limit, `SBE_JOB_TIMEOUT` (default 600 s, below the API wait of 900 s). A job that
times out, is stopped, or was left unfinished by a dead worker gets `"status":"unavailable"` and is not rerun.
A verdict counts only when all five phases are in the log. A pids limit below 64 is refused (exit 4).

Tests (needs the built image; the working-tree `worker.sh` is bind-mounted; stub tools are used only to induce failures):

```bash
bash validator/test_worker.sh
```

## Regenerate the lock file

Only when the provider version changes. `terraform.lock.hcl` is written by Terraform, never by hand.
Build once, then:

```bash
MSYS_NO_PATHCONV=1 docker run --rm --network none --user 10001:10001 --memory 768m --pids-limit 256 -w /tmp \
  -v "$(pwd -W)/tests/fixtures/hcl/valid-subnet:/src:ro" --entrypoint sh sbe-aarav-validator:local -c \
  'cp /src/main.tf . &&
   terraform init -backend=false -input=false -plugin-dir=/opt/mirror >&2 && cat .terraform.lock.hcl' \
  > validator/terraform.lock.hcl
docker build -t sbe-aarav-validator:local validator
```

## Pinned inputs

| Input | Version | sha256 | Source |
|---|---|---|---|
| hashicorp/terraform image | 1.17.3 | `6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f` | https://github.com/hashicorp/terraform/releases/tag/v1.17.3 |
| tflint image (ghcr.io) | v0.66.0 | `65b9944a9274c4989492c1d79998c2801664bf8a55fddb4bd3a9e6d73a006ddc` | https://github.com/terraform-linters/tflint/releases/tag/v0.66.0 |
| aquasec/trivy image | 0.77.0 | `6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36` | https://github.com/aquasecurity/trivy/releases/tag/v0.77.0 |
| alpine image | 3.23 | `469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2` | https://hub.docker.com/_/alpine |
| tflint-ruleset-aws zip | v0.50.0 | `cdd433fdbc0929e7b9f9709dd9e72237fdfe1fc235674445c284b1e4b94a5c26` | https://github.com/terraform-linters/tflint-ruleset-aws/releases/download/v0.50.0/checksums.txt |
| AWS provider zip | 5.100.0 | `1589a2266af699cbd5d80737a0fe02e54ec9cf2ca54e7e00ac51c7359056f274` | https://releases.hashicorp.com/terraform-provider-aws/5.100.0/terraform-provider-aws_5.100.0_SHA256SUMS |

Fixture constraint is `~> 5.0`; 5.100.0 was the highest 5.x in the Terraform registry when pinned.

## Trivy supply-chain check (GHSA-69fq-xp46-6x23, CVE-2026-33634)

https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23 lists v0.69.4 to v0.69.6
(and `latest` during the March 2026 exposure window) as affected. 0.77.0 was released 2026-12-01, after
that window. `aquasec/trivy:0.77.0` and `ghcr.io/aquasecurity/trivy:0.77.0` resolved to the same digest
above. Cosign signature verification was not performed.

## Limits

- No modules are approved, so every `module` block is rejected. Subdirectories are rejected.
- The only provider in the mirror is `hashicorp/aws`.
- Block comments, provisioners, `external`/`http` data sources and scanner suppression comments are
  rejected by a text check. It is a pre-filter, not an HCL parser; the sandbox is the isolation boundary.
- Trivy uses the checks embedded in the binary. TFLint uses the ruleset defaults.
- Only the given directory is checked; comparing base and proposed source is the caller's job (F03).

## Worker mode (D-020)

`--entrypoint /usr/local/bin/sbe-worker` processes job folders under `/jobs` (the API's `SBE_WORK_DIR/_validation`, see
`api/app/services/validation.py`). Same sandbox flags as `run.sh`, with that folder mounted read-write at `/jobs`.
Mount only `_validation`, never the work folder itself: it holds the request clones and diffs.
Each job holds `base/` and `candidate/` with the stack's `*.tf`; the worker writes `out/` and `result.json`.
