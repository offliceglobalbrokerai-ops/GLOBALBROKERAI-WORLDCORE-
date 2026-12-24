#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ -z "${PREFIX:-}" ] || [ ! -d "$PREFIX" ]; then
  printf '%s\n' "This installer must be run inside Termux." >&2
  exit 1
fi

INSTALL_DIR="${WORLDCORE_HOME:-$HOME/GLOBALBROKERAI-WORLDCORE}"
REPOSITORY="https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-.git"

pkg install -y python git nodejs-lts

if [ -e "$INSTALL_DIR" ]; then
  if [ ! -d "$INSTALL_DIR/.git" ]; then
    printf 'Refusing to overwrite existing non-repository directory: %s\n' "$INSTALL_DIR" >&2
    exit 1
  fi
  printf 'Existing checkout found: %s\n' "$INSTALL_DIR"
  printf '%s\n' "No files will be overwritten. Update it separately with git pull when safe."
else
  git clone --depth 1 "$REPOSITORY" "$INSTALL_DIR"
fi

python -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/python" -m pip install --upgrade pip
"$INSTALL_DIR/.venv/bin/python" -m pip install -e "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR/data"
chmod 700 "$INSTALL_DIR/data"

printf '\nBuilding the production WORLDCORE interface...\n'
cd "$INSTALL_DIR/frontend"
npm install --no-audit --no-fund --package-lock=false
npm run build
cd "$INSTALL_DIR"

printf '\nWORLDCORE installation and frontend build completed.\n'
printf 'Start the local API with: bash "%s/scripts/termux/start.sh"\n' "$INSTALL_DIR"
printf 'Create the first Kernel operator: "%s/.venv/bin/python" "%s/scripts/bootstrap_kernel_admin.py" --database "%s/data/worldcore.sqlite3" --env-file "%s/data/kernel-admin.env"\n' "$INSTALL_DIR" "$INSTALL_DIR" "$INSTALL_DIR" "$INSTALL_DIR"
printf '%s\n' "The API binds to 127.0.0.1 only. No paid AI service is configured."
