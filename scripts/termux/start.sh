#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${WORLDCORE_HOME:-$(cd -- "$SCRIPT_DIR/../.." && pwd)}"
PYTHON="$INSTALL_DIR/.venv/bin/python"
SERVER="$INSTALL_DIR/.venv/bin/worldcore-serve"

if [ ! -x "$PYTHON" ] || [ ! -x "$SERVER" ]; then
  printf 'WORLDCORE virtual environment not found: %s\n' "$PYTHON" >&2
  printf '%s\n' "Run scripts/termux/install.sh first."
  exit 1
fi

FRONTEND_DIR="$INSTALL_DIR/frontend/dist"
if [ ! -f "$FRONTEND_DIR/index.html" ]; then
  printf 'WORLDCORE production interface not found: %s\n' "$FRONTEND_DIR" >&2
  printf '%s\n' "Run scripts/termux/install.sh or rebuild the frontend with npm run build."
  exit 1
fi

cd "$INSTALL_DIR"
ADMIN_ENV="$INSTALL_DIR/data/kernel-admin.env"
if [[ -f "$ADMIN_ENV" ]]; then
  set -a
  # This file is created by the local bootstrap command with mode 0600.
  source "$ADMIN_ENV"
  set +a
fi
export WORLDCORE_FRONTEND_DIR="$FRONTEND_DIR"
export WORLDCORE_DATABASE_PATH="${WORLDCORE_DATABASE_PATH:-$INSTALL_DIR/data/worldcore.sqlite3}"
exec "$SERVER" --host 127.0.0.1 --port 8000
