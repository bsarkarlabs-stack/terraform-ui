#!/bin/sh
# Prepares the offline Terraform provider mirror in the provider-mirror volume (mounted at /mirror).
# Runs as a one-shot on every `docker compose up` (service provider-mirror-prep) and, with --force, from the
# provider-mirror-rebuild service. It is the only place that uses the network for providers. Customers run nothing.
#
# Layout in the volume:
#   registry.terraform.io/<ns>/<type>/<version>/<os_arch>/terraform-provider-<type>_v<version>_x5   unpacked binary
#       (unpacked, because terraform links a filesystem mirror entry instead of extracting it into the tmpfs /work)
#   .archive/terraform-provider-<type>_<version>_<os_arch>.zip   the verified release zip (checked by the validator)
#   approved-manifest.txt   copy of the approved manifest, written last; its presence marks a complete set
#
# It reads the checked-in approved manifest, downloads the approved providers with `terraform providers mirror`
# (which checks the registry signature), checks every zip against its approved sha256, unpacks them and publishes:
# everything is staged inside the volume, all entries are verified, then moved in, and approved-manifest.txt last.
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

# swap_in begin
# swap_in <new-dir> <target>: the new package directory is staged next to the old one (same volume, so mv is a rename).
# The old copy is moved aside, the new one is renamed into place, then the old copy is deleted. The old copy is never
# deleted before the new one is in place. If the rename fails, the old copy is restored and the function returns 1.
# The only window is between the two renames (no download, no unzip, no checksum work in it).
swap_in() {
  _old="$2.old"
  mkdir -p "$(dirname "$2")" || return 1
  rm -rf "$_old"
  if [ -e "$2" ]; then mv "$2" "$_old" || return 1; fi
  if mv "$1" "$2"; then rm -rf "$_old"; return 0; fi
  [ -e "$_old" ] && mv "$_old" "$2"
  return 1
}
# swap_in end

[ -s "$MAN" ] || die "approved manifest $MAN is missing"
[ -d "$OUT" ] && [ -w "$OUT" ] || die "mirror folder $OUT is not writable"
# A run killed before its cleanup (SIGKILL) leaves a staging folder behind. Nothing in it is published; remove it.
rm -rf "$OUT"/.stage.* 2>/dev/null || true

work=$(mktemp -d /tmp/prep.XXXXXX)
stage=
cleanup() { rm -rf "$work"; [ -z "$stage" ] || rm -rf "$stage"; }
trap cleanup EXIT

# Clean manifest: no comments or blank lines; exactly four fields; checksum, arch and source shapes checked.
clean="$work/manifest"
grep -Ev '^[[:space:]]*(#|$)' "$MAN" > "$clean" || die "approved manifest has no entries"
while read -r src ver arch sha extra; do
  [ -z "${extra:-}" ] && [ -n "${sha:-}" ] || die "bad manifest line: $src $ver $arch"
  printf '%s' "$sha" | grep -Eq '^[0-9a-f]{64}$' || die "bad sha256 for $src $ver $arch"
  printf '%s' "$arch" | grep -Eq '^linux_(amd64|arm64)$' || die "unsupported os_arch $arch for $src $ver"
  printf '%s' "$src" | grep -Eq '^[a-z0-9-]+/[a-z0-9-]+$' || die "bad provider source $src"
done < "$clean"

sha_of() { sha256sum "$1" | cut -d' ' -f1; }
ns_of() { printf '%s' "${1%/*}"; }
typ_of() { printf '%s' "${1#*/}"; }
# Zip as written by terraform providers mirror, relative to the staging folder.
zip_rel() { printf '%s/%s/%s/terraform-provider-%s_%s_%s.zip' "$HOST" "$(ns_of "$1")" "$(typ_of "$1")" "$(typ_of "$1")" "$2" "$3"; }
# Verified archive kept in the volume, outside the mirror tree.
archive_rel() { printf '.archive/terraform-provider-%s_%s_%s.zip' "$(typ_of "$1")" "$2" "$3"; }
# Unpacked binary, the path terraform's filesystem mirror reads.
bin_rel() { printf '%s/%s/%s/%s/%s/terraform-provider-%s_v%s_x5' "$HOST" "$(ns_of "$1")" "$(typ_of "$1")" "$2" "$3" "$(typ_of "$1")" "$2"; }

# Current means: the manifest copy is identical and every entry has its archive with the approved sha256 and its
# unpacked binary. Only then is the run a no-op.
current_set() {
  [ "$FORCE" -eq 0 ] || return 1
  cmp -s "$MAN" "$OUT/approved-manifest.txt" 2>/dev/null || return 1
  while read -r src ver arch sha extra; do
    a="$OUT/$(archive_rel "$src" "$ver" "$arch")"
    [ -f "$a" ] && [ "$(sha_of "$a")" = "$sha" ] || return 1
    [ -x "$OUT/$(bin_rel "$src" "$ver" "$arch")" ] || return 1
  done < "$clean"
  return 0
}
if current_set; then
  echo "provider mirror is current: no download needed"
  exit 0
fi

# Download each provider version that has a missing or invalid entry (or all of them with --force).
stage=$(mktemp -d "$OUT/.stage.XXXXXX")
awk '{print $1, $2}' "$clean" | sort -u > "$work/pairs"
while read -r src ver; do
  arches=$(awk -v s="$src" -v v="$ver" '$1==s && $2==v {print $3}' "$clean")
  need=$FORCE
  for arch in $arches; do
    sha=$(awk -v s="$src" -v v="$ver" -v a="$arch" '$1==s && $2==v && $3==a {print $4}' "$clean")
    a="$OUT/$(archive_rel "$src" "$ver" "$arch")"
    [ -f "$a" ] && [ "$(sha_of "$a")" = "$sha" ] && [ -x "$OUT/$(bin_rel "$src" "$ver" "$arch")" ] || need=1
  done
  [ "$need" -eq 1 ] || continue
  cfg="$work/cfg"
  rm -rf "$cfg"; mkdir -p "$cfg"
  printf 'terraform {\n  required_providers {\n    p = {\n      source  = "%s"\n      version = "= %s"\n    }\n  }\n}\n' \
    "$src" "$ver" > "$cfg/versions.tf"
  plat=
  for arch in $arches; do plat="$plat -platform=$arch"; done
  echo "downloading $src $ver ($(echo $arches))"
  # shellcheck disable=SC2086
  (cd "$cfg" && terraform providers mirror -no-color $plat "$stage") \
    || die "terraform providers mirror failed for $src $ver (is the network available?)"
done < "$work/pairs"

# Verify every manifest entry before anything is moved into the volume.
while read -r src ver arch sha extra; do
  z="$stage/$(zip_rel "$src" "$ver" "$arch")"
  if [ -f "$z" ]; then
    got=$(sha_of "$z")
    [ "$got" = "$sha" ] || die "PROVIDER_CHECKSUM_MISMATCH: $src $ver $arch sha256 $got differs from the approved value; nothing was published"
  else
    a="$OUT/$(archive_rel "$src" "$ver" "$arch")"
    [ -f "$a" ] && [ "$(sha_of "$a")" = "$sha" ] || die "$src $ver $arch is neither downloaded nor already valid"
  fi
done < "$clean"

# Unpack the verified zips inside the staging folder.
while read -r src ver arch sha extra; do
  z="$stage/$(zip_rel "$src" "$ver" "$arch")"
  [ -f "$z" ] || continue
  u="$stage/unpacked/$ver-$arch"
  rm -rf "$u"; mkdir -p "$u"
  unzip -q -o "$z" -d "$u" || die "cannot unpack $src $ver $arch"
  b="$u/terraform-provider-$(typ_of "$src")_v${ver}_x5"
  [ -f "$b" ] || die "unpacked binary missing for $src $ver $arch"
  chmod 0555 "$b"
done < "$clean"

# Publish: move the unpacked binaries and archives in, then the manifest copy that marks the set complete.
while read -r src ver arch sha extra; do
  z="$stage/$(zip_rel "$src" "$ver" "$arch")"
  [ -f "$z" ] || continue
  u="$stage/unpacked/$ver-$arch"
  dest="$OUT/$(bin_rel "$src" "$ver" "$arch")"
  # A packed zip inside the mirror tree would be a second copy of the same package; remove any left by older runs.
  rm -f "$OUT/$(zip_rel "$src" "$ver" "$arch")"
  # The whole unpacked package goes in, not just the binary: terraform's lock check hashes every file of the package.
  mkdir -p "$(dirname "$(dirname "$dest")")"
  swap_in "$u" "$(dirname "$dest")" || die "could not publish $src $ver $arch; the previous copy was restored"
  mkdir -p "$OUT/.archive"
  mv -f "$z" "$OUT/$(archive_rel "$src" "$ver" "$arch")"
done < "$clean"
cp "$MAN" "$OUT/.approved-manifest.tmp"
mv -f "$OUT/.approved-manifest.tmp" "$OUT/approved-manifest.txt"
echo "provider mirror prepared: $OUT"
