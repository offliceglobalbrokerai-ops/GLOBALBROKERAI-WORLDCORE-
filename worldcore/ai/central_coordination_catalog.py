"""Stable, named catalog for all 500 subfunctions of AI Orchestrator main function 001."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogDefinition:
    sequence: int
    group: str
    domain: str
    name: str
    description: str
    handler_domain: str
    capability_key: str
    capability_action: str


_GROUPS = (
    {
        "group": "Central AI Control",
        "handler": "control",
        "domains": (
            "Runtime", "Control Plane", "Subfunction Registry", "Execution Policy",
            "Coordination State",
        ),
        "actions": (
            "Initialization", "Status Inspection", "Configuration Validation",
            "Dependency Resolution", "Capability Mapping", "Access Evaluation",
            "Health Assessment", "State Reconciliation", "Change Recording",
            "Recovery Planning",
        ),
    },
    {
        "group": "AI Systems Coordination",
        "handler": "models",
        "domains": ("Provider", "Model", "Routing", "Capacity", "AI Service Health"),
        "actions": (
            "Registration", "Inventory", "Compatibility Check", "Availability Assessment",
            "Selection", "Configuration Validation", "Readiness Check",
            "Performance Snapshot", "Failure Isolation", "Lifecycle Review",
        ),
    },
    {
        "group": "Request Management",
        "handler": "requests",
        "domains": (
            "Request Intake", "Request Schema", "Prompt Normalization",
            "Request Policy", "Request Privacy",
        ),
        "actions": (
            "Creation", "Validation", "Normalization", "Classification", "Authorization",
            "Deduplication", "Prioritization", "Routing Preparation", "Retention Review",
            "Outcome Recording",
        ),
    },
    {
        "group": "Process Coordination",
        "handler": "processes",
        "domains": (
            "Task Dispatcher", "Worker", "Execution Session", "Task Lease",
            "Process Recovery",
        ),
        "actions": (
            "Initialization", "Readiness Check", "Dispatch", "Claim Coordination",
            "Heartbeat Renewal", "Timeout Detection", "Failure Capture",
            "Retry Preparation", "Stale Recovery", "Completion Reconciliation",
        ),
    },
    {
        "group": "Model Collaboration Control",
        "handler": "collaboration",
        "domains": (
            "Model Comparison", "Shared Context", "Consensus", "Result Arbitration",
            "Output Quality",
        ),
        "actions": (
            "Plan Creation", "Route Validation", "Parallel Evaluation", "Result Collection",
            "Evidence Alignment", "Disagreement Detection", "Consensus Scoring",
            "Conflict Resolution", "Quality Assessment", "Decision Recording",
        ),
    },
    {
        "group": "AI Agent Coordination",
        "handler": "agents",
        "domains": (
            "Agent Registry", "Agent Role", "Agent Assignment", "Agent Handoff",
            "Agent Governance",
        ),
        "actions": (
            "Inventory", "Capability Inspection", "Availability Check", "Eligibility Evaluation",
            "Assignment Planning", "Workload Snapshot", "Handoff Validation",
            "Result Intake", "Permission Review", "Fleet Reconciliation",
        ),
    },
    {
        "group": "Central Task Distribution",
        "handler": "tasks",
        "domains": (
            "Task Intake", "Task Queue", "Task Distribution", "Task Delivery",
            "Task Persistence",
        ),
        "actions": (
            "Creation", "Validation", "Tenant Isolation", "Queue Inspection",
            "Workload Summary", "Dispatch Preparation", "Result Collection",
            "Completion Review", "Retention Inspection", "State Reconciliation",
        ),
    },
    {
        "group": "Priority & Dependency Control",
        "handler": "priority",
        "domains": (
            "Priority Policy", "Dependency Graph", "Readiness Gate", "Scheduling Fairness",
            "Service Level",
        ),
        "actions": (
            "Evaluation", "Assignment", "Update", "Inspection", "Conflict Detection",
            "Cycle Prevention", "Readiness Calculation", "Queue Ordering",
            "Deadline Assessment", "Policy Reconciliation",
        ),
    },
    {
        "group": "Workflow Coordination",
        "handler": "workflows",
        "domains": (
            "Workflow Definition", "Workflow Approval", "Workflow Orchestration",
            "Workflow Lifecycle", "Workflow Recovery",
        ),
        "actions": (
            "Creation", "Validation", "Tenant Ownership Check", "Dependency Planning",
            "Approval Gate", "Dispatch", "Step Reconciliation", "Pause Control",
            "Resume Control", "Cancellation",
        ),
    },
    {
        "group": "Central Oversight & Control",
        "handler": "monitoring",
        "domains": (
            "Runtime Metrics", "Service Health", "Execution Evidence", "Audit Integrity",
            "Governance Compliance",
        ),
        "actions": (
            "Collection", "Aggregation", "Status Reporting", "Anomaly Inspection",
            "Failure Analysis", "Integrity Verification", "Tenant Evidence Retrieval",
            "Change Traceability", "Readiness Assessment", "Oversight Reporting",
        ),
    },
)


def build_catalog() -> tuple[CatalogDefinition, ...]:
    definitions: list[CatalogDefinition] = []
    sequence = 1
    for group_index, group in enumerate(_GROUPS, start=1):
        domains = group["domains"]
        actions = group["actions"]
        if len(domains) != 5 or len(actions) != 10:
            raise RuntimeError("Each AI Orchestrator group must define exactly 50 capabilities")
        for domain_index, domain in enumerate(domains, start=1):
            for action_index, action in enumerate(actions, start=1):
                name = f"{domain} {action}"
                definitions.append(CatalogDefinition(
                    sequence=sequence,
                    group=group["group"],
                    domain=domain,
                    name=name,
                    description=(
                        f"Performs {action.lower()} for the {domain.lower()} domain "
                        f"within {group['group']} of AI Orchestrator main function 001."
                    ),
                    handler_domain=group["handler"],
                    capability_key=f"001.{group_index:02d}.{domain_index:02d}.{action_index:02d}",
                    capability_action=action,
                ))
                sequence += 1
    if len(definitions) != 500:
        raise RuntimeError(
            f"AI Orchestrator catalog must contain 500 entries, got {len(definitions)}"
        )
    if len({item.name for item in definitions}) != 500:
        raise RuntimeError("AI Orchestrator catalog names must be unique")
    if len({item.capability_key for item in definitions}) != 500:
        raise RuntimeError("AI Orchestrator capability keys must be unique")
    return tuple(definitions)


CATALOG = build_catalog()
CATALOG_BY_SEQUENCE = {item.sequence: item for item in CATALOG}
