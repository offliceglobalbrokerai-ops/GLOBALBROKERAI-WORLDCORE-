#!/usr/bin/env bash
# One-command local verification. Does not install packages or use GitHub Actions.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

failures=0

run_check() {
  local label="$1"
  shift
  printf '\n===== %s =====\n' "$label"
  "$@"
  local result=$?
  if [ "$result" -eq 0 ]; then
    printf 'RESULT: PASS — %s\n' "$label"
  else
    printf 'RESULT: FAIL (%s) — %s\n' "$result" "$label"
    failures=$((failures + 1))
  fi
}

printf 'WORLDCORE local verification\n'
printf 'Root: %s\n' "$ROOT"
printf 'Python: '
python --version 2>&1 || true
printf 'Node: '
node --version 2>&1 || true
printf 'npm: '
npm --version 2>&1 || true

run_check "Python lint" python -m ruff check .
run_check "Python test suite" python -m pytest -q

if command -v npm >/dev/null 2>&1; then
  run_check "Frontend typecheck and production build" npm --prefix frontend run build
else
  printf '\nRESULT: FAIL — Frontend build (npm is not installed)\n'
  failures=$((failures + 1))
fi

printf '\n===== SUMMARY =====\n'
if [ "$failures" -eq 0 ]; then
  printf 'ALL CHECKS PASSED\n'
  exit 0
fi
printf '%s CHECK(S) FAILED\n' "$failures"
exit 1
