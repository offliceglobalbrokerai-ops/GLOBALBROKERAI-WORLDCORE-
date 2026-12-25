"""Versioned, deny-by-default contracts for WORLD CORE X module boundaries.

This module validates declarative metadata and request envelopes. It does not
grant capabilities, authenticate principals, execute modules, or replace OMEGA
and kernel authorization.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping


_MODULE_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)+$")
_SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


class ContractValidationError(ValueError):
    """Raised when a module or cross-module request violates its contract."""


def parse_version(value: str) -> tuple[int, int, int]:
    """Parse a deliberately strict stable semantic version."""
    if not isinstance(value, str):
        raise ContractValidationError("version must be a string")
    match = _SEMVER.fullmatch(value)
    if match is None:
        raise ContractValidationError("version must use stable MAJOR.MINOR.PATCH form")
    return tuple(int(part) for part in match.groups())


def _required_text(value: str, field_name: str, max_length: int = 128) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ContractValidationError(
            f"{field_name} must be non-empty and at most {max_length} characters"
        )
    return value.strip()


@dataclass(frozen=True)
class ModuleDependency:
    module_id: str
    minimum_version: str = "0.0.0"
    optional: bool = False

    def validate(self) -> None:
        validate_module_id(self.module_id)
        parse_version(self.minimum_version)
        if not isinstance(self.optional, bool):
            raise ContractValidationError("dependency optional must be boolean")


@dataclass(frozen=True)
class ModuleManifest:
    module_id: str
    display_name: str
    module_version: str
    contract_versions: tuple[str, ...]
    dependencies: tuple[ModuleDependency, ...] = ()
    capabilities_requested: tuple[str, ...] = ()
    entrypoints: tuple[str, ...] = ()
    data_ownership: tuple[str, ...] = ()
    metadata: Mapping[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        validate_module_id(self.module_id)
        _required_text(self.display_name, "display_name", 160)
        parse_version(self.module_version)
        if not isinstance(self.contract_versions, tuple) or not self.contract_versions:
            raise ContractValidationError("at least one contract version is required")
        for version in self.contract_versions:
            parse_version(version)
        if len(set(self.contract_versions)) != len(self.contract_versions):
            raise ContractValidationError("contract_versions must be unique")
        if not isinstance(self.dependencies, tuple):
            raise ContractValidationError("dependencies must be a tuple")
        dependency_ids: set[str] = set()
        for dependency in self.dependencies:
            if not isinstance(dependency, ModuleDependency):
                raise ContractValidationError("dependencies must contain ModuleDependency values")
            dependency.validate()
            if dependency.module_id == self.module_id:
                raise ContractValidationError("a module cannot depend on itself")
            if dependency.module_id in dependency_ids:
                raise ContractValidationError("dependency module IDs must be unique")
            dependency_ids.add(dependency.module_id)
        for field_name, values in (
            ("capabilities_requested", self.capabilities_requested),
            ("entrypoints", self.entrypoints),
            ("data_ownership", self.data_ownership),
        ):
            if not isinstance(values, tuple):
                raise ContractValidationError(f"{field_name} must be a tuple")
            normalized = [_required_text(value, field_name, 256) for value in values]
            if len(set(normalized)) != len(normalized):
                raise ContractValidationError(f"{field_name} entries must be unique")
        if not isinstance(self.metadata, Mapping):
            raise ContractValidationError("metadata must be a mapping")
        if len(self.metadata) > 32:
            raise ContractValidationError("metadata contains too many entries")
        for key, value in self.metadata.items():
            _required_text(key, "metadata key", 64)
            _required_text(value, "metadata value", 256)


def validate_module_id(value: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) > 128
        or _MODULE_ID.fullmatch(value) is None
    ):
        raise ContractValidationError(
            "module_id must be a stable lowercase dotted identifier (max 128 characters)"
        )
    return value


class ModuleContractRegistry:
    """In-memory manifest registry with dependency and cycle validation.

    Registration is metadata-only. It never enables a module or grants a
    requested capability.
    """

    def __init__(self) -> None:
        self._manifests: dict[str, ModuleManifest] = {}

    def register(self, manifest: ModuleManifest) -> None:
        if not isinstance(manifest, ModuleManifest):
            raise ContractValidationError("manifest must be a ModuleManifest")
        manifest.validate()
        if manifest.module_id in self._manifests:
            raise ContractValidationError(f"module already registered: {manifest.module_id}")
        self._manifests[manifest.module_id] = manifest

    def get(self, module_id: str) -> ModuleManifest | None:
        validate_module_id(module_id)
        return self._manifests.get(module_id)

    def validate_dependencies(self) -> tuple[str, ...]:
        """Return dependency-first order or raise with the first invalid edge."""
        visiting: set[str] = set()
        visited: set[str] = set()
        ordered: list[str] = []

        def visit(module_id: str) -> None:
            if module_id in visited:
                return
            if module_id in visiting:
                raise ContractValidationError(f"dependency cycle detected at {module_id}")
            visiting.add(module_id)
            manifest = self._manifests[module_id]
            for dependency in manifest.dependencies:
                target = self._manifests.get(dependency.module_id)
                if target is None:
                    if dependency.optional:
                        continue
                    raise ContractValidationError(
                        f"{module_id} requires missing dependency {dependency.module_id}"
                    )
                if parse_version(target.module_version) < parse_version(dependency.minimum_version):
                    raise ContractValidationError(
                        f"{module_id} requires {dependency.module_id}>={dependency.minimum_version}"
                    )
                visit(dependency.module_id)
            visiting.remove(module_id)
            visited.add(module_id)
            ordered.append(module_id)

        for module_id in sorted(self._manifests):
            visit(module_id)
        return tuple(ordered)

    def list_manifests(self) -> tuple[ModuleManifest, ...]:
        return tuple(self._manifests[key] for key in sorted(self._manifests))


@dataclass(frozen=True)
class ScopedModuleRequest:
    request_id: str
    correlation_id: str
    principal_id: str
    tenant_id: str | None
    workspace_id: str | None
    caller_module_id: str
    caller_module_version: str
    target_module_id: str
    contract_version: str
    operation: str
    capability: str
    created_at: datetime
    expires_at: datetime
    payload: Mapping[str, Any]
    idempotency_key: str | None = None

    def validate(
        self,
        *,
        supported_contract_versions: tuple[str, ...],
        now: datetime | None = None,
        max_payload_bytes: int = 65_536,
    ) -> None:
        for name in ("request_id", "correlation_id", "principal_id", "operation", "capability"):
            _required_text(getattr(self, name), name, 256)
        if self.tenant_id is not None:
            _required_text(self.tenant_id, "tenant_id", 128)
        if self.workspace_id is not None:
            _required_text(self.workspace_id, "workspace_id", 128)
        validate_module_id(self.caller_module_id)
        validate_module_id(self.target_module_id)
        parse_version(self.caller_module_version)
        parse_version(self.contract_version)
        if self.contract_version not in supported_contract_versions:
            raise ContractValidationError("unsupported contract version")
        if not isinstance(self.created_at, datetime) or not isinstance(self.expires_at, datetime):
            raise ContractValidationError("created_at and expires_at must be datetimes")
        if self.created_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ContractValidationError("request timestamps must be timezone-aware")
        if self.expires_at <= self.created_at:
            raise ContractValidationError("expires_at must be later than created_at")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ContractValidationError("now must be timezone-aware")
        if self.created_at > current:
            raise ContractValidationError("created_at cannot be in the future")
        if isinstance(max_payload_bytes, bool) or not isinstance(max_payload_bytes, int):
            raise ContractValidationError("max_payload_bytes must be a positive integer")
        if max_payload_bytes < 1:
            raise ContractValidationError("max_payload_bytes must be a positive integer")
        if current >= self.expires_at:
            raise ContractValidationError("request has expired")
        if self.idempotency_key is not None:
            _required_text(self.idempotency_key, "idempotency_key", 256)
        if not isinstance(self.payload, Mapping):
            raise ContractValidationError("payload must be a mapping")
        try:
            encoded = json.dumps(
                self.payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ContractValidationError("payload must contain finite JSON values") from exc
        if len(encoded) > max_payload_bytes:
            raise ContractValidationError("payload exceeds the configured byte limit")
