#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON_BIN=python
VENV_DIR="$ROOT/.venv-omega"
fail() { printf 'OMEGA TERMUX TEST: FAIL: %s\n' "$1" >&2; exit 1; }
command -v "$PYTHON_BIN" >/dev/null 2>&1 || fail "Python not found; run pkg install python"
command -v pkg >/dev/null 2>&1 || fail "This runner is intended for Termux"
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"; print("Python", sys.version.split()[0])' || fail "Unsupported Python version"

# Termux provides a native cryptography package. Expose it to the venv instead
# of asking pip to compile cryptography (often a costly source build on Android).
if ! "$PYTHON_BIN" -c 'import cryptography' >/dev/null 2>&1; then
    fail "Native cryptography is missing; run: pkg install python-cryptography"
fi
if [ ! -f "$VENV_DIR/pyvenv.cfg" ] || ! grep -qi 'include-system-site-packages = true' "$VENV_DIR/pyvenv.cfg"; then
    rm -rf "$VENV_DIR"
    "$PYTHON_BIN" -m venv --system-site-packages "$VENV_DIR" || fail "venv creation failed"
fi
VENV_PY="$VENV_DIR/bin/python"
"$VENV_PY" -c 'import cryptography; from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; print("cryptography", cryptography.__version__)' || fail "Termux cryptography package is not visible in the virtual environment"
"$VENV_PY" -m pip install 'pytest>=8,<10' || fail "pytest installation failed"

printf '\n== OMEGA syntax check ==\n'
"$VENV_PY" -m compileall -q worldcore/omega || fail "compileall failed"
printf '\n== OMEGA unit and security tests ==\n'
"$VENV_PY" -m pytest -q tests/test_omega_genesis.py || fail "OMEGA tests failed"
printf '\nOMEGA TERMUX TEST: PASS (targeted suite only)\n'
printf 'Full repository suite: NOT RUN by this script\n'
