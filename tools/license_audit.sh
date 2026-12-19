#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
STRICT=0
[[ "${1:-}" == "--strict" ]] && STRICT=1
if ! command -v pip-licenses >/dev/null 2>&1; then
  echo "pip-licenses missing; install explicitly: python -m pip install pip-licenses" >&2
  exit 2
fi
mkdir -p reports
pip-licenses --format=json > reports/dependency-licenses.json
pip-licenses --format=plain-vertical > reports/dependency-licenses.txt
python - reports/dependency-licenses.json "$STRICT" <<'PY'
import json, re, sys
from pathlib import Path
items=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
strict=sys.argv[2]=="1"
unknown=[]; review=[]
for item in items:
    name=str(item.get("Name", item.get("name", "unknown")))
    lic=str(item.get("License", item.get("license", ""))).strip()
    if not lic or re.search(r"^(unknown|n/?a|none)$", lic, re.I): unknown.append(name)
    if re.search(r"AGPL|SSPL|Commons Clause|Proprietary|Commercial", lic, re.I): review.append((name,lic))
print(f"Packages inventoried: {len(items)}")
if unknown:
    print("UNKNOWN LICENSE METADATA:")
    for name in unknown: print(f"  - {name}")
if review:
    print("REQUIRES HUMAN LICENSE COMPATIBILITY REVIEW:")
    for name,lic in review: print(f"  - {name}: {lic}")
if strict and (unknown or review):
    print("STRICT LICENSE AUDIT FAILED; resolve metadata and obtain human legal review.")
    raise SystemExit(1)
print("Inventory generated; this is not legal advice or certification.")
PY
