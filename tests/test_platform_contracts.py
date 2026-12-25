from datetime import datetime, timedelta, timezone

import pytest

from worldcore.platform_contracts import (
    ContractValidationError,
    ModuleContractRegistry,
    ModuleDependency,
    ModuleManifest,
    ScopedModuleRequest,
    parse_version,
)


def manifest(
    module_id: str,
    *,
    version: str = "1.0.0",
    dependencies: tuple[ModuleDependency, ...] = (),
) -> ModuleManifest:
    return ModuleManifest(
        module_id=module_id,
        display_name=module_id,
        module_version=version,
        contract_versions=("1.0.0",),
        dependencies=dependencies,
    )


def test_parse_version_accepts_stable_semver() -> None:
    assert parse_version("2.10.3") == (2, 10, 3)


@pytest.mark.parametrize("value", ["1", "1.0", "01.0.0", "1.0.0-beta", "v1.0.0", ""])
def test_parse_version_rejects_non_stable_or_malformed_values(value: str) -> None:
    with pytest.raises(ContractValidationError):
        parse_version(value)


def test_manifest_rejects_duplicate_and_self_dependencies() -> None:
    with pytest.raises(ContractValidationError, match="cannot depend on itself"):
        manifest("worldcore.alpha", dependencies=(ModuleDependency("worldcore.alpha"),))

    with pytest.raises(ContractValidationError, match="must be unique"):
        manifest(
            "worldcore.alpha",
            dependencies=(
                ModuleDependency("worldcore.beta"),
                ModuleDependency("worldcore.beta", optional=True),
            ),
        )


def test_registry_returns_dependency_first_order() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.frontend", dependencies=(
        ModuleDependency("worldcore.api", minimum_version="1.2.0"),
    )))
    registry.register(manifest("worldcore.api", version="1.2.1"))
    assert registry.validate_dependencies() == ("worldcore.api", "worldcore.frontend")


def test_registry_rejects_missing_required_dependency() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.frontend", dependencies=(
        ModuleDependency("worldcore.identity"),
    )))
    with pytest.raises(ContractValidationError, match="missing dependency"):
        registry.validate_dependencies()


def test_registry_allows_missing_optional_dependency() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.analytics", dependencies=(
        ModuleDependency("worldcore.remote_ai", optional=True),
    )))
    assert registry.validate_dependencies() == ("worldcore.analytics",)


def test_registry_rejects_dependency_version_mismatch() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.api", version="1.1.9"))
    registry.register(manifest("worldcore.frontend", dependencies=(
        ModuleDependency("worldcore.api", minimum_version="1.2.0"),
    )))
    with pytest.raises(ContractValidationError, match="requires worldcore.api"):
        registry.validate_dependencies()


def test_registry_rejects_dependency_cycles() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.alpha", dependencies=(
        ModuleDependency("worldcore.beta"),
    )))
    registry.register(manifest("worldcore.beta", dependencies=(
        ModuleDependency("worldcore.alpha"),
    )))
    with pytest.raises(ContractValidationError, match="cycle"):
        registry.validate_dependencies()


def test_registry_rejects_duplicate_registration() -> None:
    registry = ModuleContractRegistry()
    registry.register(manifest("worldcore.alpha"))
    with pytest.raises(ContractValidationError, match="already registered"):
        registry.register(manifest("worldcore.alpha", version="1.0.1"))


def valid_request(**overrides) -> ScopedModuleRequest:
    now = datetime.now(timezone.utc)
    values = {
        "request_id": "req-001",
        "correlation_id": "corr-001",
        "principal_id": "user-001",
        "tenant_id": "tenant-001",
        "workspace_id": "workspace-001",
        "caller_module_id": "worldcore.frontend",
        "caller_module_version": "1.0.0",
        "target_module_id": "worldcore.identity",
        "contract_version": "1.0.0",
        "operation": "identity.profile.read",
        "capability": "identity.profile.read",
        "created_at": now,
        "expires_at": now + timedelta(minutes=2),
        "payload": {"profile_id": "profile-1"},
        "idempotency_key": "idem-001",
    }
    values.update(overrides)
    return ScopedModuleRequest(**values)


def test_scoped_request_accepts_valid_scoped_envelope() -> None:
    request = valid_request()
    request.validate(supported_contract_versions=("1.0.0",))


def test_scoped_request_rejects_unsupported_contract_version() -> None:
    with pytest.raises(ContractValidationError, match="unsupported contract"):
        valid_request(contract_version="2.0.0").validate(
            supported_contract_versions=("1.0.0",)
        )


def test_scoped_request_rejects_expired_request() -> None:
    now = datetime.now(timezone.utc)
    request = valid_request(
        created_at=now - timedelta(minutes=3),
        expires_at=now - timedelta(minutes=1),
    )
    with pytest.raises(ContractValidationError, match="expired"):
        request.validate(supported_contract_versions=("1.0.0",), now=now)


def test_scoped_request_rejects_naive_timestamps() -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with pytest.raises(ContractValidationError, match="timezone-aware"):
        valid_request(created_at=now).validate(
            supported_contract_versions=("1.0.0",)
        )


def test_scoped_request_rejects_non_json_and_non_finite_payloads() -> None:
    with pytest.raises(ContractValidationError, match="finite JSON"):
        valid_request(payload={"bad": object()}).validate(
            supported_contract_versions=("1.0.0",)
        )
    with pytest.raises(ContractValidationError, match="finite JSON"):
        valid_request(payload={"bad": float("nan")}).validate(
            supported_contract_versions=("1.0.0",)
        )


def test_scoped_request_rejects_oversized_payload() -> None:
    with pytest.raises(ContractValidationError, match="byte limit"):
        valid_request(payload={"data": "x" * 100}).validate(
            supported_contract_versions=("1.0.0",),
            max_payload_bytes=16,
        )


def test_scoped_request_requires_authenticated_principal_and_capability() -> None:
    with pytest.raises(ContractValidationError, match="principal_id"):
        valid_request(principal_id=" ").validate(
            supported_contract_versions=("1.0.0",)
        )
    with pytest.raises(ContractValidationError, match="capability"):
        valid_request(capability=" ").validate(
            supported_contract_versions=("1.0.0",)
        )


def test_module_id_is_length_bounded() -> None:
    with pytest.raises(ContractValidationError, match="128 characters"):
        manifest("worldcore." + "a" * 130).validate()


def test_scoped_request_rejects_future_creation_time() -> None:
    now = datetime.now(timezone.utc)
    request = valid_request(
        created_at=now + timedelta(minutes=1),
        expires_at=now + timedelta(minutes=2),
    )
    with pytest.raises(ContractValidationError, match="future"):
        request.validate(
            supported_contract_versions=("1.0.0",),
            now=now,
        )


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_scoped_request_rejects_invalid_payload_limit(limit) -> None:
    with pytest.raises(ContractValidationError, match="positive integer"):
        valid_request().validate(
            supported_contract_versions=("1.0.0",),
            max_payload_bytes=limit,
        )
