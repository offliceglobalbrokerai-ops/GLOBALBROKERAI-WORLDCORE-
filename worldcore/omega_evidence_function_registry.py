"""Registry for OMEGA-wide subfunction evidence and control."""
from __future__ import annotations
from typing import Any

OMEGA_EVIDENCE_CENTER_ID = "omega.evidence_subfunction_control_center"
OMEGA_EVIDENCE_CENTER_NAME = "OMEGA Evidence & Subfunction Control Center"

_NAMES = [
"Central subfunction inventory","Subfunction registration","Unique identity assignment","Identifier format validation","Metadata registration",
"Category classification","Parent-function assignment","Owner-module assignment","Subfunction description registry","Registry completeness validation",
"Operational status registry","Lifecycle state management","Activation control","Deactivation control","Suspension control",
"Reactivation control","Completion status tracking","Failure status tracking","Availability tracking","Health status tracking",
"Version registry","Version comparison","Change registration","Change approval tracking","Change history",
"Update coordination","Rollback reference tracking","Compatibility validation","Deprecation tracking","Integrity verification",
"Dependency registry","Dependency validation","Relationship registry","Link integrity validation","Inter-function relationship mapping",
"Input contract registry","Output contract registry","Event contract registry","Data-flow mapping","Circular dependency detection",
"Permission registry","Access policy mapping","Role assignment tracking","Authorization evidence","Execution permission tracking",
"Approval requirement mapping","Policy compliance tracking","Privilege review","Access history","Permission revocation tracking",
"Task association registry","Task assignment tracking","Queue association tracking","Schedule association tracking","Dispatch request tracking",
"Execution state tracking","Result association registry","Retry history tracking","Timeout evidence","Cancellation tracking",
"Audit event registry","Action history","Lifecycle event history","Execution event history","Decision reference history",
"Approval evidence history","Error event history","Security event history","Audit integrity verification","Audit export preparation",
"Availability monitoring","Performance evidence collection","Resource usage tracking","Error detection records","Anomaly evidence tracking",
"Failure monitoring","Dependency health monitoring","Heartbeat tracking","Diagnostic evidence registry","Health report generation",
"Result validation registry","Output completeness validation","Output correctness tracking","Completion evidence validation","Requirement traceability",
"Consistency validation","Duplicate detection","Cross-registry reconciliation","Expected-versus-actual comparison","Quality report generation",
"Global subfunction dashboard data","Central control overview","Global status aggregation","Cross-function control","Orchestration registry",
"Priority tracking","Capacity tracking","Recovery tracking","Compliance evidence tracking","Global OMEGA integrity assessment"
]

class OmegaEvidenceFunctionRegistry:
    parent = {
        "function_id": OMEGA_EVIDENCE_CENTER_ID,
        "name": OMEGA_EVIDENCE_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
        "depends_on": [
            "pico.omega.central_brain",
            "omega.decision_center",
            "omega.governance_security_center",
            "omega.execution_operations_center",
        ],
    }

    def __init__(self) -> None:
        self._items = tuple({
            "function_id": f"{OMEGA_EVIDENCE_CENTER_ID}.{i:03d}",
            "parent_function_id": OMEGA_EVIDENCE_CENTER_ID,
            "name": name, "kind": "subfunction", "sequence": i, "status": "registered",
        } for i, name in enumerate(_NAMES, 1))
        self.validate()

    def list_subfunctions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._items]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        return next((dict(item) for item in self._items if item["function_id"] == function_id), None)

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._items]
        sequences = [item["sequence"] for item in self._items]
        if len(self._items) != 100 or len(ids) != len(set(ids)) or sequences != list(range(1, 101)):
            raise ValueError("OMEGA Evidence Center must contain exactly 100 unique ordered subfunctions")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._items):
            raise ValueError("Evidence Center subfunction parent linkage is invalid")
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": 100, "linked_count": 100,
            "depends_on": list(self.parent["depends_on"]), "valid": True,
        }
