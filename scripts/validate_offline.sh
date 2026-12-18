#!/usr/bin/env bash
# Local-only validation. Does not contact GitHub or invoke GitHub Actions.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || { echo "ERROR: Python 3.11+ is required."; exit 2; }
"$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' || {
  echo "ERROR: Python 3.11+ is required."; exit 2;
}

echo "== Python syntax compilation =="
"$PYTHON" -m compileall -q worldcore tests

echo "== Test suite =="
"$PYTHON" -m pytest -q

if command -v ruff >/dev/null 2>&1; then
  echo "== Ruff static checks =="
  ruff check .
else
  echo "SKIP: Ruff is not installed; install the dev extra to enable lint checks."
fi

if [ -f frontend/package.json ] && [ -d frontend/node_modules ]; then
  echo "== Frontend production build =="
  (cd frontend && npm run build)
else
  echo "SKIP: Frontend build; install frontend dependencies locally to enable it."
fi

echo "LOCAL VALIDATION PASSED"
