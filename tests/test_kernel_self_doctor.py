"""Tests for the read-only Kernel Self-Doctor."""
from worldcore.kernel import Kernel
from worldcore.kernel.self_doctor import KernelSelfDoctor


def test_self_doctor_reports_healthy_kernel_without_mutating_state(tmp_path):
    kernel = Kernel(tmp_path / "self-doctor.sqlite3")
    kernel.register_module("doctor_sample", "1.0.0")
    before_events = kernel.list_events()
    before_audit = kernel.list_audit()

    report = KernelSelfDoctor(kernel).diagnose()

    assert report["component"] == "kernel-self-doctor"
    assert report["read_only"] is True
    assert report["status"] in {"healthy", "advisory"}
    assert report["summary"]["checks"] >= 1
    assert kernel.list_events() == before_events
    assert kernel.list_audit() == before_audit


def test_self_doctor_prioritizes_failed_database_and_audit_checks(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "self-doctor-failures.sqlite3")
    monkeypatch.setattr(
        kernel.health,
        "report",
        lambda: {
            "status": "degraded",
            "ok": False,
            "checks": {
                "sqlite": {"ok": False, "integrity": "database disk image is malformed"},
                "audit_chain": {"ok": False, "error": "hash_mismatch"},
            },
        },
    )

    report = KernelSelfDoctor(kernel).diagnose()

    assert report["status"] == "attention_required"
    assert report["summary"]["critical"] == 2
    assert {item["check"] for item in report["findings"]} == {"sqlite", "audit_chain"}
    assert [item["priority"] for item in report["findings"]] == ["P0", "P0"]
    assert [item["priority_rank"] for item in report["findings"]] == [1, 2]
    assert report["priority_summary"]["counts"]["P0"] == 2
    assert report["priority_summary"]["model"] == "fixed-severity-v1"
    assert all(item["automatic_repair"] is False for item in report["findings"])


def test_self_doctor_treats_metadata_only_execution_as_advisory(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "self-doctor-metadata.sqlite3")
    monkeypatch.setattr(
        kernel.health,
        "report",
        lambda: {
            "status": "healthy",
            "ok": True,
            "checks": {
                "sqlite": {"ok": True},
                "execution": {
                    "ok": False,
                    "mode": "metadata_only",
                    "reason": "launcher_missing_or_invalid",
                    "os_isolation_verified": False,
                },
            },
        },
    )

    report = KernelSelfDoctor(kernel).diagnose()

    assert report["status"] == "advisory"
    assert report["ok"] is True
    assert report["summary"]["info"] == 1
    assert report["findings"][0]["check"] == "execution"
    assert report["findings"][0]["priority"] == "P4"
    assert report["priority_summary"]["counts"]["P4"] == 1


def test_self_doctor_handles_health_monitor_exception(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "self-doctor-exception.sqlite3")

    def fail():
        raise OSError("private database path must not be echoed")

    monkeypatch.setattr(kernel.health, "report", fail)
    report = KernelSelfDoctor(kernel).diagnose()

    assert report["status"] == "diagnostic_error"
    assert report["summary"]["critical"] == 1
    assert report["findings"][0]["evidence"] == {"error_type": "OSError"}
    assert report["findings"][0]["priority"] == "P0"
    assert report["findings"][0]["evidence_status"] == "partial"
    assert "private database path" not in str(report)


def test_self_doctor_handles_malformed_check_results(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "self-doctor-malformed.sqlite3")
    monkeypatch.setattr(
        kernel.health,
        "report",
        lambda: {"checks": {"unexpected": "not-a-check-object"}},
    )

    report = KernelSelfDoctor(kernel).diagnose()

    assert report["status"] == "attention_required"
    assert report["summary"]["high"] == 1
    assert report["findings"][0]["check"] == "unexpected"
