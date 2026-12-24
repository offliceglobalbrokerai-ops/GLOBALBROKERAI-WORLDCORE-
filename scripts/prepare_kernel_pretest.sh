#!/usr/bin/env bash
# Build an isolated, local-only kernel pre-test environment. No GitHub Actions.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VENV="${WORLDCORE_PRETEST_VENV:-$ROOT/.venv-kernel-pretest}"

command -v "$PYTHON" >/dev/null 2>&1 || {
  echo "ERROR: Python 3.11+ is required." >&2
  exit 2
}
"$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' || {
  echo "ERROR: Python 3.11+ is required." >&2
  exit 2
}

if [ ! -x "$VENV/bin/python" ]; then
  if [ -e "$VENV" ]; then
    echo "ERROR: $VENV exists but is not a usable virtual environment; inspect it manually." >&2
    exit 2
  fi
  "$PYTHON" -m venv "$VENV"
fi

"$VENV/bin/python" - <<'PY'
from pathlib import Path
import sys
cfg = Path(sys.prefix) / "pyvenv.cfg"
text = cfg.read_text(encoding="utf-8").lower()
if "include-system-site-packages = true" in text:
    raise SystemExit(
        "ERROR: pre-test venv inherits global packages. Create a fresh isolated venv."
    )
if sys.prefix == sys.base_prefix:
    raise SystemExit("ERROR: Python is not running inside a virtual environment.")
print(f"Pre-test interpreter: {sys.executable}")
print(f"Python: {sys.version.split()[0]}")
print(f"Virtual environment: {sys.prefix}")
PY

echo "== Install declared runtime and development dependencies =="
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -e ".[dev]"

echo "== Verify dependency versions and import origins =="
"$VENV/bin/python" - <<'PY'
from importlib.metadata import version
from pathlib import Path
import fastapi, httpx, pydantic, sys

for package in ("fastapi", "httpx", "pydantic", "pytest", "ruff"):
    print(f"{package}=={version(package)}")
print(f"FastAPI import: {Path(fastapi.__file__).resolve()}")
print(f"HTTPX import: {Path(httpx.__file__).resolve()}")
print(f"Pydantic import: {Path(pydantic.__file__).resolve()}")
if int(pydantic.__version__.split(".", 1)[0]) < 2:
    raise SystemExit("ERROR: Pydantic 2 is required; global Pydantic 1 is not supported.")
for module in (fastapi, httpx, pydantic):
    if Path(module.__file__).resolve().is_relative_to(Path(sys.base_prefix).resolve()):
        raise SystemExit("ERROR: a dependency is being imported from the base Python installation.")
PY

echo "== Compile kernel and tests =="
"$VENV/bin/python" -m compileall -q worldcore tests

echo "== Kernel, worker, sandbox, plugin and tenant security tests =="
"$VENV/bin/python" -m pytest -q \
  tests/test_kernel.py \
  tests/test_kernel_core_lifecycle.py \
  tests/test_kernel_core_consistency.py \
  tests/test_kernel_api.py \
  tests/test_kernel_cgroup_exec.py \
  tests/test_kernel_cgroup_v2.py \
  tests/test_kernel_execution.py \
  tests/test_kernel_execution_payload_limits.py \
  tests/test_kernel_operations.py \
  tests/test_kernel_prioritization.py \
  tests/test_kernel_registry_restore.py \
  tests/test_kernel_repair_planner.py \
  tests/test_kernel_runtime_concurrency.py \
  tests/test_kernel_runtime_read_consistency.py \
  tests/test_kernel_self_doctor.py \
  tests/test_kernel_licensing.py \
  tests/test_kernel_license_store.py \
  tests/test_kernel_license_entitlements.py \
  tests/test_kernel_license_issuer.py \
  tests/test_kernel_license_revocation.py \
  tests/test_kernel_license_revocation_runtime.py \
  tests/test_kernel_resources.py \
  tests/test_kernel_sandbox_readiness.py \
  tests/test_kernel_store_concurrency.py \
  tests/test_kernel_store_migrations.py \
  tests/test_kernel_supervisor.py \
  tests/test_kernel_worker_pool.py \
  tests/test_kernel_worker_pool_identity.py \
  tests/test_linux_filesystem.py \
  tests/test_linux_namespaces.py \
  tests/test_linux_sandbox_launcher.py \
  tests/test_linux_sandbox_probe.py \
  tests/test_linux_sandbox_profile.py \
  tests/test_linux_seccomp.py \
  tests/test_linux_seccomp_exec.py \
  tests/test_plugin_archive_security.py \
  tests/test_plugin_packages.py \
  tests/test_plugin_publisher_trust.py \
  tests/test_plugin_resolver.py \
  tests/test_plugin_sandbox.py \
  tests/test_sandbox_cgroup_memory.py \
  tests/test_tenant_plugin_packages.py \
  tests/test_tenant_plugin_runtime_policy.py \
  tests/test_tenant_plugin_store.py

echo "== Ruff checks for kernel and security boundary =="
"$VENV/bin/ruff" check worldcore/app.py worldcore/kernel worldcore/plugins tools/kernel_license_issuer.py tests/test_kernel*.py tests/test_linux*.py tests/test_plugin*.py tests/test_tenant_plugin*.py

echo "== Complete repository test suite =="
"$VENV/bin/python" -m pytest -q

echo "PRE-TEST VALIDATION PASSED"
echo "Record this exact commit, OS/device, Python and dependency versions, and full output."
echo "This local test result is not a sandbox security certification or licensing approval."
