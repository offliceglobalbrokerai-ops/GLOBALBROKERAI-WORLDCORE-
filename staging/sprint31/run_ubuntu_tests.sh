#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../../.." && pwd)"
cd "$REPO_ROOT"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "ERROR: Python executable not found: $PYTHON_BIN" >&2
  exit 2
fi
"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit(f"ERROR: Python 3.11+ required; found {sys.version.split()[0]}")
print(f"Python OK: {sys.version.split()[0]}")
PY
if ! "$PYTHON_BIN" -m pytest --version >/dev/null 2>&1; then
  echo "ERROR: pytest is missing. Install the reviewed project dev dependencies first." >&2
  exit 2
fi

echo "== Compile product and Sprint 31 staging source =="
"$PYTHON_BIN" -m compileall -q worldcore staging/sprint31
echo "== AI CORE ONE focused regression suite =="
"$PYTHON_BIN" -m pytest -q \
  tests/test_ai_core_one.py tests/test_compute_protocol.py \
  tests/test_network_worker.py tests/test_remote_worker_registry.py \
  tests/test_compute_accelerator.py \
  tests/test_compute_worker_cli.py tests/test_resource_governor.py \
  tests/test_evolution_ledger.py tests/test_benchmark_harness.py \
  tests/test_evolution_runner.py tests/test_evolution_coordinator.py \
  tests/test_evolution_task_journal.py tests/test_evolution_intelligence_analyzer.py \
  tests/test_evolution_knowledge_engine.py tests/test_evolution_experiment_generator.py

echo "== Existing repository regression suite =="
"$PYTHON_BIN" -m pytest -q
echo "== Sprint 31 staging regression suite =="
"$PYTHON_BIN" -m pytest -q staging/sprint31/tests
echo "== Dependency consistency =="
"$PYTHON_BIN" -m pip check
if command -v ruff >/dev/null 2>&1; then
  echo "== Ruff static checks =="
  ruff check worldcore tests staging/sprint31
else
  echo "WARNING: Ruff not installed; lint step NOT RUN (not a pass)."
fi
echo "Ubuntu automated test sequence completed. Offline, backup/restore and tenant-isolation
manual acceptance checks are documented in staging/sprint31/UBUNTU_TEST_PLAN.md."
