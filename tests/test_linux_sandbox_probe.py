"""Unit tests for the Linux sandbox host acceptance probe."""
from __future__ import annotations

import os
import sys

import pytest

from worldcore.kernel.linux_sandbox_probe import probe_linux_sandbox


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-only probe")
def test_probe_fails_closed_when_required_host_controls_are_missing(monkeypatch, tmp_path):
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.shutil.which", lambda _: None)
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.ctypes.util.find_library", lambda _: None)
    report = probe_linux_sandbox(cgroup_root=tmp_path)
    assert report["ready"] is False
    assert {item["check"] for item in report["checks"]} >= {
        "bubblewrap_executable", "libseccomp", "cgroup_v2_controllers",
    }
    assert not all(item["passed"] for item in report["checks"])


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-only probe")
def test_probe_reports_missing_cgroup_root_as_blocker(monkeypatch):
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.shutil.which", lambda _: None)
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.ctypes.util.find_library", lambda _: None)
    report = probe_linux_sandbox()
    check = next(item for item in report["checks"] if item["check"] == "cgroup_v2_controllers")
    assert check["passed"] is False
    assert "not configured" in check["detail"]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-only probe")
def test_probe_cgroup_controller_check_requires_all_three(tmp_path, monkeypatch):
    (tmp_path / "cgroup.controllers").write_text("cpu memory")
    (tmp_path / "cgroup.subtree_control").write_text("cpu memory")
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.shutil.which", lambda _: None)
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.ctypes.util.find_library", lambda _: None)
    report = probe_linux_sandbox(cgroup_root=tmp_path)
    check = next(item for item in report["checks"] if item["check"] == "cgroup_v2_controllers")
    assert check["passed"] is False
    assert "missing or not enabled" in check["detail"]


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-only probe")
def test_probe_cgroup_controller_check_accepts_required_files(tmp_path, monkeypatch):
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    (tmp_path / "cgroup.subtree_control").write_text("cpu memory pids")
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.shutil.which", lambda _: None)
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.ctypes.util.find_library", lambda _: None)
    report = probe_linux_sandbox(cgroup_root=tmp_path)
    check = next(item for item in report["checks"] if item["check"] == "cgroup_v2_controllers")
    assert check["passed"] is True


def test_probe_does_not_claim_ready_on_non_linux(monkeypatch):
    monkeypatch.setattr("worldcore.kernel.linux_sandbox_probe.sys.platform", "win32")
    report = probe_linux_sandbox()
    assert report["ready"] is False
    assert report["checks"] == [{
        "check": "linux_host", "passed": False, "detail": "Linux is required",
    }]
