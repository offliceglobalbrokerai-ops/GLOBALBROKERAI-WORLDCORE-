#!/usr/bin/env bash
set -euo pipefail

PYTHON="${PYTHON:-python}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "ERROR: Python interpreter '$PYTHON' was not found." >&2
    exit 2
fi

"$PYTHON" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: WORLDCORE requires Python 3.11 or newer.")
print("Python:", sys.version.split()[0])
PY

if [[ "${SKIP_INSTALL:-0}" != "1" ]]; then
    "$PYTHON" -m pip install --disable-pip-version-check -e ".[dev]"
fi

echo "=== Compile all source and tests ==="
"$PYTHON" -m compileall -q worldcore tests

echo "=== Ruff static checks ==="
"$PYTHON" -m ruff check worldcore tests

echo "=== Full local pytest suite ==="
"$PYTHON" -m pytest -q

echo "=== WORLDCORE local verification passed ==="
