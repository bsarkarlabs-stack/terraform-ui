#!/usr/bin/env bash
# Build the disposable local Git source repository the api service mounts read-only at /srv/source.
# No network and no remote. Files are copied unchanged from tests/fixtures; nothing is generated.
#
#   scripts/make-mock-source.sh        builds or refreshes .mock-source/ (git-ignored)
#
# Safe to run again: unchanged fixtures give no new commit. A non-empty folder that this script did not create
# is never touched.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
src="$root/tests/fixtures/hcl/valid-subnet"
out="$root/.mock-source"
files=(main.tf terraform.tfvars.example)
marker="sbe.mocksource"

for name in "${files[@]}"; do
  [[ -f "$src/$name" ]] || { echo "missing fixture: $src/$name" >&2; exit 1; }
done

if [[ -L "$out" || ( -e "$out" && ! -d "$out" ) ]]; then
  echo "refusing: $out is not a plain folder" >&2
  exit 1
fi

# Ownership is proved by a marker in the folder's own .git/config, never by a parent repository.
if [[ -d "$out" && -n "$(ls -A "$out")" ]]; then
  if [[ ! -f "$out/.git/config" || "$(git config --file "$out/.git/config" --get "$marker" || true)" != "true" ]]; then
    echo "refusing: $out is not empty and was not created by this script" >&2
    exit 1
  fi
else
  mkdir -p "$out"
  git init -q -b main "$out"
  git -C "$out" config "$marker" true
fi

# Keep the fixture bytes as they are on every host.
git -C "$out" config core.autocrlf false

for name in "${files[@]}"; do
  cp "$src/$name" "$out/$name"
done
git -C "$out" add -- "${files[@]}"

if git -C "$out" rev-parse -q --verify HEAD >/dev/null && git -C "$out" diff --cached --quiet; then
  state="unchanged"
else
  git -C "$out" -c user.name="mock-source" -c user.email="mock-source@example.invalid" \
    commit -q -m "Mock source for the local stack"
  state="committed"
fi
echo "mock source ready: $out ($state, $(git -C "$out" rev-parse --short HEAD))"
