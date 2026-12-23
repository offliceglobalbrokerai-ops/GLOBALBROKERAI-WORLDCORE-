#!/usr/bin/env bash
# Run the WORLDCORE kernel foundation tests directly on Termux or Linux.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "ERROR: Python interpreter '$PYTHON' not found." >&2
    exit 2
fi

"$PYTHON" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: WORLDCORE requires Python 3.11 or newer.")
print("WORLDCORE core test environment:", sys.version.split()[0])
PY

if ! "$PYTHON" -c 'import pytest, ruff' >/dev/null 2>&1; then
    echo "Installing project development test dependencies..."
    "$PYTHON" -m pip install --disable-pip-version-check -e ".[dev]"
fi

echo "=== Compile kernel source and focused tests ==="
"$PYTHON" -m compileall -q worldcore/kernel worldcore/plugins tests

echo "=== Ruff: kernel and plugin runtime ==="
"$PYTHON" -m ruff check worldcore/kernel worldcore/plugins tests/test_kernel.py tests/test_health.py tests/test_kernel_api.py tests/test_kernel_execution.py tests/test_kernel_operations.py tests/test_kernel_resources.py tests/test_kernel_sandbox_readiness.py tests/test_kernel_store_concurrency.py tests/test_kernel_store_migrations.py tests/test_kernel_supervisor.py tests/test_kernel_worker_pool.py tests/test_kernel_worker_pool_identity.py tests/test_kernel_cgroup_exec.py tests/test_kernel_cgroup_v2.py

echo "=== WORLDCORE kernel foundation pytest ==="
"$PYTHON" -m pytest -q \
    tests/test_kernel.py \
    tests/test_health.py \
    tests/test_kernel_api.py \
    tests/test_kernel_execution.py \
    tests/test_kernel_operations.py \
    tests/test_kernel_resources.py \
    tests/test_kernel_sandbox_readiness.py \
    tests/test_kernel_store_concurrency.py \
    tests/test_kernel_store_migrations.py \
    tests/test_kernel_supervisor.py \
    tests/test_kernel_worker_pool.py \
    tests/test_kernel_worker_pool_identity.py \
    tests/test_kernel_cgroup_exec.py \
    tests/test_kernel_cgroup_v2.py

echo "=== WORLDCORE kernel foundation tests passed ==="
