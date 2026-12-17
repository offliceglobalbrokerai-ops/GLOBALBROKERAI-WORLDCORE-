#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

INSTALL_DIR="${WORLDCORE_HOME:-$HOME/GLOBALBROKERAI-WORLDCORE}"
PYTHON="$INSTALL_DIR/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
  printf 'WORLDCORE virtual environment not found: %s\n' "$PYTHON" >&2
  printf '%s\n' "Run scripts/termux/install.sh first."
  exit 1
fi

cd "$INSTALL_DIR"
exec "$INSTALL_DIR/.venv/bin/worldcore-serve" --host 127.0.0.1 --port 8000
