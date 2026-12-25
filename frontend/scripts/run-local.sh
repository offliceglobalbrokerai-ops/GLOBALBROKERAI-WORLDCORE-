#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js and npm are required. Install a supported Node.js LTS release first." >&2
  exit 1
fi

echo "Node: $(node --version)"
echo "npm:  $(npm --version)"

if ! curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
  echo "WARNING: WORLDCORE API is not responding at http://127.0.0.1:8000."
  echo "The landing page will open, but live dashboard/API functions will remain offline."
  echo "Start the backend separately with: worldcore-serve"
fi

if [ ! -d node_modules ]; then
  echo "Installing frontend dependencies..."
  npm install
fi

echo "Building production frontend..."
npm run build

echo "Starting local production preview at http://127.0.0.1:4173"
exec npm run preview -- --host 127.0.0.1
