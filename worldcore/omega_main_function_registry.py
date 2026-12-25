"""Validated ten-function OMEGA hierarchy and cross-function dependency graph."""
from __future__ import annotations

from typing import Any
import re
import unicodedata

from worldcore.omega_function_registry import OmegaFunctionRegistry
from worldcore.omega_decision_function import OmegaDecisionFunctionRegistry
from worldcore.omega_governance_function import OmegaGovernanceFunctionRegistry
from worldcore.omega_execution_function_registry import OmegaExecutionFunctionRegistry
from worldcore.omega_evidence_function_registry import OmegaEvidenceFunctionRegistry
from worldcore.omega_intelligence_function_registry import OmegaIntelligenceFunctionRegistry
from worldcore.omega_workforce_function_registry import OmegaWorkforceFunctionRegistry
from worldcore.omega_resource_function_registry import OmegaResourceFunctionRegistry
from worldcore.omega_integration_function_registry import OmegaIntegrationFunctionRegistry
from worldcore.omega_predictive_function_registry import OmegaPredictiveFunctionRegistry


class OmegaMainFunctionRegistry:
    """Single read-only index joining all ten OMEGA main functions."""

    def __init__(self, registries: list[Any] | None = None) -> None:
        self.registries = registries or [
            OmegaFunctionRegistry(),
            OmegaDecisionFunctionRegistry(),
            OmegaGovernanceFunctionRegistry(),
            OmegaExecutionFunctionRegistry(),
            OmegaEvidenceFunctionRegistry(),
            OmegaIntelligenceFunctionRegistry(),
            OmegaWorkforceFunctionRegistry(),
            OmegaResourceFunctionRegistry(),
            OmegaIntegrationFunctionRegistry(),
            OmegaPredictiveFunctionRegistry(),
        ]
        self.validate()

    def list_main_functions(self) -> list[dict[str, Any]]:
        result = []
        for registry in self.registries:
            parent = dict(registry.parent)
            parent["subfunction_count"] = len(registry.list_subfunctions())
            parent["dependencies"] = list(parent.get("depends_on", []))
            result.append(parent)
        return result

    def list_subfunctions(self, parent_function_id: str | None = None) -> list[dict[str, Any]]:
        items = [
            item
            for registry in self.registries
            for item in registry.list_subfunctions()
            if parent_function_id is None or item["parent_function_id"] == parent_function_id
        ]
        return items

    def get_registry(self, parent_function_id: str) -> Any | None:
        return next(
            (registry for registry in self.registries
             if registry.parent["function_id"] == parent_function_id),
            None,
        )

    def validate(self) -> dict[str, Any]:
        parents = [registry.parent["function_id"] for registry in self.registries]
        if len(parents) != 10 or len(set(parents)) != 10:
            raise ValueError("OMEGA must contain exactly ten uniquely identified main functions")
        known = set(parents)
        all_items = [item for registry in self.registries for item in registry.list_subfunctions()]
        ids = [item["function_id"] for item in all_items]
        if len(all_items) != 1000 or len(ids) != len(set(ids)):
            raise ValueError("OMEGA must contain exactly 1000 uniquely identified subfunctions")
        normalized_names = [
            re.sub(
                r"[^a-z0-9]+",
                " ",
                unicodedata.normalize("NFKD", str(item["name"]))
                .encode("ascii", "ignore").decode("ascii").casefold(),
            ).strip()
            for item in all_items
        ]
        if len(normalized_names) != len(set(normalized_names)):
            raise ValueError("OMEGA subfunction names must be globally unique after normalization")
        missing = {
            dependency
            for registry in self.registries
            for dependency in registry.parent.get("depends_on", [])
            if dependency not in known
        }
        if missing:
            raise ValueError(f"OMEGA main-function dependency is not registered: {sorted(missing)}")
        for registry in self.registries:
            validation = registry.validate()
            if validation.get("valid") is not True:
                raise ValueError(f"OMEGA registry validation failed: {registry.parent['function_id']}")
        return {
            "valid": True,
            "main_function_count": len(parents),
            "subfunction_count": len(all_items),
            "total_subfunction_count": len(all_items),
            "linked_subfunction_count": len(all_items),
            "dependency_count": sum(
                len(registry.parent.get("depends_on", [])) for registry in self.registries
            ),
        }
