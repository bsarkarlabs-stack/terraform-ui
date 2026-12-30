#!/usr/bin/env bash
# Handback gate (docs/runbooks/DEFINITION_OF_DONE.md). Checks a frozen candidate: git HEAD plus only the
# listed files.
#   scripts/handback-gate.sh NAME FILES.txt [TESTS.txt]        (BASE=<rev> to use a frozen base, default HEAD)
# FILES.txt: changed paths from the repo root (a listed path missing on disk is a deletion).
# TESTS.txt: extra pytest files relative to api/; tests that import a changed module are added by themselves.
# Exit 0 = every mandatory check ran and passed. 1 = rejected. 3 = incomplete (a mandatory check not run).
# PLAN_ONLY=1 prints the selected checks and stops (exit 3).
# SBE_E2E_URL=http://127.0.0.1:3000 runs Playwright against a stack built from this same candidate.
set -u
[ $# -ge 2 ] || { echo "usage: $0 NAME FILES.txt [TESTS.txt] [ALLOWED_XFAILS]"; exit 2; }
name=$1 files=$2 tests=${3:-} base=${BASE:-HEAD}
reject() { echo "GATE REJECT ($name): $*"; exit 1; }
root=$(git rev-parse --show-toplevel) || exit 2
list=$(tr -d '\r' < "$files" | grep -v '^\s*$')
[ -n "$list" ] || reject "empty file list"
project="sbe-gate-$name"

# a misspelled path must not pass as a deletion; new skip/xfail/only markers are never accepted
marks() { grep -cE 'mark\.(skip|xfail)|pytest\.(skip|xfail)\(|importorskip|\.(only|skip|fixme|todo)\(' ; }
for f in $list; do
  if [ -f "$root/$f" ]; then
    case "$f" in
      api/tests/*.py|web/*.test.ts|web/*.test.tsx|web/e2e/*.ts)
        new=$(marks < "$root/$f"); old=$(git -C "$root" show "$base:$f" 2>/dev/null | marks)
        [ "${new:-0}" -le "${old:-0}" ] || reject "$f adds skip/xfail/only markers ($old -> $new)" ;;
    esac
  else
    git -C "$root" cat-file -e "$base:$f" 2>/dev/null || reject "$f is neither on disk nor in $base (misspelled?)"
  fi
done

has() { echo "$list" | grep -qE "$1"; }
product=$(echo "$list" | grep -E '^(api/(app|migrations)/|web/(app|components|lib)/|validator/)' | grep -vE '\.test\.[tj]sx?$')
testfiles=$(echo "$list" | grep -E '(^api/tests/.*test_.*\.py$|\.test\.[tj]sx?$|^web/e2e/.*\.spec\.ts$|^validator/.*test)')
[ -z "$product" ] || [ -n "$testfiles" ] || reject "product code changed with no new or updated test in the file list"

# pytest selection: listed tests, changed test files, and every test that imports a changed module
selectors="" full=""
[ -n "$tests" ] && selectors=$(tr -d '\r' < "$tests" | grep -v '^\s*$')
selectors="$selectors
$(echo "$list" | grep -E '^api/tests/.*test_.*\.py$' | sed 's#^api/##')"
for f in $(echo "$list" | grep -E '^api/app/.*\.py$'); do
  mod=$(basename "$f" .py)
  [ "$mod" = __init__ ] && continue
  found=$(cd "$root/api" && grep -rlE "(app[a-z_.]*\.$mod\b|from (app|\.)[a-z_.]* import .*\b$mod\b|^\s+$mod,\s*$)" tests --include='test_*.py')
  [ -n "$found" ] || full=1
  selectors="$selectors
$found"
done
# a migration or the app entry point can break anything: run the whole suite
# (routers are reached through the app, so they also need the whole suite, as do unmatched modules)
{ [ -n "$full" ] || has '^api/(migrations/|app/(main\.py$|routers/))'; } && selectors="tests"
selectors=$(echo "$selectors" | grep -v '^\s*$' | sort -u | tr '\n' ' ')

api=0; web=0; other=""
has '^api/' && api=1
has '^web/' && web=1
uncovered=$(echo "$list" | grep -vE '^(api/|web/|docs/)')
[ -z "$uncovered" ] || other="no automated check for: $(echo $uncovered)"
if [ -n "${PLAN_ONLY:-}" ]; then
  echo "api=$api web=$web ${other}"; echo "pytest: ${selectors:-none}"; echo "PLAN ONLY"; exit 3
fi

cand=$(mktemp -d) || exit 2
git -C "$root" archive "$base" | tar -xf - -C "$cand" || reject "archive failed"
# The test harness comes from the working tree (HEAD may predate it); .env holds local throwaway values.
for f in .env docker-compose.yml api/Dockerfile.test $list; do
  if [ -f "$root/$f" ]; then mkdir -p "$cand/$(dirname "$f")" && cp "$root/$f" "$cand/$f"
  else rm -f "$cand/$f"; fi
done
hash=$(cd "$cand" && find . -type f ! -name .env -print0 | sort -z | xargs -0 sha1sum | sha1sum | cut -c1-12)
echo "candidate: $(git -C "$root" rev-parse --short "$base") + $(echo "$list" | wc -l) files, content $hash, at $cand"

if [ $api = 1 ]; then
  [ -n "$selectors" ] || reject "API changed but no test covers it"
  log="$cand/gate-api.log"
  (cd "$cand" && MSYS_NO_PATHCONV=1 docker compose -p "$project" --profile test run --rm --build tests \
    sh -c "ruff check --no-cache . && mypy --cache-dir=/tmp/mypy app && pytest -q -rsx --tb=short -p no:cacheprovider $selectors") > "$log" 2>&1
  code=$?
  (cd "$cand" && docker compose -p "$project" stop) >/dev/null 2>&1
  summary=$(grep -E '(passed|failed|error|no tests ran).* in [0-9.]+s' "$log" | tail -1)
  echo "api: ${summary:-no pytest summary} (log $log)"
  [ $code -eq 0 ] || reject "api lint, types or tests exited $code"
  echo "$summary" | grep -qE '[0-9]+ passed' || reject "no api test passed"
  echo "$summary" | grep -qE '(failed|errors?|xpassed)' && reject "api run is not clean"
  # pre-existing skips/xfails and the configured "not cursor_real" deselection are reported, never counted as passes
  echo "$summary" | grep -qE '(skipped|deselected|xfailed)' && echo "api: some tests did not run (see summary); QA must confirm none covers this task"
  has '^api/(pyproject\.toml|pytest\.ini|setup\.cfg|tests/conftest\.py)' && other="test configuration changed: QA must review it $other"
fi

if [ $web = 1 ]; then
  [ -d "$root/web/node_modules" ] || reject "web/node_modules missing"
  # junction: reuse installed packages, no reinstall
  powershell -NoProfile -Command "New-Item -ItemType Junction -Path '$(cygpath -w "$cand/web/node_modules")' -Target '$(cygpath -w "$root/web/node_modules")'" >/dev/null || reject "cannot link node_modules"
  log="$cand/gate-web.log"
  (cd "$cand/web" && node_modules/.bin/tsc --noEmit && node_modules/.bin/eslint . && node_modules/.bin/vitest run) > "$log" 2>&1
  code=$?
  echo "web: $(grep -E '^\s*Tests ' "$log" | tail -1) (log $log)"
  [ $code -eq 0 ] || reject "web types, lint or unit tests exited $code"
  grep -E '^\s*Tests ' "$log" | grep -qE '(failed|skipped|todo)' && reject "web unit run is not clean"
  docker build -q "$cand/web" > "$cand/gate-web-build.log" 2>&1 || reject "web production build failed (log $cand/gate-web-build.log)"
  if [ -n "${SBE_E2E_URL:-}" ]; then
    (cd "$cand/web" && E2E_BASE_URL="$SBE_E2E_URL" node_modules/.bin/playwright test --forbid-only) > "$cand/gate-e2e.log" 2>&1 || reject "browser tests failed (log $cand/gate-e2e.log)"
    grep -qE '[0-9]+ (did not run|flaky)' "$cand/gate-e2e.log" && reject "browser run is not clean"
    other="browser run is not proven to serve this candidate: QA confirms $other"
  else
    other="browser tests not run (set SBE_E2E_URL) $other"
  fi
fi

[ $api = 1 ] || [ $web = 1 ] || other="no automated check ran $other"
[ -z "$other" ] || { echo "GATE INCOMPLETE ($name): $other"; exit 3; }
echo "GATE PASS ($name) content $hash. Independent QA on this same content is still required."
