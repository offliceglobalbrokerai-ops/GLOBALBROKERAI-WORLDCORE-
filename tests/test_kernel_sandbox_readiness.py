import json

from worldcore.kernel.health import _sandbox_execution_readiness


def test_sandbox_readiness_is_not_granted_by_launcher_configuration():
    report = _sandbox_execution_readiness(json.dumps(["/usr/local/bin/reviewed-wrapper"]))
    assert report["ok"] is False
    assert report["mode"] == "external_launcher_unverified"
    assert report["sandbox_launcher_configured"] is True
    assert report["sandbox_launcher_config_valid"] is True
    assert report["os_isolation_verified"] is False
    assert report["cpu_memory_enforcement_verified"] is False


def test_sandbox_readiness_reports_missing_launcher_as_disabled():
    report = _sandbox_execution_readiness("")
    assert report["ok"] is False
    assert report["mode"] == "disabled"
    assert report["reason"] == "launcher_missing_or_invalid"


def test_sandbox_readiness_rejects_malformed_launcher_configuration():
    report = _sandbox_execution_readiness('{"not":"an argv array"}')
    assert report["sandbox_launcher_config_valid"] is False
    assert report["mode"] == "disabled"


def test_sandbox_readiness_does_not_claim_windows_tree_containment():
    report = _sandbox_execution_readiness(json.dumps(["wrapper"]), platform="nt")
    assert report["process_tree_containment"] == "not_provided"


def test_sandbox_readiness_reports_operator_review_separately(monkeypatch):
    monkeypatch.setenv(
        "WORLDCORE_PLUGIN_SANDBOX_LAUNCHER",
        json.dumps(["/usr/local/bin/reviewed-wrapper"]),
    )
    monkeypatch.setenv("WORLDCORE_PLUGIN_SANDBOX_REVIEWED", "true")
    report = _sandbox_execution_readiness(
        json.dumps(["/usr/local/bin/reviewed-wrapper"])
    )
    assert report["sandbox_launcher_operator_reviewed"] is True
    assert report["mode"] == "external_launcher_reviewed_but_unverified"
    assert report["os_isolation_verified"] is False
