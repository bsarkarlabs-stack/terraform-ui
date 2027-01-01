#!/bin/sh
# Offline check of one HCL directory mounted read-only at /src. Nothing is ever skipped.
# Exit: 0 pass, 1 findings, 3 infrastructure (tool, mirror, lock or dependency missing or wrong, unavailable remote
# module, or a provider/version not on the approved list), 4 unsafe sandbox, 5 source rejected.
set -u
die() { code=$1; shift; echo "RESULT: FAIL($code) $*"; exit "$code"; }

SRC=${SBE_SRC:-/src}
# Provider source. "baked" (default, transition): the AWS copy in the image, used with -plugin-dir.
# "mirror": the approved provider-mirror volume at /mirror, written by sbe-prep-mirror; no network fallback.
PROVIDER_SOURCE=${SBE_PROVIDER_SOURCE:-baked}
VOL=/mirror
MIRROR=/opt/mirror
LOCK=/opt/validator/terraform.lock.hcl
PROVIDER="$MIRROR/registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64/terraform-provider-aws_v5.100.0_x5"
RULESET=/opt/tflint-plugins/tflint-ruleset-aws
T=${CHECK_TIMEOUT:-120}
# After SIGTERM, wait this many seconds, then SIGKILL. Terraform handles TERM and can still exit 0 or 1.
K=${CHECK_KILL_AFTER:-5}

# Run a step with a hard CHECK_TIMEOUT. BusyBox timeout returns the tool status after TERM, so a late
# validate can still be 0 and a late init can still be 1. A step that overruns the limit is killed and
# reported as 124 or more, never as the tool's own exit.
limit() {
  rm -f /tmp/sbe-done /tmp/sbe-timedout
  setsid sh -c '"$@"; st=$?; : > /tmp/sbe-done; exit $st' sbe-limit "$@" &
  pid=$!
  n=0
  while [ ! -f /tmp/sbe-done ]; do
    if [ "$n" -ge "$T" ]; then
      : > /tmp/sbe-timedout
      kill -s TERM -- "-$pid" 2>/dev/null || kill -s TERM "$pid" 2>/dev/null
      k=0
      while [ ! -f /tmp/sbe-done ] && [ "$k" -lt "$K" ]; do
        sleep 1
        k=$((k + 1))
      done
      kill -s KILL -- "-$pid" 2>/dev/null || kill -s KILL "$pid" 2>/dev/null
      break
    fi
    sleep 1
    n=$((n + 1))
  done
  wait "$pid" 2>/dev/null
  rc=$?
  rm -f /tmp/sbe-done
  if [ -f /tmp/sbe-timedout ]; then
    rm -f /tmp/sbe-timedout
    [ "$rc" -ge 124 ] || rc=124
  fi
  return "$rc"
}

# 0. Too few pids makes the Go tools crash with exit 1 or 2, which would read as findings. Refuse first.
# (read is a builtin, so this works even when nothing can fork.)
pids=max
[ ! -r /sys/fs/cgroup/pids.max ] || read -r pids < /sys/fs/cgroup/pids.max
[ "$pids" = max ] || [ "$pids" -ge 64 ] || die 4 "pids limit $pids is below 64"

# 1. Tools, mirror entry and lock file
for tool in terraform tflint trivy timeout; do
  command -v "$tool" >/dev/null 2>&1 || die 3 "missing tool: $tool"
done
[ -x "$RULESET" ] || die 3 "missing tflint AWS ruleset"
[ -s "$LOCK" ] || die 3 "missing lock file"
[ -f /opt/validator/empty.conf ] || die 3 "missing tflint config"
case "$(uname -m)" in
  x86_64) ARCH=linux_amd64 ;;
  aarch64) ARCH=linux_arm64 ;;
  *) die 3 "unsupported validator architecture $(uname -m)" ;;
esac
# The platform's approved pins: one "<source> <version>" per provider block of the lock file.
LOCKED=$(awk -F'"' '/^provider "registry.terraform.io\//{src=$2; sub(/^registry.terraform.io\//, "", src)} /^[[:space:]]*version[[:space:]]*=/{print src, $2}' "$LOCK")
[ -n "$LOCKED" ] || die 3 "lock file pins no provider"

# Exit 6 (contract: docs/VALIDATION_CONTRACT.md). A required provider or module is not in the prepared offline set.
# Missing dependencies are collected, and exit 6 is taken after the source and policy checks, so a rejected source
# (exit 5) still wins. Nothing is initialised in that case, and no terraform-init marker is written. One line per
# dependency goes to $SBE_OUT/dependency-missing.txt: "provider <ns/name> <version> <os_arch>" or "module <source>".
MISSING=/tmp/sbe-missing
MISSING_MSG=
: > "$MISSING"
missing() { printf '%s\n' "$1" >> "$MISSING"; MISSING_MSG=${MISSING_MSG:-$2}; }
finish_missing() {
  [ -s "$MISSING" ] || return 0
  if [ -n "${SBE_OUT:-}" ] && [ -d "$SBE_OUT" ]; then cp "$MISSING" "$SBE_OUT/dependency-missing.txt" || true; fi
  echo "RESULT: FAIL(6) $MISSING_MSG"
  echo "dependencies missing: $(wc -l < "$MISSING" | tr -d ' ')"
  cat "$MISSING"
  exit 6
}

case "$PROVIDER_SOURCE" in
  baked)
    [ -x "$PROVIDER" ] || die 3 "missing mirror entry: hashicorp/aws 5.100.0 linux_amd64" ;;
  mirror)
    MANIFEST="$VOL/approved-manifest.txt"
    printf '%s\n' "$LOCKED" > /tmp/sbe-locked
    if [ ! -s "$MANIFEST" ]; then
      # No manifest copy means no complete set. Provider files without it are a partial publish, reported separately.
      reason="PROVIDER_NOT_PREPARED: the approved provider mirror is not prepared yet; it is prepared automatically on compose up"
      [ -d "$VOL/registry.terraform.io" ] \
        && reason="MIRROR_INCOMPLETE: provider files exist but the approved set is not marked complete; it is prepared again on compose up"
      while read -r src ver; do missing "provider $src $ver $ARCH" "$reason"; done < /tmp/sbe-locked
    else
      while read -r src ver; do
        ns=${src%/*}; typ=${src#*/}
        entry=$(awk -v s="$src" -v v="$ver" -v a="$ARCH" '$0 !~ /^[[:space:]]*#/ && $1==s && $2==v && $3==a {print $4}' "$MANIFEST")
        if [ -z "$entry" ]; then
          # Approved for other arches only: this arch is not prepared (arm64 is deferred). The arch is named in the marker.
          if awk -v s="$src" -v v="$ver" '$0 !~ /^[[:space:]]*#/ && $1==s && $2==v {f=1} END {exit !f}' "$MANIFEST"; then
            missing "provider $src $ver $ARCH" "PROVIDER_NOT_PREPARED: $src $ver is not prepared for $ARCH"
            continue
          fi
          # A policy refusal (exit 5): the platform does not approve this provider or version.
          awk -v s="$src" '$0 !~ /^[[:space:]]*#/ && $1==s {f=1} END {exit !f}' "$MANIFEST" \
            && die 5 "PROVIDER_VERSION_NOT_APPROVED: $src $ver is not an approved version"
          die 5 "PROVIDER_NOT_APPROVED: $src is not in the approved provider manifest"
        fi
        bin="$VOL/registry.terraform.io/$ns/$typ/$ver/$ARCH/terraform-provider-${typ}_v${ver}_x5"
        zip="$VOL/.archive/terraform-provider-${typ}_${ver}_${ARCH}.zip"
        if [ ! -x "$bin" ] || [ ! -f "$zip" ]; then
          missing "provider $src $ver $ARCH" "PROVIDER_NOT_PREPARED: a required provider is not in the prepared set"
          continue
        fi
        # A package that does not match its approved checksum is a mirror integrity failure (exit 3), never used.
        [ "$(sha256sum "$zip" | cut -d' ' -f1)" = "$entry" ] \
          || die 3 "PROVIDER_CHECKSUM_MISMATCH: $src $ver $ARCH does not match its approved sha256; the mirror is not used"
      done < /tmp/sbe-locked
    fi ;;
  *) die 3 "unknown SBE_PROVIDER_SOURCE: $PROVIDER_SOURCE" ;;
esac

# 2. Sandbox assertions
[ "$(id -u)" != 0 ] || die 4 "running as root"
[ "$(ls /sys/class/net | grep -vx lo | while read -r i; do [ "$(cat /sys/class/net/$i/operstate 2>/dev/null)" = down ] || echo "$i"; done)" = "" ] || die 4 "network interface is up"
[ "$(tail -n +2 /proc/net/route | wc -l)" -eq 0 ] || die 4 "network route present"
[ ! -e /var/run/docker.sock ] || die 4 "docker socket mounted"
if env | grep -Eq '^(AWS_|TF_VAR_|TF_CLI|TF_TOKEN_|GITHUB_TOKEN|GH_TOKEN)'; then die 4 "credential or override variable in environment"; fi
[ -d "$SRC" ] || die 5 "/src is not mounted"
if ( : > "$SRC/.rw-probe" ) 2>/dev/null; then rm -f "$SRC/.rw-probe"; die 4 "/src is writable"; fi

# 3. Pre-init source checks; only top-level *.tf files are copied
[ -z "$(find "$SRC" -type l)" ] || die 5 "symlink in source"
[ -z "$(find "$SRC" -mindepth 1 -type d)" ] || die 5 "subdirectory in source (no local modules are approved)"
[ -z "$(find "$SRC" ! -type f ! -type d)" ] || die 5 "special file in source"
[ -z "$(find "$SRC" -name '*.tf.json')" ] || die 5 "*.tf.json is not allowed"
[ -z "$(find "$SRC" -type f -size +256k)" ] || die 5 "file larger than 256k"
[ "$(find "$SRC" -type f | wc -l)" -le 50 ] || die 5 "more than 50 files"
mkdir -p /work/src || die 4 "/work is not writable"
cp "$SRC"/*.tf /work/src/ 2>/dev/null || die 5 "no *.tf files"
cd /work/src || die 4 "cannot enter workspace"
deny() { if grep -Eiq -- "$1" ./*.tf; then die 5 "$2"; fi; }
# A module with a remote or private source is an unavailable dependency (exit 6, "module <source>"): never fetched.
awk '/^[[:space:]]*module[[:space:]]/{m=1} /^}/{m=0} m && /^[[:space:]]*source[[:space:]]*=/{print}' ./*.tf \
  | grep -Ev '"\.\.?/' | sed 's/.*source[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/' > /tmp/sbe-modules || true
while read -r msrc; do
  missing "module $msrc" "MODULE_REMOTE_UNAVAILABLE: a module with a remote or private source cannot be fetched offline; modules are report-only in this build"
done < /tmp/sbe-modules
# Remote modules were already collected as missing (exit 6 below). A local module block is a policy refusal (exit 5).
[ -s /tmp/sbe-modules ] || deny '^[[:space:]]*module([[:space:]]|"|$)' "module block (no modules are approved)"
# Every provider the configuration names must be on the locked, approved list (policy, exit 5). Nothing is fetched.
# (Not "grep -f": busybox grep with an empty pattern file drops every line, which hid unapproved providers.)
for s in $(grep -hoE 'source[[:space:]]*=[[:space:]]*"[^"]+"' ./*.tf | sed 's/.*"\([^"]*\)"$/\1/' | sort -u); do
  if [ -s /tmp/sbe-modules ] && grep -qxF -- "$s" /tmp/sbe-modules; then continue; fi
  printf '%s\n' "$LOCKED" | awk -v s="$s" '$1==s {f=1} END {exit !f}' \
    || die 5 "PROVIDER_NOT_APPROVED: provider $s is not on the approved provider list"
done
deny '(^|[[:space:]{])provisioner([[:space:]]|"|$)' "provisioner block"
deny '(^|[[:space:]])data[[:space:]]+"(external|http)"' "external/http data source"
deny '(trivy|tfsec):ignore|tflint-ignore' "inline scanner suppression"
deny '/\*' "block comment (could hide a denied construct)"

# 4. Checks: all run, any non-zero result fails
failed=0
run() {
  name=$1; shift
  limit "$@" > /tmp/out 2>&1
  rc=$?
  echo "== $name: exit $rc"
  # The output is cut and may not end in a newline, which would glue the next "== name: exit" header onto it and
  # hide that phase. Always end the line. Output lines that look like a header are indented.
  head -c 6000 /tmp/out | sed 's/^==/ ==/'
  echo
  [ "$rc" -eq 0 ] || failed=1
  return "$rc"
}
# Source and policy checks have passed. A missing dependency is exit 6 before any phase runs, so no marker is written.
finish_missing
terraform version | head -n 1
tflint --version 2>/dev/null | head -n 1
trivy --version 2>/dev/null | head -n 1

run fmt terraform fmt -check -no-color -diff
run tflint tflint --config=/opt/validator/empty.conf --enable-plugin=aws --no-color
run trivy trivy config --quiet --cache-dir /tmp/trivy --config /opt/validator/empty.conf \
  --ignorefile /opt/validator/empty.conf --skip-check-update --skip-version-check --disable-telemetry \
  --exit-code 1 .
cp "$LOCK" .terraform.lock.hcl && chmod 600 .terraform.lock.hcl
if [ "$PROVIDER_SOURCE" = mirror ]; then
  # Filesystem mirror only; the direct (network) installer is excluded, so init cannot fetch anything.
  cfg=/tmp/sbe-terraformrc
  printf 'provider_installation {\n  filesystem_mirror {\n    path    = "%s"\n    include = ["registry.terraform.io/*/*"]\n  }\n  direct {\n    exclude = ["registry.terraform.io/*/*"]\n  }\n}\n' "$VOL" > "$cfg"
  export TF_CLI_CONFIG_FILE="$cfg"
  INIT_SOURCE=
else
  INIT_SOURCE="-plugin-dir=$MIRROR"
fi
if run init terraform init -backend=false -input=false -no-color -lockfile=readonly $INIT_SOURCE; then
  run validate terraform validate -no-color
else
  # A constraint in the configuration that the approved pinned version does not satisfy is a policy status.
  if grep -Eq 'configured version constraint|Incompatible provider version|no available releases match' /tmp/out; then
    die 5 "PROVIDER_VERSION_NOT_APPROVED: the configuration's version constraint is not satisfied by the approved pinned version"
  fi
  # All five phases are always reported; a phase that did not run is a failure.
  echo "== validate: exit 1"
  echo "validate did not run because init failed"
fi

[ "$failed" -eq 0 ] || die 1 "findings above"
echo "RESULT: PASS"
