#!/usr/bin/env bash
# Checks an HCL fixture with terraform fmt and validate, then tflint and a policy scan when they are installed.
# No AWS calls, no backend, no credentials, no network installs. Safe to run locally and in CI.
#
# Usage: bash scripts/check-hcl.sh [fixture-dir]
#   fixture-dir defaults to tests/fixtures/hcl/valid-subnet (must pass).
#   tests/fixtures/hcl/bad-subnet is a known-bad fixture: the script must exit non-zero on it.
# Set TERRAFORM=/path/to/terraform if it is not on PATH.
# validate needs the providers already present. The image may bake them in as a prepared working directory
# (SBE_TF_BAKED_WORKDIR, which must contain .terraform). This script never runs `terraform init`.
# Exit codes: 0 all checks ran and passed; 1 a check failed; 2 INCOMPLETE (a check was SKIPPED, so it is not a pass).
# Missing tflint, trivy or checkov is reported as SKIPPED with the reason; nothing is installed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="${TERRAFORM:-terraform}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

FIXTURE="${1:-$ROOT/tests/fixtures/hcl/valid-subnet}"
FIXTURE="$(cd "$FIXTURE" && pwd)"
FAILED=0
SKIPPED=""

# Copy the stack and the example tfvars into a scratch dir so nothing is written to the repo.
cp "$FIXTURE/main.tf" "$WORK/main.tf"
cp "$FIXTURE/terraform.tfvars.example" "$WORK/terraform.tfvars"

# 1. Format check on the stack and the example tfvars.
if (cd "$WORK" && "$TF" fmt -check -diff -no-color); then
  echo "fmt: OK"
else
  echo "fmt: FAILED"
  FAILED=1
fi

# 2. Validate only against providers already present in a baked-in working directory. No init, so no download
#    and no network. Without that directory validate is SKIPPED with the reason, never reported as a pass.
if [ -n "${SBE_TF_BAKED_WORKDIR:-}" ] && [ -d "$SBE_TF_BAKED_WORKDIR/.terraform" ]; then
  cp -R "$SBE_TF_BAKED_WORKDIR/.terraform" "$WORK/.terraform"
  if (cd "$WORK" && "$TF" validate -no-color); then
    echo "validate: OK"
  else
    echo "validate: FAILED"
    FAILED=1
  fi
else
  echo "validate: SKIPPED (no baked-in provider directory: SBE_TF_BAKED_WORKDIR must point at a directory that contains .terraform; this script never runs terraform init)"
  SKIPPED="$SKIPPED validate"
fi

# 3. tflint, only when it is already on PATH. Default rules only: no --init, so no plugin download.
if command -v tflint >/dev/null 2>&1; then
  if (cd "$WORK" && tflint --no-color); then
    echo "tflint: OK"
  else
    echo "tflint: FAILED"
    FAILED=1
  fi
else
  echo "tflint: SKIPPED (tflint is not on PATH; not installed by this script)"
  SKIPPED="$SKIPPED tflint"
fi

# 4. Policy scan, only when trivy or checkov is already on PATH (trivy is preferred).
if command -v trivy >/dev/null 2>&1; then
  if trivy config --exit-code 1 --quiet "$WORK"; then
    echo "policy (trivy config): OK"
  else
    echo "policy (trivy config): FAILED"
    FAILED=1
  fi
elif command -v checkov >/dev/null 2>&1; then
  if checkov -d "$WORK" --quiet; then
    echo "policy (checkov): OK"
  else
    echo "policy (checkov): FAILED"
    FAILED=1
  fi
else
  echo "policy: SKIPPED (neither trivy nor checkov is on PATH; not installed by this script)"
  SKIPPED="$SKIPPED policy"
fi

if [ "$FAILED" -ne 0 ]; then
  echo "check-hcl: FAILED ($FIXTURE)"
  exit 1
fi

if [ -n "$SKIPPED" ]; then
  echo "check-hcl: INCOMPLETE (skipped:$SKIPPED). Not a pass."
  exit 2
fi
echo "check-hcl: OK"
