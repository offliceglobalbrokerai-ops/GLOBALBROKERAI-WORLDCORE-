#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
MODE="${1:-}"
if [[ "$MODE" == "-h" || "$MODE" == "--help" ]]; then
  echo "Usage: bash tools/quality_gate.sh [--release]"; exit 0
fi
if [[ -n "$MODE" && "$MODE" != "--release" ]]; then echo "Unknown option: $MODE" >&2; exit 2; fi
failures=0
run() { local label="$1"; shift; echo; echo "=== $label ==="; if "$@"; then echo "PASS: $label"; else echo "FAIL: $label"; failures=$((failures+1)); fi; }
need() { command -v "$1" >/dev/null 2>&1; }
echo "GLOBALBROKERAI Quality Gate | mode=${MODE:-development}"
need python && run "Python compilation" python -m compileall -q worldcore tests || { echo "FAIL: python missing"; failures=$((failures+1)); }
if need ruff; then run "Ruff lint" ruff check worldcore tests; else echo "SKIP: Ruff missing"; [[ "$MODE" != "--release" ]] || failures=$((failures+1)); fi
if need pytest; then run "Complete pytest suite" pytest -q; else echo "FAIL: pytest missing"; failures=$((failures+1)); fi
if need python; then run "Dependency consistency" python -m pip check; fi
for tool in bandit pip-audit; do
  if need "$tool"; then
    if [[ "$tool" == "bandit" ]]; then run "Bandit security scan" bandit -q -r worldcore -ll
    else run "Known vulnerable dependency scan" pip-audit; fi
  else
    echo "SKIP: $tool missing"; [[ "$MODE" != "--release" ]] || failures=$((failures+1))
  fi
done
if [[ -f tools/license_audit.sh ]]; then
  if [[ "$MODE" == "--release" ]]; then run "Strict dependency license audit" bash tools/license_audit.sh --strict
  else run "Dependency license inventory" bash tools/license_audit.sh; fi
fi
echo
if (( failures )); then echo "QUALITY GATE FAILED ($failures failure(s))"; exit 1; fi
echo "QUALITY GATE PASSED. Automated checks are not a certification."
