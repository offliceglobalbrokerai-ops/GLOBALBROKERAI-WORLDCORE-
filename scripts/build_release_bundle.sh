#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
NODE="${NODE:-node}"
NPM="${NPM:-npm}"
OUTPUT_DIR="${OUTPUT_DIR:-$ROOT/dist/releases}"
RUN_TESTS="${RUN_TESTS:-1}"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
command -v "$PYTHON" >/dev/null 2>&1 || fail "Python interpreter '$PYTHON' not found."
command -v "$NODE" >/dev/null 2>&1 || fail "Node.js executable '$NODE' not found."
command -v "$NPM" >/dev/null 2>&1 || fail "npm executable '$NPM' not found."
command -v tar >/dev/null 2>&1 || fail "tar is required to create the release archive."
command -v sha256sum >/dev/null 2>&1 || fail "sha256sum is required to verify the release archive."

"$PYTHON" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("WORLDCORE requires Python 3.11 or newer.")
print("Python:", sys.version.split()[0])
PY
"$NODE" --version
"$NPM" --version

if [[ "$RUN_TESTS" == "1" ]]; then
  echo "=== Running backend verification (no GitHub Actions) ==="
  (cd "$ROOT" && PYTHON="$PYTHON" bash scripts/verify_local.sh)
else
  echo "WARNING: RUN_TESTS=0; this bundle is NOT test-verified." >&2
fi

VERSION="$("$PYTHON" - "$ROOT/pyproject.toml" <<'PY'
import pathlib, sys, tomllib
data = tomllib.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
print(data["project"]["version"])
PY
)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="globalbrokerai-worldcore-$VERSION-$STAMP"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/$NAME"
mkdir -p "$STAGE/backend" "$STAGE/frontend" "$STAGE/docs" "$STAGE/scripts/release"

echo "=== Building Python wheel ==="
"$PYTHON" -m pip wheel --disable-pip-version-check --no-deps --wheel-dir "$STAGE/backend" "$ROOT"

echo "=== Building React frontend ==="
(
  cd "$ROOT/frontend"
  "$NPM" install --no-audit --no-fund --package-lock=false
  "$NPM" run build
)
cp -R "$ROOT/frontend/dist/." "$STAGE/frontend/"

echo "=== Verifying production frontend assets ==="
"$PYTHON" - "$STAGE/frontend" <<'PY'
from html.parser import HTMLParser
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
index = root / "index.html"
if not index.is_file():
    raise SystemExit("Frontend build did not produce index.html")

class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"src", "href"} and value and value.startswith("/") and not value.startswith("//"):
                self.assets.append(value.split("?", 1)[0].split("#", 1)[0])

parser = AssetParser()
parser.feed(index.read_text(encoding="utf-8"))
for asset in parser.assets:
    target = (root / asset.lstrip("/")).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise SystemExit(f"Frontend build references a missing or unsafe asset: {asset}")
print(f"Verified index.html and {len(parser.assets)} local asset references.")
PY

cp "$ROOT/README.md" "$ROOT/LICENSE" "$STAGE/"
cp "$ROOT/pyproject.toml" "$STAGE/"
cp "$ROOT/docs/TERMUX.md" "$ROOT/docs/ARCHITECTURE.md" "$ROOT/docs/RELEASE_AND_SECURITY_GATES.md" "$ROOT/docs/INSTALLING_RELEASE.md" "$STAGE/docs/"
cp "$ROOT/scripts/release/install.sh" "$ROOT/scripts/release/start.sh" "$STAGE/scripts/release/"
cp "$ROOT/scripts/bootstrap_kernel_admin.py" "$STAGE/scripts/"
cat > "$STAGE/BUILD-INFO.txt" <<INFO
Product: GLOBALBROKERAI – WORLD CORE X
Version: $VERSION
Build UTC: $STAMP
Backend: Python wheel
Frontend: Vite production build
Backend tests: $([[ "$RUN_TESTS" == "1" ]] && echo "executed by scripts/verify_local.sh" || echo "SKIPPED")
GitHub Actions: not used
Scope: local installation/deployment bundle; not a production certification.
INFO

(
  cd "$WORK"
  "$PYTHON" - "$NAME" <<'PY'
import hashlib, pathlib, sys
root = pathlib.Path(sys.argv[1])
lines = []
for path in sorted(p for p in root.rglob("*") if p.is_file()):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    lines.append(f"{digest}  {path.relative_to(root)}")
(root / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
  tar -czf "$NAME.tar.gz" "$NAME"
)
mkdir -p "$OUTPUT_DIR"
cp "$WORK/$NAME.tar.gz" "$OUTPUT_DIR/"
printf '\nRelease bundle created: %s/%s.tar.gz\n' "$OUTPUT_DIR" "$NAME"
printf 'SHA-256: '
sha256sum "$OUTPUT_DIR/$NAME.tar.gz" | awk '{print $1}'
