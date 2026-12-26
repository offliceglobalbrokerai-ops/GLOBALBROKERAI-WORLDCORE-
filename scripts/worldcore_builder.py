#!/usr/bin/env python3
"""Safe, local-first build coordinator for GLOBALBROKERAI WORLD CORE X.

Default mode is read-only planning. Use --execute to run allow-listed checks/builds.
Dependency installation is separately opt-in with --install-deps.
This tool never fetches, merges, pushes, deletes, resets, or executes plugin packages.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT_VERSION = "1.0.0"


def command_exists(name: str) -> bool:
    return shutil.which(name) is not None


def run_step(name: str, command: list[str], cwd: Path = ROOT) -> dict[str, Any]:
    started = time.monotonic()
    print(f"\n[RUN] {name}: {' '.join(command)}", flush=True)
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=1800,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        output = completed.stdout[-12000:]
        print(output, end="" if output.endswith("\n") or not output else "\n")
        status = "passed" if completed.returncode == 0 else "failed"
        return {
            "name": name,
            "status": status,
            "returncode": completed.returncode,
            "duration_seconds": round(time.monotonic() - started, 2),
            "output_tail": output,
        }
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        print(f"[TIMEOUT] {name}")
        return {"name": name, "status": "timeout", "duration_seconds": round(time.monotonic() - started, 2), "output_tail": output[-12000:]}
    except OSError as exc:
        print(f"[ERROR] {name}: {exc}")
        return {"name": name, "status": "error", "error": str(exc)}


def git_info() -> dict[str, Any]:
    if not command_exists("git") or not (ROOT / ".git").exists():
        return {"available": False, "reason": "Git repository metadata not available"}
    def read(args: list[str]) -> str:
        result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=False)
        return result.stdout.strip() if result.returncode == 0 else ""
    return {
        "available": True,
        "branch": read(["branch", "--show-current"]),
        "commit": read(["rev-parse", "HEAD"]),
        "working_tree": "clean" if not read(["status", "--porcelain"]) else "has_uncommitted_changes",
        "branches": read(["branch", "--all", "--format=%(refname:short)"]).splitlines(),
        "submodules": read(["submodule", "status"]).splitlines(),
    }


def discover() -> dict[str, Any]:
    frontend = ROOT / "frontend"
    package_json = frontend / "package.json"
    frontend_config: dict[str, Any] = {"present": package_json.is_file()}
    if package_json.is_file():
        try:
            package = json.loads(package_json.read_text(encoding="utf-8"))
            frontend_config.update({
                "package_manager_lock": "package-lock.json" if (frontend / "package-lock.json").is_file() else None,
                "build_script": package.get("scripts", {}).get("build"),
                "dependencies_installed": (frontend / "node_modules").is_dir(),
            })
        except (OSError, json.JSONDecodeError) as exc:
            frontend_config["error"] = str(exc)
    return {
        "python": sys.version.split()[0],
        "python_project": (ROOT / "pyproject.toml").is_file(),
        "tests_directory": (ROOT / "tests").is_dir(),
        "worldcore_package": (ROOT / "worldcore").is_dir(),
        "frontend": frontend_config,
        "git": git_info(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect, validate and build WORLD CORE X safely.")
    parser.add_argument("--execute", action="store_true", help="Run the discovered local checks and builds.")
    parser.add_argument("--install-deps", action="store_true", help="Explicitly install Python and locked frontend dependencies.")
    parser.add_argument("--report", type=Path, help="Write a JSON report to this path.")
    args = parser.parse_args()

    if args.install_deps and not args.execute:
        parser.error("--install-deps requires --execute")

    inventory = discover()
    print("GLOBALBROKERAI — WORLD CORE AUTO BUILDER X")
    print("=" * 54)
    print(f"Repository: {ROOT}")
    print(f"Python: {inventory['python']}")
    print(f"Git branch: {inventory['git'].get('branch', 'unknown')}")
    print(f"Working tree: {inventory['git'].get('working_tree', 'unknown')}")
    print(f"Known local branches: {len(inventory['git'].get('branches', []))}")
    print(f"Submodules registered: {len(inventory['git'].get('submodules', []))}")
    print(f"Frontend present: {inventory['frontend']['present']}")
    print()

    steps: list[dict[str, Any]] = []
    plan: list[str] = []

    if not inventory["python_project"]:
        plan.append("BLOCKED: pyproject.toml is missing; Python project cannot be built.")
    else:
        if args.install_deps:
            plan.append("Install Python development dependencies (explicitly requested).")
            steps.append({"name": "Install Python dependencies", "command": [sys.executable, "-m", "pip", "install", "-e", ".[dev]"]})
        plan.append("Compile Python packages and tests.")
        steps.append({"name": "Python compile check", "command": [sys.executable, "-m", "compileall", "-q", "worldcore", "tests"]})
        if command_exists("pytest") or args.install_deps:
            plan.append("Run the repository pytest suite.")
            steps.append({"name": "Pytest", "command": [sys.executable, "-m", "pytest", "-q"]})
        else:
            plan.append("SKIP: pytest is not installed; use --install-deps to install project development tools.")
        if command_exists("ruff") or args.install_deps:
            plan.append("Run Ruff static checks.")
            steps.append({"name": "Ruff", "command": [sys.executable, "-m", "ruff", "check", "."]})
        else:
            plan.append("SKIP: Ruff is not installed; use --install-deps to install project development tools.")

    frontend = inventory["frontend"]
    if frontend["present"] and frontend.get("build_script"):
        if args.install_deps and frontend.get("package_manager_lock") == "package-lock.json":
            plan.append("Install exact frontend dependencies from package-lock.json.")
            steps.append({"name": "Frontend npm ci", "command": ["npm", "ci"], "cwd": ROOT / "frontend"})
        elif args.install_deps and not frontend.get("package_manager_lock"):
            plan.append("BLOCKED: --install-deps requested but package-lock.json is missing; refusing a non-reproducible npm install.")
        if not command_exists("npm"):
            plan.append("BLOCKED: npm is unavailable; frontend build cannot run here.")
        elif frontend.get("dependencies_installed") or (args.install_deps and frontend.get("package_manager_lock") == "package-lock.json"):
            plan.append("Build the React/TypeScript frontend.")
            steps.append({"name": "Frontend build", "command": ["npm", "run", "build"], "cwd": ROOT / "frontend"})
        else:
            plan.append("SKIP: frontend node_modules is absent; rerun with --execute --install-deps on a trusted network.")
    else:
        plan.append("INFO: no frontend package.json found.")

    plan.extend([
        "No GitHub Actions are created or invoked.",
        "No source branches or submodules are merged, deleted, rewritten or fetched.",
        "No plugin archives or downloaded project scripts are executed.",
        "A successful local build does not certify production readiness or global legal/security compliance.",
    ])

    print("BUILD PLAN")
    for item in plan:
        print(f" • {item}")

    if not args.execute:
        print("\nPLAN ONLY — no build commands were executed. Add --execute to run the listed checks.")
        report = {"schema_version": REPORT_VERSION, "mode": "plan", "inventory": inventory, "plan": plan, "steps": []}
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(f"Report: {args.report}")
        return 0

    print("\nEXECUTION")
    for index, step in enumerate(steps):
        result = run_step(step["name"], step["command"], step.get("cwd", ROOT))
        steps[index] = result
        if result["status"] != "passed":
            print(f"\nSTOP: {step['name']} did not pass. Remaining steps were not run.")
            break

    executed = [step for step in steps if "status" in step]
    failed = any(step.get("status") != "passed" for step in executed)
    completed = len(executed) == len(steps) and all(step.get("status") == "passed" for step in executed) and bool(steps)
    status = "failed" if failed else ("passed" if completed else "no_checks_available")
    report = {
        "schema_version": REPORT_VERSION,
        "mode": "execute",
        "status": status,
        "inventory": inventory,
        "plan": plan,
        "steps": steps,
        "finished_at_epoch": int(time.time()),
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nReport: {args.report}")
    print(f"\nFINAL STATUS: {status.upper()}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
