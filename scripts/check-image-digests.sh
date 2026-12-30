#!/usr/bin/env bash
# T-SI-16: every base image reference must be pinned by an immutable digest.
# Checks each Dockerfile FROM line and each compose `image:` line in the repository. A reference passes only when it
# contains @sha256:<64 hex>. A FROM that names an earlier build stage (e.g. `FROM deps AS build`) is not an image
# reference and is skipped. `FROM scratch` is skipped.
# No network calls, no Docker daemon needed. Safe to run locally and in CI.
#
# Usage: bash scripts/check-image-digests.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DIGEST_RE='@sha256:[a-f0-9]{64}$'
failures=0
checked=0

check_ref() {
  local file="$1" line="$2" ref="$3"
  checked=$((checked + 1))
  # D-010: the optional, off-by-default HashiCorp MCP keeps an explicit placeholder that Docker cannot pull.
  if [[ "$file" == "docker-compose.hashicorp-mcp.yml" &&
    "$ref" == "hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP" ]]; then
    echo "WARN: $file:$line digest not pinned yet (optional service)"
    return
  fi
  if [[ ! "$ref" =~ $DIGEST_RE ]]; then
    echo "FAIL: $file:$line has no digest: $ref"
    failures=$((failures + 1))
  fi
}

# Files tracked by git (keeps node_modules, .venv and untracked files out of the scan).
mapfile -t dockerfiles < <(git ls-files | grep -E '(^|/)Dockerfile(\.[^/]*)?$' || true)
mapfile -t composefiles < <(git ls-files | grep -E '(^|/)docker-compose[^/]*\.ya?ml$' || true)

for f in "${dockerfiles[@]}"; do
  [[ -n "$f" ]] || continue
  stages=" "
  lineno=0
  while IFS= read -r line || [[ -n "$line" ]]; do
    lineno=$((lineno + 1))
    line="${line%$'\r'}" # tolerate CRLF checkouts
    # Ignore comments.
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^[[:space:]]*[Ff][Rr][Oo][Mm][[:space:]]+(.*)$ ]]; then
      rest="${BASH_REMATCH[1]}"
      # Drop --flag=value options (e.g. --platform=...).
      while [[ "$rest" =~ ^--[^[:space:]]+[[:space:]]+(.*)$ ]]; do rest="${BASH_REMATCH[1]}"; done
      ref="$(awk '{print $1}' <<<"$rest")"
      alias="$(awk 'tolower($0) ~ / as /{print $NF}' <<<"$rest")"
      if [[ "$ref" == "scratch" || "$stages" == *" ${ref} "* ]]; then
        : # not an image reference
      else
        check_ref "$f" "$lineno" "$ref"
      fi
      if [[ -n "$alias" ]]; then stages="$stages$alias "; fi
    fi
  done < "$f"
done

for f in "${composefiles[@]}"; do
  [[ -n "$f" ]] || continue
  lineno=0
  while IFS= read -r line || [[ -n "$line" ]]; do
    lineno=$((lineno + 1))
    if [[ "$line" =~ ^[[:space:]]*image:[[:space:]]*(.+)$ ]]; then
      ref="${BASH_REMATCH[1]}"
      ref="${ref%%#*}"                       # strip trailing comment
      ref="$(echo "$ref" | sed -e 's/[[:space:]]*$//' -e 's/^["'\'']//' -e 's/["'\'']$//')"
      check_ref "$f" "$lineno" "$ref"
    fi
  done < "$f"
done

if (( checked == 0 )); then
  echo "check-image-digests: FAIL (no image references found; the check would pass vacuously)"
  exit 1
fi

if (( failures > 0 )); then
  echo "check-image-digests: FAIL ($failures of $checked image references without a digest)"
  exit 1
fi

echo "check-image-digests: OK ($checked image references pinned by digest)"
