#!/bin/sh
# Offline check of one HCL directory mounted read-only at /src. Nothing is ever skipped.
# Exit: 0 pass, 1 findings, 3 tool/mirror/lock missing or wrong, 4 unsafe sandbox, 5 source rejected.
set -u
die() { code=$1; shift; echo "RESULT: FAIL($code) $*"; exit "$code"; }

SRC=${SBE_SRC:-/src}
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
[ -x "$PROVIDER" ] || die 3 "missing mirror entry: hashicorp/aws 5.100.0 linux_amd64"
[ -x "$RULESET" ] || die 3 "missing tflint AWS ruleset"
[ -s "$LOCK" ] || die 3 "missing lock file"
[ -f /opt/validator/empty.conf ] || die 3 "missing tflint config"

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
deny '^[[:space:]]*module([[:space:]]|"|$)' "module block (no modules are approved)"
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
terraform version | head -n 1
tflint --version 2>/dev/null | head -n 1
trivy --version 2>/dev/null | head -n 1

run fmt terraform fmt -check -no-color -diff
run tflint tflint --config=/opt/validator/empty.conf --enable-plugin=aws --no-color
run trivy trivy config --quiet --cache-dir /tmp/trivy --config /opt/validator/empty.conf \
  --ignorefile /opt/validator/empty.conf --skip-check-update --skip-version-check --disable-telemetry \
  --exit-code 1 .
cp "$LOCK" .terraform.lock.hcl && chmod 600 .terraform.lock.hcl
if run init terraform init -backend=false -input=false -no-color -lockfile=readonly -plugin-dir="$MIRROR"; then
  run validate terraform validate -no-color
else
  # All five phases are always reported; a phase that did not run is a failure.
  echo "== validate: exit 1"
  echo "validate did not run because init failed"
fi

[ "$failed" -eq 0 ] || die 1 "findings above"
echo "RESULT: PASS"
