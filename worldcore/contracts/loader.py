"""Load a pinned CORE 1 JSON Schema bundle without remote reference fetching."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from referencing import Registry, Resource
from referencing.exceptions import NoSuchResource


class ContractBundleError(ValueError):
    """Raised when a contract bundle is malformed or unsafe."""


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractBundleError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_non_finite(value: str) -> None:
    raise ContractBundleError(f"non-finite JSON number is forbidden: {value}")


def strict_json_load(path: Path) -> Any:
    """Parse UTF-8 JSON while rejecting duplicate keys and NaN/Infinity."""
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractBundleError(f"cannot read strict JSON file {path.name}: {exc}") from exc


def _deny_remote_retrieval(uri: Any) -> Any:
    raise NoSuchResource(ref=uri)


class ContractBundle:
    """An immutable-by-convention schema bundle loaded from a local directory."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory).expanduser().resolve()
        if not self.directory.is_dir():
            raise ContractBundleError("contract bundle directory does not exist")
        self.registry_path = self._safe_path("registry.json")
        self.common_path = self._safe_path("common.schema.json")
        self.registry = strict_json_load(self.registry_path)
        self.common_schema = strict_json_load(self.common_path)
        if not isinstance(self.registry, dict):
            raise ContractBundleError("registry root must be an object")
        if self.registry.get("schema_dialect") != "2020-12":
            raise ContractBundleError("unsupported schema dialect")
        contracts = self.registry.get("contracts")
        if not isinstance(contracts, list) or not contracts:
            raise ContractBundleError("registry contracts must be a non-empty array")
        self.entries: dict[str, dict[str, Any]] = {}
        for entry in contracts:
            if not isinstance(entry, dict):
                raise ContractBundleError("registry entry must be an object")
            contract_id = entry.get("contract_id")
            schema_path = entry.get("schema_path")
            if not isinstance(contract_id, str) or not contract_id:
                raise ContractBundleError("registry contract_id must be a non-empty string")
            if contract_id in self.entries:
                raise ContractBundleError(f"duplicate contract_id: {contract_id}")
            if not isinstance(schema_path, str):
                raise ContractBundleError(f"schema_path missing for {contract_id}")
            self._safe_path(schema_path)
            self.entries[contract_id] = entry
        common_id = self.common_schema.get("$id")
        if not isinstance(common_id, str) or not common_id:
            raise ContractBundleError("common schema must declare a stable $id")
        self.reference_registry = Registry(retrieve=_deny_remote_retrieval).with_resource(
            common_id,
            Resource.from_contents(self.common_schema),
        )
        self.bundle_sha256 = self._calculate_digest()

    def _safe_path(self, relative_path: str) -> Path:
        candidate = Path(relative_path)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ContractBundleError("schema paths must remain inside the bundle")
        resolved = (self.directory / candidate).resolve()
        if not resolved.is_relative_to(self.directory):
            raise ContractBundleError("schema path escapes the bundle directory")
        if not resolved.is_file():
            raise ContractBundleError(f"schema file does not exist: {relative_path}")
        return resolved

    def schema_for(self, contract_id: str) -> dict[str, Any]:
        entry = self.entries.get(contract_id)
        if entry is None:
            raise ContractBundleError(f"unknown contract_id: {contract_id}")
        schema = strict_json_load(self._safe_path(entry["schema_path"]))
        if not isinstance(schema, dict):
            raise ContractBundleError(f"schema root must be an object: {contract_id}")
        return schema

    def _calculate_digest(self) -> str:
        digest = hashlib.sha256()
        for path in sorted(self.directory.rglob("*.json")):
            if not path.is_file() or not path.resolve().is_relative_to(self.directory):
                continue
            relative = path.relative_to(self.directory).as_posix().encode("utf-8")
            content = path.read_bytes()
            digest.update(len(relative).to_bytes(4, "big"))
            digest.update(relative)
            digest.update(len(content).to_bytes(8, "big"))
            digest.update(content)
        return digest.hexdigest()
