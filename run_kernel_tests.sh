#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "ERROR: Python interpreter '$PYTHON_BIN' was not found." >&2
  exit 2
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: WORLDCORE requires Python 3.11 or newer.")
try:
    import pytest  # noqa: F401
    import fastapi  # noqa: F401
except ImportError as exc:
    raise SystemExit(
        "ERROR: test dependencies are missing. Run: "
        "python -m pip install -e '.[dev]'"
    ) from exc
print(f"Python {sys.version.split()[0]} - test dependencies available")
PY

echo "[1/3] Compile all Python source and tests"
"$PYTHON_BIN" -m compileall -q worldcore tests

echo "[2/3] Run focused Kernel, OMEGA, sandbox and worker regressions"
"$PYTHON_BIN" -m pytest -q \
  tests/test_kernel.py \
  tests/test_kernel_api.py \
  tests/test_kernel_readiness.py \
  tests/test_kernel_atomicity.py \
  tests/test_kernel_config_audit.py \
  tests/test_kernel_hardening.py \
  tests/test_kernel_operations.py \
  tests/test_kernel_self_repair_patch.py \
  tests/test_omega.py \
  tests/test_plugin_sandbox.py \
  tests/test_plugin_sandbox_fail_closed.py \
  tests/test_plugin_archive_security.py \
  tests/test_archive.py \
  tests/test_tenant_access.py \
  tests/test_tenant_plugin_store.py \
  tests/test_tenant_plugin_runtime_policy.py \
  tests/test_tenant_plugin_packages.py \
  tests/test_organization_access.py \
  tests/test_organization_api.py \
  tests/test_task_worker.py

echo "[3/3] Run the complete repository test suite"
"$PYTHON_BIN" -m pytest -q

echo "PASS: compile, focused Kernel tests and full repository tests completed."
