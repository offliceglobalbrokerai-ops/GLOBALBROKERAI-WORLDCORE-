#!/usr/bin/env bash
# Local-only legal test runner. No installs, network calls, Actions, or cloud jobs.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "ERROR: Python interpreter '$PYTHON_BIN' was not found." >&2
  exit 2
fi

if ! "$PYTHON_BIN" -c 'import pytest' >/dev/null 2>&1; then
  echo "ERROR: pytest is not installed in this Python environment." >&2
  echo "Install it manually only when desired: python -m pip install 'pytest>=8,<9'" >&2
  exit 2
fi

LEGAL_TESTS=(
  tests/test_legal_ingest.py
  tests/test_legal_ingest_stream.py
  tests/test_legal_temporal.py
  tests/test_legal_temporal_audit.py
  tests/test_legal_document_asset_audit.py
  tests/test_legal_reconcile.py
  tests/test_legal_esbirka_mapper.py
  tests/test_legal_graph_ingest.py
  tests/test_legal_graph_audit.py
  tests/test_legal_hierarchy_audit.py
  tests/test_legal_consolidation_audit.py
  tests/test_legal_instruction_catalog.py
  tests/test_legal_reconstruction_plan.py
  tests/test_legal_metadata_audit.py
  tests/test_legal_provision_structure_audit.py
  tests/test_esbirka_dataset_catalog.py
  tests/test_legal_dataset_registry.py
)

echo "Running local legal tests; no GitHub Actions or network is used."
"$PYTHON_BIN" -m pytest -q "${LEGAL_TESTS[@]}"
