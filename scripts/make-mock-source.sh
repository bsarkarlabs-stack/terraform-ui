#!/usr/bin/env bash
# Build a LOCAL mock Terraform source repo for the MCP test loop (no network, no GitHub).
# Source: tests/fixtures/hcl/valid-subnet. Output: .mock-source/ (git-ignored), one commit.
# The api container mounts it read-only and clones it per request. Re-run to reset it.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="$root/tests/fixtures/hcl/valid-subnet/main.tf"
out="$root/.mock-source"

[[ -f "$src" ]] || { echo "missing fixture: $src" >&2; exit 1; }

rm -rf "$out"
mkdir -p "$out"
cp "$src" "$out/main.tf"
cd "$out"
git init -q -b main
git add -A
git -c user.name="mock-source" -c user.email="mock-source@example.invalid" \
  commit -q -m "Mock source for the local MCP test loop"
echo "mock source ready: $out ($(git rev-parse --short HEAD))"
