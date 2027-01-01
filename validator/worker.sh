#!/bin/sh
# Job loop of the offline validator (D-020). The API writes <jobs>/<id>/{base,candidate}/*.tf; this loop runs
# sbe-check on each side and writes out/* and then result.json. No network, no credentials, no HCL change.
# SBE_JOBS: job folder. SBE_ONCE=1: process what is there and exit.
# SBE_JOB_TIMEOUT: wall-clock seconds for one whole job (default 600, below the API wait of 900). A job that runs
# out of time, is stopped, or was left unfinished by a dead worker gets an "unavailable" result, never a pass.
set -u
JOBS=${SBE_JOBS:-/jobs}
CHECK=/usr/local/bin/sbe-check
T=${CHECK_TIMEOUT:-120}
K=${CHECK_KILL_AFTER:-5}
WALL=${SBE_JOB_TIMEOUT:-600}

# Same hard limit as sbe-check: TERM, then KILL, and 124 or more when the step overran.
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
pid=
current=

side() { # side <job> <name>
  [ -d "$1/out" ] || return 1
  src=/tmp/job/$2
  mkdir -p "$src" && cp "$1/$2"/*.tf "$src"/ && chmod a-w "$src"/*.tf "$src" || return 1
  rm -rf /work/src
  # SBE_OUT: where check.sh writes out/dependency-missing.txt (exit 6). Both sides write the same prepared set.
  SBE_SRC="$src" SBE_OUT="$1/out" "$CHECK" > "$1/out/$2.log" 2>&1
  rc=$?
  # A verdict (0 or 1) counts only when all five phases are in the log. Anything else is not a pass.
  if [ "$rc" -le 1 ]; then
    n=$(grep -E '^== (fmt|tflint|trivy|init|validate): exit [0-9]+$' "$1/out/$2.log" | cut -d: -f1 | sort -u | wc -l)
    [ "$n" -eq 5 ] || rc=2
  fi
  if [ "$rc" -le 1 ] && [ -d /work/src ]; then
    ( cd /work/src || exit 1
      limit tflint --config=/opt/validator/empty.conf --enable-plugin=aws --format=json \
        > "$1/out/$2.tflint.json" 2>/dev/null
      limit trivy config --quiet --format json --cache-dir /tmp/trivy --config /opt/validator/empty.conf \
        --ignorefile /opt/validator/empty.conf --skip-check-update --skip-version-check --disable-telemetry \
        . > "$1/out/$2.trivy.json" 2>/dev/null )
  fi
  # Digest of the bytes after the run: the API compares it with what it wrote.
  digest=$(cd "$src" && LC_ALL=C sha256sum *.tf | sha256sum | cut -d' ' -f1)
  printf ',"%s":{"exit":%d,"digest":"%s"}' "$2" "$rc" "$digest" >> "$1/result.tmp"
}

job() { # job <dir>
  # The API deletes the folder after it reads result.json, and also after its own wait expires.
  [ -d "$1" ] || return 0
  chmod -R u+w /tmp/job 2>/dev/null
  rm -rf /tmp/job
  printf '{"job_id":"%s","mode":"real"' "$(basename "$1")" > "$1/result.tmp" || return 0
  for name in base candidate; do
    [ -d "$1" ] || return 0
    if [ -d "$1/$name" ]; then side "$1" "$name" || echo "worker: side $name failed" >&2; fi
  done
  [ -d "$1" ] || return 0
  echo '}' >> "$1/result.tmp" || return 0
  mv "$1/result.tmp" "$1/result.json" || return 0
}

# A result without "candidate" is read as unavailable by the API. A finished result is never replaced.
# A missing folder means the API already consumed or abandoned the job; writing abort would fail.
unavailable() { # unavailable <job> <reason>
  [ -d "$1" ] || return 0
  [ ! -e "$1/result.json" ] || return 0
  printf '{"job_id":"%s","mode":"real","status":"unavailable","reason":"%s"}\n' "${1##*/}" "$2" > "$1/result.abort" \
    && mv "$1/result.abort" "$1/result.json" || return 0
  echo "worker: ${1##*/} unavailable ($2)" >&2
}

# The job runs in its own process group, so every tool it started can be killed with it.
kill_job() { kill -s KILL -- "-$pid" 2>/dev/null; }

run_job() { # run_job <dir>
  # The marker stays if the worker dies mid-job (out of memory, restart). Such a job is not run a second time.
  if [ -e "$1/out/started" ]; then unavailable "$1" interrupted; return; fi
  : > "$1/out/started" || return
  setsid "$0" --job "$1" &
  pid=$!
  current=$1
  left=$WALL
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$left" -le 0 ]; then kill_job; unavailable "$1" timeout; break; fi
    sleep 1
    left=$((left - 1))
  done
  wait "$pid" 2>/dev/null
  unavailable "$1" crashed
  current=
}

stop() {
  if [ -n "$current" ]; then kill_job; unavailable "$current" stopped; fi
  exit 0
}

if [ "${1:-}" = --job ]; then job "$2"; exit; fi
trap stop TERM INT

while :; do
  for dir in "$JOBS"/req-*; do
    [ -d "$dir/out" ] && [ ! -e "$dir/result.json" ] || continue
    case ${dir##*/} in *[!a-z0-9-]*) continue ;; esac
    run_job "$dir"
  done
  [ "${SBE_ONCE:-0}" = 1 ] && exit 0
  sleep 1
done
