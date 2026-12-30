#!/usr/bin/env bash
# Negative and positive tests of the worker, using the existing fixtures only. Usage: bash validator/test_worker.sh
# SBE_IMAGE selects the image. Containers are named sbe-aarav-omkar-* and only those are stopped.
set -u
cd "$(dirname "$0")/.." || exit 2
export MSYS_NO_PATHCONV=1
IMG=${SBE_IMAGE:-sbe-aarav-validator:local}
TMP=$(mktemp -d)
HOST=$(cd "$TMP" && { pwd -W 2>/dev/null || pwd; })
NAME="sbe-aarav-omkar-w$$"
trap 'docker rm -f "$NAME" >/dev/null 2>&1; rm -rf "$TMP"' EXIT
FLAGS=(--network none --read-only --init --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges
  --cpus 1 --memory 768m --memory-swap 768m --tmpfs /work:rw,size=32m,mode=1777 --tmpfs /tmp:rw,size=64m,mode=1777)
pass=0
fail=0
ok() { if eval "$2"; then pass=$((pass + 1)); echo "ok   $1"; else fail=$((fail + 1)); echo "FAIL $1"; fi; }

job() { # job <dir> <id> <fixture>
  mkdir -p "$TMP/$1/$2/out" "$TMP/$1/$2/candidate"
  cp "tests/fixtures/hcl/$3/main.tf" "$TMP/$1/$2/candidate/"
  chmod -R a+rwX "$TMP/$1"
}
once() { # once <dir> <pids> [docker args]
  local dir=$1 pids=$2
  shift 2
  timeout 600 docker run --name "$NAME" --rm --pull never "${FLAGS[@]}" --pids-limit "$pids" -e SBE_ONCE=1 "$@" \
    -v "$HOST/$dir:/jobs" --entrypoint /usr/local/bin/sbe-worker "$IMG"
}
has() { grep -q -- "$2" "$TMP/$1" 2>/dev/null; }

job good req-good valid-subnet
job good req-bad bad-subnet
once good 256
ok "valid fixture: candidate exit 0" 'has good/req-good/result.json "\"candidate\":{\"exit\":0,"'
ok "bad fixture: candidate exit 1" 'has good/req-bad/result.json "\"candidate\":{\"exit\":1,"'

job slow req-slow valid-subnet
once slow 256 -e SBE_JOB_TIMEOUT=3
ok "job over wall limit: unavailable timeout" 'has slow/req-slow/result.json "\"reason\":\"timeout\""'
ok "job over wall limit: no candidate verdict" '! has slow/req-slow/result.json candidate'

job left req-left valid-subnet
: > "$TMP/left/req-left/out/started"
once left 256
ok "unfinished earlier attempt: unavailable, not rerun" 'has left/req-left/result.json "\"reason\":\"interrupted\""'

job pids req-pids valid-subnet
once pids 12
ok "pids 12: refused with exit 4, not a findings verdict" 'has pids/req-pids/result.json "\"candidate\":{\"exit\":4,"'

job stop req-stop valid-subnet
docker run -d --name "$NAME" --pull never "${FLAGS[@]}" --pids-limit 256 -v "$HOST/stop:/jobs" \
  --entrypoint /usr/local/bin/sbe-worker "$IMG" >/dev/null
for _ in $(seq 60); do [ -e "$TMP/stop/req-stop/out/started" ] && break; sleep 1; done
sleep 3
docker stop -t 10 "$NAME" >/dev/null
code=$(docker inspect "$NAME" --format '{{.State.ExitCode}}')
docker rm "$NAME" >/dev/null
ok "stop mid-job: worker exit code 0 (was $code)" '[ "$code" = 0 ]'
ok "stop mid-job: unavailable stopped" 'has stop/req-stop/result.json "\"reason\":\"stopped\""'

# Stub tools (shell scripts over the real binaries) reproduce failures that the fixtures cannot.
stub() { printf '#!/bin/sh\n%s\n' "$2" > "$TMP/$1"; chmod 755 "$TMP/$1"; }
# Regression F03: long trivy output without a final newline, then a failed init, used to hide the init phase.
stub trivy 'case "$*" in *--version*) echo stub;; *) head -c 7000 /dev/zero | tr "\\0" x; exit 1;; esac'
stub terraform 'case "$1" in init) exit 1;; *) exit 0;; esac'
job long req-long valid-subnet
once long 256 -v "$HOST/trivy:/usr/local/bin/trivy:ro" -v "$HOST/terraform:/usr/local/bin/terraform:ro"
for phase in fmt tflint trivy init validate; do
  ok "long output: phase $phase is on its own line" "grep -Eq '^== $phase: exit [0-9]+$' '$TMP/long/req-long/out/candidate.log'"
done
ok "long output: failed init is recorded as failed" 'grep -qx "== init: exit 1" "$TMP/long/req-long/out/candidate.log"'
ok "long output: candidate exit 1, not 0" 'has long/req-long/result.json "\"candidate\":{\"exit\":1,"'

stub check 'echo "== fmt: exit 0"; echo "== tflint: exit 0"; echo "== trivy: exit 0"; echo "== init: exit 0"; exit 0'
job four req-four valid-subnet
once four 256 -v "$HOST/check:/usr/local/bin/sbe-check:ro"
ok "exit 0 with only four phases: not a pass (exit 2)" 'has four/req-four/result.json "\"candidate\":{\"exit\":2,"'

# Regression F02: a hanging sbe-check must not block the next job.
stub check 'grep -q subnet_cidr "$SBE_SRC"/*.tf && sleep 1000; exit 4'
job hang req-a-hang bad-subnet
job hang req-b-next valid-subnet
once hang 256 -e SBE_JOB_TIMEOUT=3 -v "$HOST/check:/usr/local/bin/sbe-check:ro"
ok "hanging check: unavailable timeout" 'has hang/req-a-hang/result.json "\"reason\":\"timeout\""'
ok "hanging check: the next job is still processed" 'has hang/req-b-next/result.json "\"candidate\":{\"exit\":4,"'

# T-F02 sandbox conditions, inside the same flags as the worker (no stubs).
inside() { timeout 300 docker run --name "$NAME" --rm --pull never "${FLAGS[@]}" --pids-limit 256 "$@"; }
out=$(inside --entrypoint sh "$IMG" -c 'wget -T3 -qO- http://1.1.1.1 >/dev/null 2>&1 && echo EGRESS; [ -e /var/run/docker.sock ] && echo SOCKET; env | grep -Ec "^(AWS_|TF_VAR_|GH_TOKEN|GITHUB_TOKEN)"; id -u')
ok "no egress, no docker socket, no credential variables, uid 10001" '[ "$out" = "$(printf "0\n10001")" ]'
src=(-v "$(pwd -W 2>/dev/null || pwd)/tests/fixtures/hcl/valid-subnet:/src:ro")
inside "${src[@]}" --tmpfs /opt/mirror "$IMG" >/dev/null; rc=$?
ok "missing mirror entry: exit 3 (was $rc)" '[ "$rc" = 3 ]'
printf 'changed\n' > "$TMP/changed"
out=$(inside "${src[@]}" -v "$HOST/changed:/opt/mirror/registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64/LICENSE.txt:ro" "$IMG"); rc=$?
ok "provider checksum mismatch: init fails, exit 1 (was $rc)" '[ "$rc" = 1 ] && grep -qx "== init: exit 1" <<<"$out"'
out=$(inside --entrypoint sh "$IMG" -c 'mkdir /tmp/s && ln -s /etc/hostname /tmp/s/main.tf && chmod a-w /tmp/s && SBE_SRC=/tmp/s sbe-check'); rc=$?
ok "symlink in source: exit 5 (was $rc)" '[ "$rc" = 5 ] && grep -q "symlink in source" <<<"$out"'
job oom req-oom valid-subnet
once oom 256 --memory 64m --memory-swap 64m -e SBE_JOB_TIMEOUT=200
ok "memory limit 64m: a result that is not a pass" '[ -s "$TMP/oom/req-oom/result.json" ] && ! has oom/req-oom/result.json "\"candidate\":{\"exit\":0,"'

echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
