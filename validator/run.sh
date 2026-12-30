#!/usr/bin/env bash
# Usage: bash validator/run.sh <hcl-dir>. Runs the validator in the locked-down sandbox.
set -euo pipefail
[ $# -eq 1 ] && [ -d "$1" ] || { echo "usage: run.sh <hcl-dir>" >&2; exit 2; }
SRC="$(cd "$1" && { pwd -W 2>/dev/null || pwd; })"
export MSYS_NO_PATHCONV=1
NAME="sbe-aarav-validator-$$-$RANDOM"
# Wall-clock limit on the host side: a pids or memory squeeze can hang the in-container timeout.
set +e
WALL=${SBE_WALL:-600}
# MSYS `timeout` does not stop docker.exe, so a watchdog kills the container itself.
( sleep "$WALL" && docker kill "$NAME" ) >/dev/null 2>&1 &
DOG=$!
START=$SECONDS
docker run --name "$NAME" --rm --pull never --network none --read-only --user 10001:10001 \
  --cap-drop ALL --security-opt no-new-privileges \
  --cpus "${SBE_CPUS:-1}" --memory "${SBE_MEMORY:-768m}" --memory-swap "${SBE_MEMORY:-768m}" \
  --pids-limit "${SBE_PIDS:-256}" \
  --tmpfs /work:rw,size=32m,mode=1777 --tmpfs /tmp:rw,size=64m,mode=1777 \
  -e CHECK_TIMEOUT="${CHECK_TIMEOUT:-120}" \
  -v "$SRC:/src:ro" "${SBE_IMAGE:-sbe-aarav-validator:local}"
rc=$?
kill "$DOG" >/dev/null 2>&1
if [ "$rc" -ne 0 ] && [ $((SECONDS - START)) -ge "$WALL" ]; then
  echo "RESULT: FAIL($rc) wall-clock limit ${WALL}s reached, container killed"
fi
exit "$rc"
