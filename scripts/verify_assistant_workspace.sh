#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

python -m pytest -q tests/test_assistant_workspace.py tests/test_business_workspace_access.py
python -m ruff check worldcore/assistant_workspace.py tests/test_assistant_workspace.py tests/test_business_workspace_access.py

cd "$ROOT/frontend"
npm run build
