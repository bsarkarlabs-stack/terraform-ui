#!/bin/sh
# Fixture for exit 6 (docs/VALIDATION_CONTRACT.md). Needs Docker and a prepared provider-mirror volume.
# Usage: sh validator/tests/fixture_dependency_missing.sh <validator-image> <prepared-mirror-volume>
#
# It never touches the given volume. It copies it into a throwaway volume, checks that the benign valid fixture passes
# there (positive control), then removes the linux_amd64 provider from the copy and expects:
#   - exit 6 (dependency missing, no init)
#   - out/dependency-missing.txt with the line "provider hashicorp/aws 5.100.0 linux_amd64"
#   - no terraform-init phase marker in the log
# The throwaway volume and the scratch folders are removed at the end.
set -eu
IMG=${1:?validator image}
SRCVOL=${2:?prepared mirror volume}
ROOT=$(cd "$(dirname "$0")/../.." && { pwd -W 2>/dev/null || pwd; })
FIX="$ROOT/tests/fixtures/hcl/valid-subnet"
TMPVOL="sbe-fixture-dep-$$"
WORK=$(mktemp -d); WORK=$(cd "$WORK" && { pwd -W 2>/dev/null || pwd; })
cleanup() { docker volume rm -f "$TMPVOL" >/dev/null 2>&1 || true; rm -rf "$WORK"; }
trap cleanup EXIT

run_validator() { # run_validator <volume> <out-dir> <log>
  set +e
  docker run --rm --network none --read-only --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges \
    --cpus 1 --memory 768m --pids-limit 256 --tmpfs /work:rw,size=32m,mode=1777 --tmpfs /tmp:rw,size=64m,mode=1777 \
    -e SBE_PROVIDER_SOURCE=mirror -e SBE_OUT=/out \
    -v "$FIX":/src:ro -v "$1":/mirror:ro -v "$2":/out "$IMG" > "$3" 2>&1
  rc=$?
  set -e
  return 0
}

mkdir -p "$WORK/out-control" "$WORK/out-missing"
# The fixture source is read from the repository; the validator needs only top-level *.tf files.
docker volume create "$TMPVOL" >/dev/null
docker run --rm --user root -v "$SRCVOL":/from:ro -v "$TMPVOL":/to --entrypoint sh "$IMG" -c 'cp -a /from/. /to/'

run_validator "$TMPVOL" "$WORK/out-control" "$WORK/control.log"
if [ "$rc" -eq 0 ] && grep -q 'RESULT: PASS' "$WORK/control.log"; then
  echo "PASS  control: the valid fixture passes on the copy (exit 0)"
else
  echo "FAIL  control: exit $rc: $(grep RESULT "$WORK/control.log" | head -n 1)"; exit 1
fi

docker run --rm --user root --entrypoint sh -v "$TMPVOL":/mirror "$IMG" \
  -c 'rm -f /mirror/registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64/terraform-provider-aws_v5.100.0_x5 /mirror/.archive/terraform-provider-aws_5.100.0_linux_amd64.zip'

run_validator "$TMPVOL" "$WORK/out-missing" "$WORK/missing.log"
fail=0
if [ "$rc" -eq 6 ]; then echo "PASS  exit 6 when the provider is not prepared"; else echo "FAIL  exit $rc, want 6"; fail=1; fi
if grep -qx 'provider hashicorp/aws 5.100.0 linux_amd64' "$WORK/out-missing/dependency-missing.txt" 2>/dev/null; then
  echo "PASS  out/dependency-missing.txt names the provider"
else
  echo "FAIL  dependency-missing.txt does not name the provider"; fail=1
fi
if grep -q '^== init:' "$WORK/missing.log"; then echo "FAIL  a terraform-init phase marker was written"; fail=1; else echo "PASS  no terraform-init phase marker"; fi
exit "$fail"
