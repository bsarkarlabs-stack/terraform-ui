#!/bin/sh
# Prepares the offline Terraform provider mirror in the provider-mirror volume (mounted at /mirror).
# Runs as a one-shot on every `docker compose up` (service provider-mirror-prep) and, with --force, from the
# provider-mirror-rebuild service. It is the only place that uses the network for providers. Customers run nothing.
#
# It reads the checked-in approved manifest, downloads the approved providers with `terraform providers mirror`
# (which checks the registry signature), checks every zip against its approved sha256, and publishes atomically:
# stage inside the volume, verify everything, move the zips in, write approved-manifest.txt last.
# Entries that are already present and valid are skipped, so a repeat run needs no network.
# It never reads or writes customer source or lock files. Exit 0: current or prepared. Exit 1: refused, nothing new
# published; the previously published set stays in place.
set -eu
MAN=${SBE_PROVIDER_MANIFEST:-/opt/validator/provider-manifest.txt}
OUT=${SBE_MIRROR:-/mirror}
HOST=registry.terraform.io
FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1

die() { echo "PREP FAILED: $*" >&2; exit 1; }

[ -s "$MAN" ] || die "approved manifest $MAN is missing"
[ -d "$OUT" ] && [ -w "$OUT" ] || die "mirror folder $OUT is not writable"

work=$(mktemp -d /tmp/prep.XXXXXX)
stage=
cleanup() { rm -rf "$work"; [ -z "$stage" ] || rm -rf "$stage"; }
trap cleanup EXIT

# Clean manifest: no comments or blank lines; exactly four fields; checksum and arch shapes checked.
clean="$work/manifest"
grep -Ev '^[[:space:]]*(#|$)' "$MAN" > "$clean" || die "approved manifest has no entries"
while read -r src ver arch sha extra; do
  [ -z "${extra:-}" ] && [ -n "${sha:-}" ] || die "bad manifest line: $src $ver $arch"
  printf '%s' "$sha" | grep -Eq '^[0-9a-f]{64}$' || die "bad sha256 for $src $ver $arch"
  printf '%s' "$arch" | grep -Eq '^linux_(amd64|arm64)$' || die "unsupported os_arch $arch for $src $ver"
  printf '%s' "$src" | grep -Eq '^[a-z0-9-]+/[a-z0-9-]+$' || die "bad provider source $src"
done < "$clean"

# Paths inside the mirror: registry.terraform.io/<ns>/<type>/terraform-provider-<type>_<ver>_<arch>.zip
zip_rel() { # zip_rel <src> <ver> <arch>
  ns=${1%/*}; typ=${1#*/}
  printf '%s/%s/%s/terraform-provider-%s_%s_%s.zip' "$HOST" "$ns" "$typ" "$typ" "$2" "$3"
}
sha_of() { sha256sum "$1" | cut -d' ' -f1; }

# Current means: the approved manifest copy is identical and every zip is present with its approved sha256.
current_set() {
  [ "$FORCE" -eq 0 ] || return 1
  cmp -s "$MAN" "$OUT/approved-manifest.txt" 2>/dev/null || return 1
  while read -r src ver arch sha extra; do
    f="$OUT/$(zip_rel "$src" "$ver" "$arch")"
    [ -f "$f" ] && [ "$(sha_of "$f")" = "$sha" ] || return 1
  done < "$clean"
  return 0
}
if current_set; then
  echo "provider mirror is current: no download needed"
  exit 0
fi

# Download each provider version that has a missing or invalid zip (or all of them with --force).
stage=$(mktemp -d "$OUT/.stage.XXXXXX")
awk '{print $1, $2}' "$clean" | sort -u > "$work/pairs"
while read -r src ver; do
  arches=$(awk -v s="$src" -v v="$ver" '$1==s && $2==v {print $3}' "$clean")
  need=$FORCE
  for arch in $arches; do
    sha=$(awk -v s="$src" -v v="$ver" -v a="$arch" '$1==s && $2==v && $3==a {print $4}' "$clean")
    f="$OUT/$(zip_rel "$src" "$ver" "$arch")"
    [ -f "$f" ] && [ "$(sha_of "$f")" = "$sha" ] || need=1
  done
  [ "$need" -eq 1 ] || continue
  cfg="$work/cfg"
  rm -rf "$cfg"; mkdir -p "$cfg"
  printf 'terraform {\n  required_providers {\n    p = {\n      source  = "%s"\n      version = "= %s"\n    }\n  }\n}\n' \
    "$src" "$ver" > "$cfg/versions.tf"
  plat=
  for arch in $arches; do plat="$plat -platform=$arch"; done
  echo "downloading $src $ver ($arches)"
  # shellcheck disable=SC2086
  (cd "$cfg" && terraform providers mirror -no-color $plat "$stage") \
    || die "terraform providers mirror failed for $src $ver (is the network available?)"
done < "$work/pairs"

# Verify every manifest entry before anything is moved into the volume.
while read -r src ver arch sha extra; do
  rel=$(zip_rel "$src" "$ver" "$arch")
  if [ -f "$stage/$rel" ]; then f="$stage/$rel"; else f="$OUT/$rel"; fi
  [ -f "$f" ] || die "$src $ver $arch is missing after download"
  got=$(sha_of "$f")
  [ "$got" = "$sha" ] || die "PROVIDER_CHECKSUM_MISMATCH: $src $ver $arch sha256 $got differs from the approved value; nothing was published"
done < "$clean"

# Publish: move the verified zips in, then the manifest copy that the validator checks against.
while read -r src ver arch sha extra; do
  rel=$(zip_rel "$src" "$ver" "$arch")
  [ -f "$stage/$rel" ] || continue
  mkdir -p "$OUT/$(dirname "$rel")"
  mv -f "$stage/$rel" "$OUT/$rel"
done < "$clean"
cp "$MAN" "$OUT/.approved-manifest.tmp"
mv -f "$OUT/.approved-manifest.tmp" "$OUT/approved-manifest.txt"
echo "provider mirror prepared: $OUT"
