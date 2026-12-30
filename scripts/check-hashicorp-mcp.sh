#!/usr/bin/env bash
# Offline health check for the optional (D-010) official HashiCorp Terraform MCP config (Stage E.21).
# Reads files only. No docker, no image pull, no network call. Prints check names and results, never values.
#
# Usage: bash scripts/check-hashicorp-mcp.sh
# Optional: PYTHON=/path/to/python with PyYAML installed (defaults to the api venv, then python3/python).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
COMPOSE="$ROOT/docker-compose.hashicorp-mcp.yml"
DOC="$ROOT/docs/design/hashicorp-terraform-mcp.md"

fail() {
  echo "check-hashicorp-mcp: FAIL: $*" >&2
  exit 1
}

[ -f "$COMPOSE" ] || fail "compose file missing: docker-compose.hashicorp-mcp.yml"
[ -f "$DOC" ] || fail "design doc missing: docs/design/hashicorp-terraform-mcp.md"

# Pick a Python that has PyYAML. The worktree may have no api venv, so the main checkout is also tried.
MAIN_ROOT="$ROOT"
COMMON_DIR="$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [ -n "$COMMON_DIR" ]; then
  MAIN_ROOT="$(dirname "$COMMON_DIR")"
fi

PY=""
for candidate in \
  "${PYTHON:-}" \
  "$ROOT/api/.venv/Scripts/python.exe" \
  "$ROOT/api/.venv/bin/python" \
  "$MAIN_ROOT/api/.venv/Scripts/python.exe" \
  "$MAIN_ROOT/api/.venv/bin/python" \
  python3 \
  python; do
  if [ -n "$candidate" ] && command -v "$candidate" >/dev/null 2>&1 \
    && "$candidate" -c "import yaml" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || fail "no Python with PyYAML found (set PYTHON=... or create api/.venv)"

"$PY" - "$COMPOSE" "$DOC" <<'PY'
import re
import sys

import yaml

compose_path, doc_path = sys.argv[1], sys.argv[2]
failures = []
warnings = []


def check(name, ok, detail=""):
    status = "OK" if ok else "FAIL"
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        failures.append(name)


# 1. Compose file parses and has the expected service.
try:
    with open(compose_path, encoding="utf-8") as fh:
        compose = yaml.safe_load(fh)
    parsed = isinstance(compose, dict)
except yaml.YAMLError as exc:
    parsed = False
    compose = {}
    print(f"  [FAIL] compose parses - {type(exc).__name__}")
check("compose file parses as YAML", parsed)
services = (compose or {}).get("services") or {}
service = services.get("terraform-mcp")
check("service terraform-mcp present", isinstance(service, dict))
service = service if isinstance(service, dict) else {}

# 2. Image is pinned: a digest or the explicit placeholder, never latest or untagged.
image = str(service.get("image", ""))
pinned = re.fullmatch(r"hashicorp/terraform-mcp-server@sha256:[0-9a-f]{64}", image) is not None
placeholder = image.startswith("hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-")
check("image is not latest and not untagged", image != "" and ":latest" not in image and "@sha256:" in image)
if placeholder:
    warnings.append("image digest is still a placeholder: pin it during Stage E setup")
elif not pinned:
    check("image digest is a 64-hex sha256", False)

# 3. Toolsets: registry only.
command = service.get("command") or []
command = [str(part) for part in command] if isinstance(command, list) else [str(command)]
toolsets = []
for index, part in enumerate(command):
    if part == "--toolsets" and index + 1 < len(command):
        toolsets = command[index + 1].split(",")
    elif part.startswith("--toolsets="):
        toolsets = part.split("=", 1)[1].split(",")
check("toolsets is registry only", toolsets == ["registry"], f"toolsets={','.join(toolsets) or 'none'}")
forbidden = {"terraform", "registry-private"}
check("no terraform or registry-private toolset", not (forbidden & set(toolsets)))

# 4. HCP Terraform operations disabled: no TFE_* variable, ENABLE_TF_OPERATIONS not true.
environment = service.get("environment") or {}
if isinstance(environment, list):
    env_names = [str(item).split("=", 1)[0] for item in environment]
    env_values = {str(item).split("=", 1)[0]: str(item).split("=", 1)[1] if "=" in str(item) else "" for item in environment}
else:
    env_names = [str(key) for key in environment]
    env_values = {str(key): str(value) for key, value in environment.items()}
check("no TFE_* variable passed", not any(name.startswith("TFE_") for name in env_names))
enable_value = env_values.get("ENABLE_TF_OPERATIONS", "")
check("ENABLE_TF_OPERATIONS not enabled", enable_value.strip().lower() not in {"1", "true", "yes", "on"})

# 5. Required environment variable names are documented.
with open(doc_path, encoding="utf-8") as fh:
    doc = fh.read()
for name in ("SBE_MCP_TOKEN", "TFE_TOKEN", "ENABLE_TF_OPERATIONS"):
    check(f"documented env name {name}", name in doc)
check("doc states HCP Terraform operations are disabled", "HCP Terraform operations stay disabled" in doc
      or "HCP Terraform operations disabled" in doc)

for note in warnings:
    print(f"  [WARN] {note}")
if failures:
    print(f"check-hashicorp-mcp: FAIL ({len(failures)} check(s))")
    sys.exit(1)
print("check-hashicorp-mcp: OK")
PY
