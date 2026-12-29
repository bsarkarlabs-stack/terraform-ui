#!/usr/bin/env bash
# Build the compact AWS provider schema snapshot for the dynamic catalog (docs/design/dynamic-catalog.md).
#
# Uses only public provider metadata: `terraform init` downloads the provider, and
# `terraform providers schema -json` reads it. No AWS credentials and no AWS account are used.
# Output: api/app/registry/provider_schema/aws-<version>.json (committed; reviewed when it changes).
#
# Override the pin with AWS_PROVIDER_CONSTRAINT (default "~> 5.0", the same pin as the subnet fixture).
set -euo pipefail

# Set PATH here, not in the caller: Windows PATH entries break `export` when run through wsl.exe.
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
constraint="${AWS_PROVIDER_CONSTRAINT:-~> 5.0}"

# The constraint is written into HCL below, so accept only plain version constraints such as "~> 5.0" or ">= 5.0, < 6.0".
constraint_re='^[~><=! ]*[0-9][0-9.]*( *, *[~><=! ]*[0-9][0-9.]*)*$'
[[ "$constraint" =~ $constraint_re ]] || { echo "AWS_PROVIDER_CONSTRAINT is not a plain version constraint: $constraint" >&2; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

cat > "$work/versions.tf" <<EOF
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "$constraint"
    }
  }
}
EOF

(
  cd "$work"
  terraform init -input=false -no-color >/dev/null
  terraform providers schema -json > "$work/schema.json"
)

version="$(sed -n 's/^ *version *= *"\(.*\)"/\1/p' "$work/.terraform.lock.hcl" | head -1)"
[[ -n "$version" ]] || { echo "could not read the provider version from the lock file" >&2; exit 1; }

# The snapshot must match the pinned catalog version, so fail before writing anything if they differ.
expected="$(sed -n 's/^PROVIDER_VERSION *= *"\(.*\)".*/\1/p' "$root/api/app/registry/catalog_policy.py" | head -1)"
[[ -n "$expected" ]] || { echo "could not read PROVIDER_VERSION from api/app/registry/catalog_policy.py" >&2; exit 1; }
[[ "$version" == "$expected" ]] || { echo "provider version $version does not match PROVIDER_VERSION $expected in catalog_policy.py" >&2; exit 1; }

out="$root/api/app/registry/provider_schema/aws-$version.json"
mkdir -p "$(dirname "$out")"
python3 "$root/api/scripts/compact_provider_schema.py" "$work/schema.json" "$out" "$version"
echo "snapshot written: $out"
