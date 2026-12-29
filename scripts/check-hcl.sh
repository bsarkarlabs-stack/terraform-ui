#!/usr/bin/env bash
# Checks the reference HCL fixtures with terraform fmt and validate.
# No AWS calls, no backend, no credentials. Safe to run locally and in CI.
# Note: `terraform init` downloads the AWS provider from the public registry (provider metadata only).
#
# Usage: bash scripts/check-hcl.sh
# Set TERRAFORM=/path/to/terraform if it is not on PATH.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="${TERRAFORM:-terraform}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

FIXTURE="$ROOT/tests/fixtures/hcl/valid-subnet"

# 1. Format check on the stack and the example tfvars (copied so nothing is written to the repo).
cp "$FIXTURE/main.tf" "$WORK/main.tf"
cp "$FIXTURE/terraform.tfvars.example" "$WORK/terraform.tfvars"
(cd "$WORK" && "$TF" fmt -check -diff -no-color)
echo "fmt: OK"

# 2. Validate the stack without a backend (no AWS calls).
(cd "$WORK" && "$TF" init -backend=false -input=false -no-color >/dev/null && "$TF" validate -no-color)
echo "validate: OK"

echo "check-hcl: OK"
