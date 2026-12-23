#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python -m pip install -e '.[kernel-desktop-build]'
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GLOBALBROKERAI-Kernel-Core worldcore/kernel_product/desktop.py
printf '\nBuild complete: %s\n' "$ROOT/dist/GLOBALBROKERAI-Kernel-Core"
