#!/usr/bin/env python3
"""Run WORLDCORE checks locally without GitHub Actions or production access."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_check(name: str, command: list[str], *, cwd: Path = ROOT) -> dict[str, object]:
    if shutil.which(command[0]) is None:
        return {"name": name, "status": "NOT RUN", "reason": f"Missing executable: {command[0]}"}
    try:
        completed = subprocess.run(
            command, cwd=cwd, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, check=False,
        )
    except OSError as exc:
        return {"name": name, "status": "NOT RUN", "reason": str(exc)}
    return {
        "name": name,
        "status": "PASS" if completed.returncode == 0 else "FAIL",
        "returncode": completed.returncode,
        "output": completed.stdout[-12000:],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="verification-report.json")
    args = parser.parse_args()

    checks: list[dict[str, object]] = []
    checks.append(run_check("Python bytecode compilation", [sys.executable, "-m", "compileall", "-q", "worldcore", "tests"]))
    checks.append(run_check("Python dependency consistency", [sys.executable, "-m", "pip", "check"]))
    checks.append(run_check("Ruff lint", [sys.executable, "-m", "ruff", "check", "."]))
    checks.append(run_check("Full pytest suite", [sys.executable, "-m", "pytest", "-q"]))

    shell_files = ["scripts/termux/install.sh", "scripts/termux/start.sh"]
    if shutil.which("bash"):
        checks.append(run_check("Termux shell syntax", ["bash", "-n", *shell_files]))
    else:
        checks.append({"name": "Termux shell syntax", "status": "NOT RUN", "reason": "Missing executable: bash"})

    frontend = ROOT / "frontend"
    if not (frontend / "node_modules").is_dir():
        checks.append({
            "name": "Frontend production build",
            "status": "NOT RUN",
            "reason": "frontend/node_modules is missing. Install frontend dependencies locally, then rerun.",
        })
    else:
        checks.append(run_check("Frontend production build", ["npm", "run", "build"], cwd=frontend))

    report = {
        "project": "GLOBALBROKERAI-WORLDCORE",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "execution_mode": "local_only_no_github_actions",
        "production_touched": False,
        "checks": checks,
        "summary": {
            status: sum(1 for item in checks if item["status"] == status)
            for status in ("PASS", "FAIL", "NOT RUN")
        },
        "overall": (
            "PASS" if all(item["status"] == "PASS" for item in checks)
            else "FAIL" if any(item["status"] == "FAIL" for item in checks)
            else "INCOMPLETE"
        ),
    }
    report_path = ROOT / args.report
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for item in checks:
        print(f'[{item["status"]}] {item["name"]}')
        if item.get("reason"):
            print(f'  {item["reason"]}')
        if item.get("output"):
            print(str(item["output"]))
    print(f'\nOVERALL: {report["overall"]}')
    print(f'Report: {report_path.relative_to(ROOT)}')
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
