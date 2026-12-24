#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${WORLDCORE_HOME:-$(cd -- "$SCRIPT_DIR/../.." && pwd)}"
FRONTEND_DIR="$INSTALL_DIR/frontend"

if [ ! -f "$FRONTEND_DIR/package.json" ]; then
  printf 'WORLDCORE frontend not found: %s\n' "$FRONTEND_DIR" >&2
  printf '%s\n' "Check WORLDCORE_HOME and make sure the repository checkout includes frontend/."
  exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
  printf '%s\n' "Installing Node.js LTS and npm through Termux..."
  pkg install -y nodejs-lts
fi

cd "$FRONTEND_DIR"
if [ ! -d node_modules ]; then
  npm install
fi

printf '%s\n' "Starting the WORLDCORE web interface on this device."
printf '%s\n' "Open http://127.0.0.1:5173 in the Android browser."
exec npm run dev -- --host 127.0.0.1
