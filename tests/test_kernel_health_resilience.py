"""Regression tests for resilient, fail-closed kernel health reporting."""
import pytest

from worldcore.kernel import Kernel


@pytest.mark.parametrize(
    ("target", "method", "check"),
    [
        ("kernel", "list_modules", "module_registry"),
        ("kernel", "list_capabilities", "capability_grants"),
        ("events", "subscriber_count", "event_bus"),
        ("resources", "snapshot", "resource_accounting"),
        ("kernel", "audit_integrity", "audit_chain"),
        ("store", "integrity_check", "sqlite"),
    ],
)
def test_health_report_survives_individual_subsystem_failures(
    tmp_path, monkeypatch, target, method, check
):
    kernel = Kernel(tmp_path / f"health-{check}.sqlite3")
    owner = kernel if target == "kernel" else getattr(kernel, target)

    def fail(*_args, **_kwargs):
        raise OSError("private diagnostic detail must not leak")

    monkeypatch.setattr(owner, method, fail)
    report = kernel.health.report()

    assert report["status"] == "degraded"
    assert report["ok"] is False
    assert report["checks"][check]["ok"] is False
    assert report["checks"][check]["error"] == "OSError"
    assert "private diagnostic detail" not in repr(report)


def test_health_report_keeps_independent_checks_after_registry_failure(
    tmp_path, monkeypatch
):
    kernel = Kernel(tmp_path / "health-independent.sqlite3")

    def fail(*_args, **_kwargs):
        raise OSError("registry unavailable")

    monkeypatch.setattr(kernel, "list_modules", fail)
    report = kernel.health.report()

    assert report["checks"]["module_registry"]["ok"] is False
    assert report["checks"]["sqlite"]["ok"] is True
    assert report["checks"]["audit_chain"]["ok"] is True
    assert report["checks"]["module_dependencies"]["reason"] == (
        "module_registry_unavailable"
    )


def test_metadata_only_kernel_is_healthy_but_plugin_execution_is_not_ready(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", raising=False)
    kernel = Kernel(tmp_path / "health-metadata-only.sqlite3")

    report = kernel.health.report()

    assert report["status"] == "healthy"
    assert report["ok"] is True
    assert report["checks"]["execution"]["ok"] is False
    assert report["checks"]["execution"]["mode"] == "metadata_only"
