#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="${PYTHON:-python3}"

command -v "$PYTHON" >/dev/null 2>&1 || { echo "Python 3.11+ is required." >&2; exit 2; }
"$PYTHON" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("WORLDCORE requires Python 3.11 or newer.")
PY

shopt -s nullglob
WHEELS=("$ROOT"/backend/*.whl)
(("${#WHEELS[@]}" == 1)) || { echo "Expected exactly one backend wheel in $ROOT/backend." >&2; exit 2; }

"$PYTHON" -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/python" -m pip install --disable-pip-version-check "${WHEELS[0]}"
mkdir -p "$ROOT/data"
chmod 700 "$ROOT/data"
chmod 700 "$ROOT"
printf '\nGLOBALBROKERAI – WORLD CORE X installed.\n'
printf 'Start with: %s\n' "$ROOT/scripts/release/start.sh"
printf 'Create the first Kernel operator: %s\n' "$ROOT/.venv/bin/python $ROOT/scripts/bootstrap_kernel_admin.py --database $ROOT/data/worldcore.sqlite3 --env-file $ROOT/data/kernel-admin.env"
printf 'Local interface: http://127.0.0.1:8000/\n'
printf 'API health:      http://127.0.0.1:8000/health\n'
