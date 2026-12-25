#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND="$ROOT/frontend"
API_URL="http://127.0.0.1:8000"
WEB_URL="http://127.0.0.1:4173"
API_PID=""
WEB_PID=""
STARTED_API=0

cleanup() {
  if [ -n "$WEB_PID" ]; then kill "$WEB_PID" 2>/dev/null || true; fi
  if [ "$STARTED_API" -eq 1 ] && [ -n "$API_PID" ]; then
    kill "$API_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

for command_name in node npm curl; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "Missing required command: $command_name" >&2
    exit 1
  fi
done

if curl -fsS "$API_URL/health" >/dev/null 2>&1; then
  echo "Using existing WORLDCORE API at $API_URL"
else
  SERVE_BIN="${WORLDCORE_SERVE_BIN:-}"
  if [ -z "$SERVE_BIN" ]; then
    if command -v worldcore-serve >/dev/null 2>&1; then
      SERVE_BIN="$(command -v worldcore-serve)"
    elif [ -x "$ROOT/.venv/bin/worldcore-serve" ]; then
      SERVE_BIN="$ROOT/.venv/bin/worldcore-serve"
    fi
  fi
  if [ -z "$SERVE_BIN" ] || [ ! -x "$SERVE_BIN" ]; then
    PYTHON_BIN="${WORLDCORE_PYTHON_BIN:-}"
    if [ -z "$PYTHON_BIN" ]; then
      if command -v python3 >/dev/null 2>&1; then
        PYTHON_BIN="$(command -v python3)"
      elif command -v python >/dev/null 2>&1; then
        PYTHON_BIN="$(command -v python)"
      fi
    fi
    if [ -z "$PYTHON_BIN" ]; then
      echo "Python 3 is required to install and start the WORLDCORE API." >&2
      exit 1
    fi
    if [ ! -x "$ROOT/.venv/bin/python" ]; then
      echo "Creating the project virtual environment..."
      "$PYTHON_BIN" -m venv "$ROOT/.venv"
    fi
    echo "Installing WORLDCORE backend dependencies..."
    "$ROOT/.venv/bin/python" -m pip install --upgrade pip
    "$ROOT/.venv/bin/python" -m pip install -e "$ROOT"
    SERVE_BIN="$ROOT/.venv/bin/worldcore-serve"
  fi

  echo "Starting WORLDCORE API..."
  "$SERVE_BIN" --host 127.0.0.1 --port 8000 &
  API_PID=$!
  STARTED_API=1

  ready=0
  for _ in $(seq 1 30); do
    if curl -fsS "$API_URL/health" >/dev/null 2>&1; then
      ready=1
      break
    fi
    if ! kill -0 "$API_PID" 2>/dev/null; then
      echo "WORLDCORE API stopped before becoming ready." >&2
      exit 1
    fi
    sleep 1
  done
  if [ "$ready" -ne 1 ]; then
    echo "WORLDCORE API did not become ready within 30 seconds." >&2
    exit 1
  fi
fi

cd "$FRONTEND"
if [ ! -d node_modules ]; then
  echo "Installing frontend dependencies..."
  npm install
fi

echo "Building production frontend..."
npm run build

echo "Starting GLOBALBROKERAI at $WEB_URL"
npm run preview -- --host 127.0.0.1 &
WEB_PID=$!

sleep 2
if ! kill -0 "$WEB_PID" 2>/dev/null; then
  echo "Frontend preview failed to start." >&2
  exit 1
fi

echo "Platform is running. Open: $WEB_URL"
echo "Press Ctrl+C to stop the processes started by this script."
wait "$WEB_PID"
