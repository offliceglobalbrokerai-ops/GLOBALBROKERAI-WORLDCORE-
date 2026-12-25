#!/usr/bin/env bash
# Local-only verification. This script never contacts GitHub and never runs Actions.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON:-python}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "ERROR: Python executable '$PYTHON_BIN' was not found." >&2
  exit 2
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: Python 3.11 or newer is required.")
print(f"Python {sys.version.split()[0]}")
try:
    import pytest
except ImportError as exc:
    raise SystemExit("ERROR: pytest is missing. Install with: python -m pip install -e '.[dev]'") from exc
try:
    import ruff
except ImportError as exc:
    raise SystemExit("ERROR: Ruff is missing. Install with: python -m pip install -e '.[dev]'") from exc
print(f"pytest {pytest.__version__}")
print(f"Ruff {ruff.__version__}")
PY

echo "== Ruff: changed AI Orchestrator modules and tests =="
"$PYTHON_BIN" -m ruff check \
  worldcore/ai_orchestrator_batch_registry.py \
  worldcore/ai_orchestrator_batch_runtime.py \
  worldcore/ai/central_coordination.py \
  worldcore/omega.py \
  tests/test_ai_orchestrator_batch_005_008.py \
  tests/test_ai_orchestrator_batch_005_008_regressions.py

echo "== Pytest: AI Orchestrator 005–008 focused suite =="
"$PYTHON_BIN" -m pytest -q \
  tests/test_ai_orchestrator_batch_005_008.py \
  tests/test_ai_orchestrator_batch_005_008_regressions.py

if [[ "${1:-}" == "--full" ]]; then
  echo "== Pytest: complete repository suite =="
  "$PYTHON_BIN" -m pytest -q
fi

echo "PASS: all requested local verification commands completed."
