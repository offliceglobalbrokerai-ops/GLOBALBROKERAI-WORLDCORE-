#!/data/data/com.termux/files/usr/bin/bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON_BIN=python
VENV_DIR="$ROOT/.venv-omega"
fail() { printf 'OMEGA TERMUX TEST: FAIL: %s\n' "$1" >&2; exit 1; }
command -v "$PYTHON_BIN" >/dev/null 2>&1 || fail "Python not found; run pkg install python"
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"; print("Python", sys.version.split()[0])' || fail "Unsupported Python version"
if [ ! -x "$VENV_DIR/bin/python" ]; then "$PYTHON_BIN" -m venv "$VENV_DIR" || fail "venv creation failed"; fi
VENV_PY="$VENV_DIR/bin/python"
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install 'pytest>=8,<10' 'cryptography>=42,<47'
printf '\n== OMEGA syntax check ==\n'
"$VENV_PY" -m compileall -q worldcore/omega || fail "compileall failed"
printf '\n== OMEGA unit and security tests ==\n'
"$VENV_PY" -m pytest -q tests/test_omega_genesis.py || fail "OMEGA tests failed"
printf '\nOMEGA TERMUX TEST: PASS (targeted suite only)\n'
printf 'Full repository suite: NOT RUN by this script\n'
