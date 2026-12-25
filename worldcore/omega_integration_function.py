"""Local, fail-closed runtime for OMEGA Integration & Communication Center.

The runtime validates and inspects integration contracts supplied by the caller.
It does not connect to external systems, store secrets, transmit data, or mutate
production configuration. Connector execution remains explicitly disabled.
"""
from __future__ import annotations

from typing import Any

from worldcore.omega_integration_function_registry import OMEGA_INTEGRATION_CENTER_ID


class OmegaIntegrationFunctionRuntime:
    """One deterministic, individually addressable route for each of 100 capabilities."""

    _GROUPS = (
        "contract_identity", "api_contract", "data_contract", "event_contract",
        "adapter_contract", "contract_validation", "dependency_policy",
        "connector_inventory", "security_review", "quality_and_lifecycle",
    )

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.integration_function_registry
        self._handlers = {sequence: self._build_handler(sequence) for sequence in range(1, 101)}

    def _build_handler(self, sequence: int):
        def handler(payload: dict[str, Any]) -> dict[str, Any]:
            return self._run(sequence, payload)
        return handler

    @staticmethod
    def _payload(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict) or len(payload) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        return payload

    @staticmethod
    def _json_object(value: Any, field: str) -> dict[str, Any]:
        if not isinstance(value, dict) or len(value) > 128:
            raise ValueError(f"{field} must be an object with at most 128 fields")
        return value

    def validate_coverage(self) -> dict[str, Any]:
        rows = self.registry.list_subfunctions()
        sequences = [row["sequence"] for row in rows]
        valid = sequences == list(range(1, 101)) and set(self._handlers) == set(sequences)
        return {
            "valid": valid, "registered": len(rows),
            "dispatch_ready": len(self._handlers) if valid else 0,
            "missing_sequences": sorted(set(range(1, 101)) - set(self._handlers)),
        }

    def list_capabilities(self) -> dict[str, Any]:
        rows = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_INTEGRATION_CENTER_ID,
            "total": len(rows), "implemented": len(self._handlers),
            "dispatch_ready": len(self._handlers),
            "execution_mode": "local_contract_validation_plus_host_configured_https_transport",
            "external_transport_available": True,
            "external_connections_enabled": self.omega.external_connector_transport.list_connectors()["ready_count"] > 0,
            "configured_external_connector_count": self.omega.external_connector_transport.list_connectors()["configured_count"],
            "ready_external_connector_count": self.omega.external_connector_transport.list_connectors()["ready_count"],
            "secret_values_stored": False,
            "production_mutations_enabled": False,
            "capabilities": [
                {**row, "execution_status": "native_local_handler"}
                for row in rows
            ],
        }

    def _run(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        contract = self._json_object(data.get("contract", {}), "contract")
        schemas = self._json_object(data.get("schema", {}), "schema")
        operation_group = self._GROUPS[(sequence - 1) // 10]
        rows = self.registry.list_subfunctions()
        row = rows[sequence - 1]
        required = data.get("required_fields", [])
        if not isinstance(required, list) or len(required) > 128 or any(
            not isinstance(item, str) or not item for item in required
        ):
            raise ValueError("required_fields must be a list of non-empty strings")
        missing = [field for field in required if field not in contract]
        details: dict[str, Any] = {
            "capability": row["name"],
            "group": operation_group,
            "contract_field_count": len(contract),
            "schema_field_count": len(schemas),
            "required_fields": required,
            "missing_required_fields": missing,
            "contract_valid": not missing,
            "contract_received": bool(contract),
            "connector_invoked": False,
            "external_data_transmitted": False,
            "secret_values_persisted": False,
            "production_configuration_changed": False,
            "human_approval_required_for_external_operations": True,
        }
        if operation_group == "contract_identity":
            details.update({
                "contract_id": contract.get("contract_id"),
                "owner": contract.get("owner"),
                "purpose": contract.get("purpose"),
                "provider": contract.get("provider"),
                "consumer": contract.get("consumer"),
                "lifecycle_state": contract.get("lifecycle_state", "unspecified"),
            })
        elif operation_group == "api_contract":
            details.update({
                "endpoint": contract.get("endpoint"),
                "http_method": contract.get("method"),
                "request_schema_present": isinstance(contract.get("request_schema"), dict),
                "response_schema_present": isinstance(contract.get("response_schema"), dict),
                "authentication_requirement_declared": bool(contract.get("authentication")),
            })
        elif operation_group == "data_contract":
            fields = contract.get("fields", [])
            if not isinstance(fields, list) or len(fields) > 500:
                raise ValueError("contract.fields must be a list of at most 500 entries")
            details.update({
                "data_fields": fields,
                "data_field_count": len(fields),
                "field_names_unique": len({
                    item.get("name") for item in fields if isinstance(item, dict)
                }) == len(fields),
                "localization_declared": bool(contract.get("locale")),
            })
        elif operation_group == "event_contract":
            details.update({
                "event_name": contract.get("event_name"),
                "producer": contract.get("producer"),
                "consumers": contract.get("consumers", []),
                "idempotency_key_declared": bool(contract.get("idempotency_key")),
                "delivery_policy_declared": bool(contract.get("delivery_policy")),
            })
        elif operation_group == "adapter_contract":
            details.update({
                "adapter_type": contract.get("adapter_type"),
                "input_mapping_present": isinstance(contract.get("input_mapping"), dict),
                "output_mapping_present": isinstance(contract.get("output_mapping"), dict),
                "transformation_rules_present": isinstance(contract.get("transformations"), list),
                "adapter_executed": False,
            })
        elif operation_group == "contract_validation":
            details.update({
                "schema_keys": sorted(schemas.keys()),
                "contract_keys": sorted(contract.keys()),
                "schema_declared": bool(schemas),
                "breaking_change_assessed": False,
                "compatibility_result": "not_assessed_without_previous_version",
            })
        elif operation_group == "dependency_policy":
            dependencies = contract.get("dependencies", [])
            if not isinstance(dependencies, list) or len(dependencies) > 100:
                raise ValueError("contract.dependencies must be a list of at most 100 entries")
            details.update({
                "dependencies": dependencies,
                "dependency_count": len(dependencies),
                "fallback_declared": bool(contract.get("fallback")),
                "timeout_declared": contract.get("timeout") is not None,
                "retry_policy_declared": bool(contract.get("retry_policy")),
                "circuit_breaker_declared": bool(contract.get("circuit_breaker")),
            })
        elif operation_group == "connector_inventory":
            capabilities = contract.get("capabilities", [])
            if not isinstance(capabilities, list) or len(capabilities) > 100:
                raise ValueError("contract.capabilities must be a list of at most 100 entries")
            details.update({
                "connector_type": contract.get("connector_type"),
                "declared_capabilities": capabilities,
                "supported_operation_count": len(capabilities),
                "secret_reference_present": bool(contract.get("secret_reference")),
                "secret_reference_value_exposed": False,
                "connector_availability": "not_probed",
            })
        elif operation_group == "security_review":
            details.update({
                "tenant_scope_declared": bool(contract.get("tenant_scope")),
                "transport_encryption_declared": bool(contract.get("transport_encryption")),
                "retention_policy_declared": bool(contract.get("retention_policy")),
                "audit_policy_declared": bool(contract.get("audit_policy")),
                "security_certification_granted": False,
            })
        else:
            details.update({
                "test_scenario_count": len(contract.get("test_scenarios", []))
                    if isinstance(contract.get("test_scenarios", []), list) else None,
                "test_result_supplied": isinstance(contract.get("test_result"), dict),
                "archive_requested": bool(data.get("archive", False)),
                "archive_performed": False,
                "lifecycle_change_performed": False,
                "catalog_entry_count": len(rows),
                "quality_score_calculated": False,
            })
        return details

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = self._payload({} if payload is None else payload)
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Integration Center subfunction")
        result = self._handlers[item["sequence"]](data)
        return {
            "function_id": function_id,
            "parent_function_id": OMEGA_INTEGRATION_CENTER_ID,
            "name": item["name"],
            "status": "completed", "executed": True,
            "execution_authorized": False, "mutation_applied": False,
            "result": result,
        }
