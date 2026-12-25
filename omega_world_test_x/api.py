"""Local API for OMEGA WORLD TEST X allowlisted test profiles.

The runner invokes only repository-owned test suites selected by a fixed
profile allowlist. It never accepts shell commands, test paths, Python
expressions, or arbitrary process arguments.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from omega_world_test_x.profiles import PROFILES, describe_profiles, suite_paths

router = APIRouter(tags=["omega-world-test-x"])
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_ACCEPTANCE_SUITE = _REPOSITORY_ROOT / "tests" / "test_omega_world_class_acceptance.py"
_RUN_LOCK = threading.Lock()
_LATEST_REPORT: dict[str, Any] | None = None


@router.get("/omega-world-test-x/status")
def omega_world_test_x_status() -> dict[str, Any]:
    """Report runner availability and readiness of the allowlisted profiles."""
    suite_available = _ACCEPTANCE_SUITE.is_file()
    pytest_available = importlib.util.find_spec("pytest") is not None
    test_count = 0
    if suite_available:
        test_count = sum(
            1 for line in _ACCEPTANCE_SUITE.read_text(encoding="utf-8").splitlines()
            if line.lstrip().startswith("def test_")
        )
    return {
        "software": "OMEGA WORLD TEST X",
        "suite": "tests/test_omega_world_class_acceptance.py",
        "suite_available": suite_available,
        "runner_available": pytest_available,
        "declared_test_count": test_count,
        "ready": suite_available and pytest_available,
        "execution": "local allowlisted profile subprocess",
        "latest_report_available": _LATEST_REPORT is not None,
        "profiles": describe_profiles(_REPOSITORY_ROOT / "tests"),
    }


@router.get("/omega-world-test-x/latest")
def omega_world_test_x_latest() -> dict[str, Any]:
    """Return the most recent report from this running API process."""
    if _LATEST_REPORT is None:
        raise HTTPException(status_code=404, detail="No OMEGA WORLD TEST X report has been generated yet")
    return {"report": _LATEST_REPORT}


def _execute_profile(profile_id: str) -> dict[str, Any]:
    """Run only the repository-owned suites for one allowlisted profile and return evidence."""
    global _LATEST_REPORT
    try:
        suite_paths(profile_id, _REPOSITORY_ROOT / "tests")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if importlib.util.find_spec("pytest") is None:
        raise HTTPException(status_code=503, detail="pytest is unavailable; install the project dev dependencies")
    if not _RUN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="An OMEGA WORLD TEST X run is already in progress")
    try:
        with tempfile.TemporaryDirectory(prefix="omega-world-test-x-") as temp_dir:
            report_path = Path(temp_dir) / "acceptance-report.json"
            command = [
                sys.executable, "-m", "omega_world_test_x.cli", "run",
                "--repo-root", str(_REPOSITORY_ROOT),
                "--profile", profile_id,
                "--report", str(report_path),
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=str(_REPOSITORY_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=900,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(status_code=504, detail="OMEGA acceptance run exceeded the 15-minute limit") from exc
            if not report_path.is_file():
                detail = (completed.stderr or completed.stdout or "Runner did not produce a report")[-4000:]
                raise HTTPException(status_code=500, detail=detail)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            _LATEST_REPORT = report
            return {
                "profile": profile_id,
                "report": report,
                "process_exit_code": completed.returncode,
                "stdout": completed.stdout[-8000:],
                "stderr": completed.stderr[-8000:],
            }
    finally:
        _RUN_LOCK.release()


@router.post("/omega-world-test-x/run")
def omega_world_test_x_run() -> dict[str, Any]:
    """Run the default functional acceptance profile."""
    return _execute_profile("functional")


@router.post("/omega-world-test-x/run/{profile_id}")
def omega_world_test_x_run_profile(profile_id: str) -> dict[str, Any]:
    """Run one allowlisted OMEGA test profile."""
    if profile_id not in PROFILES:
        raise HTTPException(status_code=404, detail="Unknown OMEGA WORLD TEST X profile")
    return _execute_profile(profile_id)
