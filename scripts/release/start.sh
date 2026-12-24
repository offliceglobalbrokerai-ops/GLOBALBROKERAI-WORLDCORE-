#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"
SERVER="$ROOT/.venv/bin/worldcore-serve"

if [[ ! -x "$SERVER" || ! -x "$PYTHON" ]]; then
  echo "WORLDCORE is not installed. Run scripts/release/install.sh first." >&2
  exit 2
fi

ADMIN_ENV="$ROOT/data/kernel-admin.env"
if [[ -f "$ADMIN_ENV" ]]; then
  set -a
  # This file is created by the local bootstrap command with mode 0600.
  source "$ADMIN_ENV"
  set +a
fi

export WORLDCORE_DATABASE_PATH="${WORLDCORE_DATABASE_PATH:-$ROOT/data/worldcore.sqlite3}"
export WORLDCORE_FRONTEND_DIR="${WORLDCORE_FRONTEND_DIR:-$ROOT/frontend}"
exec "$SERVER" --host "${WORLDCORE_HOST:-127.0.0.1}" --port "${WORLDCORE_PORT:-8000}"
