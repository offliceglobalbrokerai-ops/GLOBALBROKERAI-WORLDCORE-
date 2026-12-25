"""OMEGA root and ten independently addressable main-function registry."""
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

OMEGA_CENTRAL_FUNCTION_ID = "pico.omega.central_brain"
OMEGA_CENTRAL_FUNCTION_NAME = "OMEGA Central Brain"


class OmegaMainFunctionRegistry:
    """One OMEGA root coordinating ten main functions and 1,000 subfunctions."""

    def __init__(self, registries: list[Any] | None = None) -> None:
        self.registries = registries or [
            OmegaFunctionRegistry(), OmegaDecisionFunctionRegistry(),
            OmegaGovernanceFunctionRegistry(), OmegaExecutionFunctionRegistry(),
            OmegaEvidenceFunctionRegistry(), OmegaIntelligenceFunctionRegistry(),
            OmegaWorkforceFunctionRegistry(), OmegaResourceFunctionRegistry(),
            OmegaIntegrationFunctionRegistry(), OmegaPredictiveFunctionRegistry(),
        ]
        self.parent = {
            "function_id": OMEGA_CENTRAL_FUNCTION_ID,
            "name": OMEGA_CENTRAL_FUNCTION_NAME,
            "kind": "control_root",
            "status": "registered",
        }
        self.validate()

    def list_root_functions(self) -> list[dict[str, Any]]:
        """Return the single supervisory OMEGA root."""
        root = dict(self.parent)
        root["main_function_count"] = len(self.registries)
        root["subfunction_count"] = sum(
            len(registry.list_subfunctions()) for registry in self.registries
        )
        return [root]

    def list_main_functions(self) -> list[dict[str, Any]]:
        """Return the ten named OMEGA functions as first-class functions."""
        result = []
        for registry in self.registries:
            function = dict(registry.parent)
            function["kind"] = "main_function"
            function["subfunction_count"] = len(registry.list_subfunctions())
            function["dependencies"] = list(function.get("depends_on", []))
            result.append(function)
        return result

    def list_domains(self) -> list[dict[str, Any]]:
        """Compatibility alias; these entries are main functions, not mere labels."""
        return self.list_main_functions()

    def list_subfunctions(self, parent_function_id: str | None = None) -> list[dict[str, Any]]:
        if parent_function_id not in (None, OMEGA_CENTRAL_FUNCTION_ID) and not any(
            registry.parent["function_id"] == parent_function_id for registry in self.registries
        ):
            return []
        return [
            {**item, "omega_parent_function_id": OMEGA_CENTRAL_FUNCTION_ID,
             "domain_function_id": item["parent_function_id"]}
            for registry in self.registries for item in registry.list_subfunctions()
        ]

    def get_registry(self, parent_function_id: str) -> Any | None:
        if parent_function_id == OMEGA_CENTRAL_FUNCTION_ID:
            return self
        return next((registry for registry in self.registries
                     if registry.parent["function_id"] == parent_function_id), None)

    def validate(self) -> dict[str, Any]:
        functions = [registry.parent["function_id"] for registry in self.registries]
        if len(functions) != 10 or len(set(functions)) != 10:
            raise ValueError("OMEGA must contain ten uniquely identified main functions")
        all_items = [item for registry in self.registries for item in registry.list_subfunctions()]
        ids = [item["function_id"] for item in all_items]
        if len(all_items) != 1000 or len(ids) != len(set(ids)):
            raise ValueError("OMEGA Central Brain must contain exactly 1000 unique subfunctions")
        normalized_names = [
            re.sub(r"[^a-z0-9]+", " ",
                   unicodedata.normalize("NFKD", str(item["name"]))
                   .encode("ascii", "ignore").decode("ascii").casefold()).strip()
            for item in all_items
        ]
        if len(normalized_names) != len(set(normalized_names)):
            raise ValueError("OMEGA subfunction names must be globally unique after normalization")
        known = set(functions)
        missing = {dependency for registry in self.registries
                   for dependency in registry.parent.get("depends_on", [])
                   if dependency not in known}
        if missing:
            raise ValueError(f"OMEGA main-function dependency is not registered: {sorted(missing)}")
        for registry in self.registries:
            if registry.validate().get("valid") is not True:
                raise ValueError(f"OMEGA function registry validation failed: {registry.parent['function_id']}")
        return {
            "valid": True,
            "root_function_count": 1,
            "main_function_count": len(functions),
            "domain_count": len(functions),
            "subfunction_count": len(all_items),
            "total_subfunction_count": len(all_items),
            "linked_subfunction_count": len(all_items),
            "dependency_count": sum(len(registry.parent.get("depends_on", []))
                                    for registry in self.registries),
            "parent_function_id": OMEGA_CENTRAL_FUNCTION_ID,
            "main_function_ids": functions,
        }
