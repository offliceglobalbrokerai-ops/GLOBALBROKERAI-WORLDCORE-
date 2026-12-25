import json
from email.message import Message

import pytest

from worldcore.omega_external_connectors import (
    ExternalConnectorError,
    OmegaExternalConnectorTransport,
)


class FakeResponse:
    status = 200

    def __init__(self, body=b'{"ok":true}'):
        self._body = body
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"
        self.headers["X-Request-Id"] = "provider-request-1"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self._body[:size]


def configured_env():
    return {
        "WORLDCORE_CONNECTOR_TEST_API_BASE_URL": "https://api.example.test/v1",
        "WORLDCORE_CONNECTOR_TEST_API_ALLOWED_HOSTS": "api.example.test",
        "WORLDCORE_CONNECTOR_TEST_API_TOKEN": "never-return-this-token",
    }


def test_connector_lists_configuration_without_exposing_secret():
    transport = OmegaExternalConnectorTransport(configured_env())

    result = transport.list_connectors()

    assert result["ready_count"] == 1
    assert result["connectors"][0]["connector_id"] == "test_api"
    assert result["connectors"][0]["bearer_token_configured"] is True
    assert "never-return-this-token" not in json.dumps(result)


def test_connector_sends_bearer_auth_to_configured_https_host(monkeypatch):
    transport = OmegaExternalConnectorTransport(configured_env())
    captured = {}

    def fake_open(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["authorization"] = request.get_header("Authorization")
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(transport._opener, "open", fake_open)
    result = transport.call("test_api", "GET", "/health", query={"region": "eu"})

    assert captured["url"] == "https://api.example.test/v1/health?region=eu"
    assert captured["method"] == "GET"
    assert captured["authorization"] == "Bearer never-return-this-token"
    assert captured["timeout"] == 8
    assert result["http_status"] == 200
    assert result["response"] == {"ok": True}
    assert result["external_data_transmitted"] is True
    assert result["secret_values_exposed"] is False


def test_connector_rejects_unapproved_external_writes():
    transport = OmegaExternalConnectorTransport(configured_env())

    with pytest.raises(PermissionError):
        transport.call("test_api", "POST", "/records", {"name": "x"})


def test_connector_requires_approval_reference_for_external_writes(monkeypatch):
    transport = OmegaExternalConnectorTransport(configured_env())
    monkeypatch.setattr(transport._opener, "open", lambda request, timeout: FakeResponse())

    with pytest.raises(PermissionError):
        transport.call("test_api", "POST", "/records", {"name": "x"}, approved=True)

    result = transport.call(
        "test_api", "POST", "/records", {"name": "x"},
        approved=True, approval_reference="approval-123",
    )
    assert result["approval_reference"] == "approval-123"
    assert result["external_data_transmitted"] is True


def test_connector_rejects_host_not_in_exact_allowlist():
    env = configured_env()
    env["WORLDCORE_CONNECTOR_TEST_API_BASE_URL"] = "https://attacker.example/v1"
    transport = OmegaExternalConnectorTransport(env)

    with pytest.raises(ExternalConnectorError):
        transport.call("test_api", "GET", "/health")


@pytest.mark.parametrize(
    "path",
    ["//attacker.example/x", "/../admin", "/safe/../admin", "/%2e%2e/admin",
     "/safe%2f..%2fadmin", "https://attacker.example"],
)
def test_connector_rejects_path_escape(path):
    transport = OmegaExternalConnectorTransport(configured_env())

    with pytest.raises(ValueError):
        transport.call("test_api", "GET", path)


def test_connector_rejects_missing_environment_credentials():
    transport = OmegaExternalConnectorTransport({})

    with pytest.raises(ExternalConnectorError):
        transport.call("test_api", "GET", "/health")


def test_connector_rejects_get_body():
    transport = OmegaExternalConnectorTransport(configured_env())
    with pytest.raises(ValueError):
        transport.call("test_api", "GET", "/records", {"unexpected": "body"})


def test_omega_control_plane_records_external_connector_activity(tmp_path, monkeypatch):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-external-connectors.sqlite3"))
    monkeypatch.setattr(
        omega.external_connector_transport,
        "call",
        lambda **kwargs: {
            "connector_id": kwargs["connector_id"],
            "http_status": 200,
            "response": {"ok": True},
            "external_data_transmitted": False,
            "secret_values_exposed": False,
        },
    )

    result = omega.call_external_connector("test_api", "GET", "/health")

    assert result["http_status"] == 200
    activity = omega.evidence_function_runtime.list_activity(
        "omega.integration_communication_center.080"
    )
    assert activity[0]["operation"] == "external_connector.request"
    assert activity[0]["outcome"] == "completed"
    assert activity[0]["details"]["secret_values_exposed"] is False
    events = omega.kernel.list_events(limit=20)
    assert "omega.integration.external_connector.called" in str(events)


def test_omega_audits_failed_connector_attempts_without_secret_data(tmp_path, monkeypatch):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-external-connectors-failed.sqlite3"))

    def fail(**kwargs):
        raise ExternalConnectorError("Connector is not fully configured")

    monkeypatch.setattr(omega.external_connector_transport, "call", fail)
    with pytest.raises(ExternalConnectorError):
        omega.call_external_connector("missing_api", "GET", "/health")

    activity = omega.evidence_function_runtime.list_activity(
        "omega.integration_communication_center.080"
    )
    assert activity[0]["outcome"] == "failed"
    assert activity[0]["details"]["error_type"] == "ExternalConnectorError"
    assert activity[0]["details"]["secret_values_exposed"] is False
    assert "Connector is not fully configured" not in str(activity[0]["details"])


def test_integration_gateway_uses_configured_external_transport(monkeypatch, tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    monkeypatch.setenv(
        "WORLDCORE_CONNECTOR_TEST_API_BASE_URL", "https://api.example.test/v1"
    )
    monkeypatch.setenv(
        "WORLDCORE_CONNECTOR_TEST_API_ALLOWED_HOSTS", "api.example.test"
    )
    monkeypatch.setenv("WORLDCORE_CONNECTOR_TEST_API_TOKEN", "test-token")
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-integration-gateway.sqlite3"))
    gateway = omega._services["integration_gateway"]
    captured = {}
    monkeypatch.setattr(
        omega, "call_external_connector",
        lambda **kwargs: captured.update(kwargs) or {
            "connector_id": kwargs["connector_id"], "http_status": 200,
            "response": {"ok": True}, "external_data_transmitted": False,
        },
    )

    connector = gateway.connect_service("test_api", "generic_rest")
    result = gateway.request("test_api", "GET", "/health")

    assert connector["remote_calls_enabled"] is True
    assert result["executed"] is True
    assert result["http_status"] == 200
    assert captured["connector_id"] == "test_api"
    assert captured["path"] == "/health"


def test_integration_gateway_blocks_unconfigured_provider(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-integration-gateway-blocked.sqlite3"))
    gateway = omega._services["integration_gateway"]
    gateway.connect_service("not_configured", "generic_rest")

    result = gateway.request("not_configured", "GET", "/health")

    assert result["status"] == "blocked"
    assert result["executed"] is False


def test_omega_external_write_requires_approved_case_with_exact_scope(tmp_path, monkeypatch):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-external-write-approval.sqlite3"))
    scope = "external_connector:test_api:POST:/records"
    case = omega.decision_function_runtime.approvals.create(
        "Approve external connector write",
        {
            "connector_id": "test_api", "method": "POST", "path": "/records",
            "request_fingerprint": omega.external_connector_transport.request_fingerprint(
                {"name": "sample"}, None
            ),
        },
    )
    omega.decision_function_runtime.approvals.record_approver(
        case["case_id"], "verified-operator",
        ["omega:approval:approve", scope],
    )
    omega.decision_function_runtime.approvals.transition(
        case["case_id"], "approve", "verified-operator", "approved", scope=scope,
    )
    monkeypatch.setattr(
        omega.external_connector_transport, "call",
        lambda **kwargs: {
            "connector_id": kwargs["connector_id"], "http_status": 201,
            "response": {"created": True}, "external_data_transmitted": True,
        },
    )

    result = omega.call_external_connector(
        "test_api", "POST", "/records", {"name": "sample"},
        approved=True, approval_reference=case["case_id"],
    )

    assert result["http_status"] == 201


def test_omega_external_write_rejects_wrong_approval_scope(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-external-write-wrong-scope.sqlite3"))
    case = omega.decision_function_runtime.approvals.create(
        "Approve unrelated operation", {"operation": "other"},
    )
    omega.decision_function_runtime.approvals.record_approver(
        case["case_id"], "verified-operator", ["omega:approval:approve"],
    )
    omega.decision_function_runtime.approvals.transition(
        case["case_id"], "approve", "verified-operator", "approved",
        scope="external_connector:other_api:POST:/other",
    )

    with pytest.raises(PermissionError):
        omega.call_external_connector(
            "test_api", "POST", "/records", {"name": "sample"},
            approved=True, approval_reference=case["case_id"],
        )


def test_external_connector_approval_fails_closed_without_identity_provider(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-approval-provider-required.sqlite3"))
    case = omega.decision_function_runtime.approvals.create(
        "Approve external connector write",
        {
            "connector_id": "test_api",
            "method": "POST",
            "path": "/records",
            "approval_scope": "external_connector:test_api:POST:/records",
        },
    )
    function_id = omega.decision_function_registry.parent["function_id"] + ".067"

    result = omega.execute_decision_subfunction(
        function_id,
        {"case_id": case["case_id"], "identity_assertion": {}},
    )

    assert result["status"] == "identity_provider_required"
    assert result["execution_authorized"] is False
    assert omega.decision_function_runtime.approvals.get(case["case_id"])["state"] == "pending"


def test_omega_external_write_rejects_payload_changed_after_approval(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-external-write-payload.sqlite3"))
    scope = "external_connector:test_api:POST:/records"
    allowed_payload = {"name": "approved"}
    case = omega.decision_function_runtime.approvals.create(
        "Approve exact external request",
        {
            "connector_id": "test_api", "method": "POST", "path": "/records",
            "request_fingerprint": omega.external_connector_transport.request_fingerprint(
                allowed_payload, None
            ),
        },
    )
    omega.decision_function_runtime.approvals.record_approver(
        case["case_id"], "verified-operator", ["omega:approval:approve", scope],
    )
    omega.decision_function_runtime.approvals.transition(
        case["case_id"], "approve", "verified-operator", "approved", scope=scope,
    )

    with pytest.raises(PermissionError):
        omega.call_external_connector(
            "test_api", "POST", "/records", {"name": "tampered"},
            approved=True, approval_reference=case["case_id"],
        )