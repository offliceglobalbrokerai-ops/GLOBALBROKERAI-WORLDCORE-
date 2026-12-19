#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p .githooks
git config core.hooksPath .githooks
cat > .githooks/pre-commit <<'HOOK'
#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
echo "WORLD CORE pre-commit guard"
python -m compileall -q worldcore tests
if ! command -v ruff >/dev/null 2>&1; then
  echo "BLOCKED: Ruff missing. Install project development dependencies first." >&2
  exit 1
fi
ruff check worldcore tests
HOOK
chmod +x .githooks/pre-commit
echo "Local pre-commit guard installed. Re-run after each fresh clone."
