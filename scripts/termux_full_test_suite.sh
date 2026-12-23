#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-$ROOT/.venv-omega/bin/python}"
fail() { printf '\nFULL TEST SUITE: FAIL: %s\n' "$1" >&2; exit 1; }

[ -x "$PYTHON_BIN" ] || fail "Python environment not found: $PYTHON_BIN"
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 11); print("Python:", sys.version.split()[0])' || fail "Python 3.11+ is required"
"$PYTHON_BIN" -c 'import pytest, cryptography; print("pytest:", pytest.__version__); print("cryptography:", cryptography.__version__)' || fail "Required test dependencies are missing"
"$PYTHON_BIN" -c 'import fastapi, httpx, jsonschema; print("FastAPI/httpx/jsonschema: available")' || fail "Full-repository runtime dependencies are missing"

printf '\n===== 1/4 COMPILE ALL SOURCE AND TESTS =====\n'
"$PYTHON_BIN" -m compileall -q worldcore tests || fail "Python compilation failed"

printf '\n===== 2/4 OMEGA SECURITY TESTS =====\n'
"$PYTHON_BIN" -m pytest -q tests/test_omega_*.py --tb=short || fail "One or more OMEGA tests failed"

printf '\n===== 3/4 COMPLETE REPOSITORY TEST SUITE =====\n'
"$PYTHON_BIN" -m pytest -q tests --tb=short --durations=25 || fail "One or more repository tests failed"

printf '\n===== 4/4 STATIC CHECKS (WHEN RUFF IS INSTALLED) =====\n'
if "$PYTHON_BIN" -m ruff --version >/dev/null 2>&1; then
    "$PYTHON_BIN" -m ruff check worldcore tests || fail "Ruff reported issues"
else
    printf 'SKIP: Ruff is not installed; no static lint result is claimed.\n'
fi

printf '\nFULL TEST SUITE: PASS\n'
printf 'All OMEGA tests and all repository tests completed successfully.\n'
