from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from omega_world_test_x import api


def test_status_reports_fixed_acceptance_suite_and_runner():
    status = api.omega_world_test_x_status()

    assert status["software"] == "OMEGA WORLD TEST X"
    assert status["suite"] == "tests/test_omega_world_class_acceptance.py"
    assert status["suite_available"] is True
    assert status["declared_test_count"] > 0
    assert status["execution"] == "local allowlisted profile subprocess"
    stress = next(item for item in status["profiles"] if item["profile_id"] == "stress")
    assert stress["ready"] is True


def test_run_invokes_only_fixed_cli_and_returns_evidence(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["cwd"] = kwargs["cwd"]
        report_path = Path(command[command.index("--report") + 1])
        report_path.write_text(json.dumps({
            "status": "passed",
            "counts": {"passed": 10, "failed": 0},
            "tests": [],
            "limitations": ["Acceptance tests are not certification."],
        }), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="suite passed", stderr="")

    monkeypatch.setattr(api.subprocess, "run", fake_run)
    result = api.omega_world_test_x_run()

    assert captured["command"][1:4] == ["-m", "omega_world_test_x.cli", "run"]
    assert captured["command"][captured["command"].index("--profile") + 1] == "functional"
    assert captured["cwd"] == str(api._REPOSITORY_ROOT)
    assert result["report"]["status"] == "passed"
    assert result["process_exit_code"] == 0
    assert api.omega_world_test_x_latest()["report"]["status"] == "passed"


def test_run_rejects_concurrent_execution():
    assert api._RUN_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(HTTPException) as error:
            api.omega_world_test_x_run()
        assert error.value.status_code == 409
    finally:
        api._RUN_LOCK.release()


def test_unknown_profile_is_rejected_by_api():
    with pytest.raises(HTTPException) as error:
        api.omega_world_test_x_run_profile("not-a-profile")
    assert error.value.status_code == 404


def test_stress_profile_runs_only_through_the_allowlisted_cli(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        report_path = Path(command[command.index("--report") + 1])
        report_path.write_text(json.dumps({
            "status": "passed",
            "profile": "stress",
            "performance_metrics": {"workers_observed": 8, "iterations": 512},
            "counts": {"passed": 5, "failed": 0},
            "tests": [],
            "limitations": ["Registry-only stress measurement."],
        }), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="stress suite passed", stderr="")

    monkeypatch.setattr(api.subprocess, "run", fake_run)
    result = api.omega_world_test_x_run_profile("stress")

    assert captured["command"][captured["command"].index("--profile") + 1] == "stress"
    assert result["report"]["performance_metrics"]["workers_observed"] == 8
    assert result["process_exit_code"] == 0

def test_central_brain_profile_runs_only_its_allowlisted_suites(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        report_path = Path(command[command.index("--report") + 1])
        report_path.write_text(json.dumps({
            "status": "passed",
            "profile": "central_brain",
            "profile_title": "Centrální mozek OMEGA",
            "counts": {"passed": 12, "failed": 0},
            "tests": [],
            "limitations": ["The report reflects only the selected Central Brain suites."],
        }), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="central brain suites passed", stderr="")

    monkeypatch.setattr(api.subprocess, "run", fake_run)
    result = api.omega_world_test_x_run_profile("central_brain")

    assert captured["command"][captured["command"].index("--profile") + 1] == "central_brain"
    assert result["report"]["profile"] == "central_brain"
    assert result["process_exit_code"] == 0

