#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${WORLDCORE_HOME:-$(cd -- "$SCRIPT_DIR/../.." && pwd)}"
PYTHON="$INSTALL_DIR/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
  printf 'WORLDCORE virtual environment not found: %s\n' "$PYTHON" >&2
  printf '%s\n' "Run scripts/termux/install.sh first."
  exit 1
fi

cd "$INSTALL_DIR"
exec "$INSTALL_DIR/.venv/bin/worldcore-serve" --host 127.0.0.1 --port 8000
