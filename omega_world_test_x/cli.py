"""Execute OMEGA acceptance suites and produce auditable JSON reports."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from omega_world_test_x.profiles import PROFILES, suite_paths


class _ResultCollector:
    def __init__(self) -> None:
        self.tests: list[dict[str, Any]] = []

    def pytest_runtest_logreport(self, report) -> None:
        if report.when not in {"call", "setup"}:
            return
        if report.when == "setup" and report.passed:
            return
        self.tests.append({
            "nodeid": report.nodeid,
            "phase": report.when,
            "outcome": report.outcome,
            "duration_seconds": round(float(report.duration), 6),
            "message": str(getattr(report, "longrepr", ""))[:12000]
            if report.failed else "",
        })


def run_acceptance(repo_root: Path, report_path: Path, profile_id: str = "functional") -> int:
    try:
        import pytest
    except ImportError:
        print("pytest is required. Install with: pip install -e '.[dev]'", file=sys.stderr)
        return 2

    root = repo_root.resolve()
    tests_dir = root / "tests"
    try:
        suites = suite_paths(profile_id, tests_dir)
    except (ValueError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    sys.path.insert(0, str(root))
    collector = _ResultCollector()
    started = datetime.now(timezone.utc)
    exit_code = int(pytest.main(
        [*(str(suite) for suite in suites), "-q", "-ra"],
        plugins=[collector],
    ))
    finished = datetime.now(timezone.utc)

    counts = {
        outcome: sum(1 for item in collector.tests if item["outcome"] == outcome)
        for outcome in ("passed", "failed", "skipped", "xfailed", "xpassed")
    }
    performance_metrics = None
    if profile_id == "stress" and exit_code == 0:
        from omega_world_test_x.stress import run_registry_stress
        from worldcore.omega_function_registry import OmegaFunctionRegistry

        performance_metrics = run_registry_stress(OmegaFunctionRegistry())

    report = {
        "software": "OMEGA WORLD TEST X",
        "report_schema": "1.0",
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "duration_seconds": round((finished - started).total_seconds(), 3),
        "repository": str(root),
        "profile": profile_id,
        "profile_title": PROFILES[profile_id]["title"],
        "suites": [str(suite.relative_to(root)) for suite in suites],
        "pytest_exit_code": exit_code,
        "status": "passed" if exit_code == 0 else "failed",
        "counts": counts,
        "collected_result_count": len(collector.tests),
        "tests": collector.tests,
        "performance_metrics": performance_metrics,
        "limitations": [
            "A passing acceptance suite is not a security certification.",
            "Unconfigured external providers are not tested as live services.",
            "The stress profile measures bounded read-only registry lookups only; it is not a full-system capacity test.",
            "Destructive fault-injection campaigns are not included.",
        ],
    }
    destination = report_path.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"OMEGA WORLD TEST X: {report['status'].upper()}")
    print(f"Results: {counts}")
    print(f"Report: {destination}")
    return 0 if exit_code == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="omega-world-test-x",
        description="Run OMEGA acceptance tests and generate an evidence report.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run the OMEGA acceptance suite")
    run_parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    run_parser.add_argument(
        "--profile", choices=sorted(PROFILES), default="functional",
        help="Run one allowlisted test profile",
    )
    run_parser.add_argument(
        "--report", type=Path, default=Path("omega-world-test-report.json")
    )
    args = parser.parse_args()
    if args.command == "run":
        raise SystemExit(run_acceptance(args.repo_root, args.report, args.profile))


if __name__ == "__main__":
    main()
