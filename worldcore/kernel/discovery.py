"""Bounded self-discovery from explicitly supplied WORLDCORE snapshots.

This module never scans the host, imports plugin code, executes commands, or
connects to external systems. Callers decide which trusted kernel metadata to
provide; all findings are descriptive and non-executable.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Mapping, Sequence
from uuid import uuid4


@dataclass(frozen=True)
class DiscoveryFinding:
    finding_id: str
    category: str
    severity: str
    subject: str
    description: str
    recommendation: str


@dataclass(frozen=True)
class DiscoveryReport:
    report_id: str
    generated_at: str
    module_count: int
    enabled_module_count: int
    capability_grant_count: int
    event_type_count: int
    findings: tuple[DiscoveryFinding, ...]
    inventory: Mapping[str, object]


@dataclass(frozen=True)
class DiscoveryPolicy:
    max_modules: int = 2000
    max_grants: int = 10000
    max_event_names: int = 2000
    max_findings: int = 500
    max_text_length: int = 1000


class SystemDiscovery:
    """Create an evidence-bounded inventory and improvement backlog."""

    def __init__(self, policy: DiscoveryPolicy | None = None) -> None:
        self.policy = policy or DiscoveryPolicy()

    def inspect(self, snapshot: Mapping[str, object]) -> DiscoveryReport:
        if not isinstance(snapshot, Mapping):
            raise TypeError("snapshot must be a mapping")
        modules = self._sequence(snapshot.get("modules", ()), "modules", self.policy.max_modules)
        grants = self._sequence(snapshot.get("capability_grants", ()), "capability_grants", self.policy.max_grants)
        event_names = self._sequence(snapshot.get("event_names", ()), "event_names", self.policy.max_event_names)
        audit = snapshot.get("audit_integrity")
        health = snapshot.get("health")
        configs = self._sequence(snapshot.get("configuration_keys", ()), "configuration_keys", 2000)

        module_map: dict[str, Mapping[str, object]] = {}
        for item in modules:
            if not isinstance(item, Mapping):
                raise ValueError("each module entry must be a mapping")
            module_id = self._text(item.get("module_id"), "module_id")
            if module_id in module_map:
                raise ValueError("duplicate module_id in discovery snapshot")
            module_map[module_id] = item

        findings: list[DiscoveryFinding] = []

        def add(category: str, severity: str, subject: str, description: str, recommendation: str) -> None:
            if len(findings) >= self.policy.max_findings:
                return
            findings.append(DiscoveryFinding(
                finding_id=str(uuid4()), category=category, severity=severity,
                subject=subject[:self.policy.max_text_length],
                description=description[:self.policy.max_text_length],
                recommendation=recommendation[:self.policy.max_text_length],
            ))

        enabled = 0
        for module_id, item in module_map.items():
            state = self._text(item.get("state", "unknown"), "module state")
            if state == "enabled":
                enabled += 1
            dependencies = item.get("dependencies", ())
            if not isinstance(dependencies, (tuple, list)):
                raise ValueError("module dependencies must be a list or tuple")
            for dependency in dependencies:
                dependency_id = self._text(dependency, "dependency")
                if dependency_id not in module_map:
                    add("dependency", "high", module_id,
                        f"Module declares missing dependency: {dependency_id}.",
                        "Reconcile the module manifest and dependency registry before enabling it.")

        grant_pairs: set[tuple[str, str]] = set()
        for grant in grants:
            if not isinstance(grant, (tuple, list)) or len(grant) != 2:
                raise ValueError("each capability grant must be a two-item pair")
            module_id = self._text(grant[0], "grant module_id")
            capability = self._text(grant[1], "capability")
            grant_pairs.add((module_id, capability))
            if module_id not in module_map:
                add("authorization", "high", module_id,
                    f"Capability grant references an unknown module: {capability}.",
                    "Review and reconcile the persisted grant with the module registry.")

        if not modules:
            add("inventory", "medium", "kernel",
                "The supplied snapshot contains no module inventory.",
                "Connect the discovery adapter to the kernel registry snapshot.")
        if audit is False or (isinstance(audit, Mapping) and audit.get("ok") is False):
            add("audit", "critical", "audit-chain",
                "The supplied audit integrity result reports a problem.",
                "Stop automated changes and investigate the audit chain before proceeding.")
        elif audit is None:
            add("observability", "low", "audit-chain",
                "No audit-integrity result was included in this snapshot.",
                "Include the kernel audit integrity summary in the next discovery snapshot.")

        if health is None:
            add("observability", "low", "kernel-health",
                "No kernel health summary was included in this snapshot.",
                "Provide a bounded health summary through the authorized kernel adapter.")
        elif isinstance(health, Mapping) and health.get("ok") is False:
            add("health", "high", "kernel-health",
                "The supplied kernel health summary reports a degraded state.",
                "Investigate the reported health details before approving evolution proposals.")

        inventory = {
            "module_ids": tuple(sorted(module_map)),
            "module_states": {
                module_id: str(item.get("state", "unknown"))
                for module_id, item in sorted(module_map.items())
            },
            "declared_dependency_count": sum(
                len(item.get("dependencies", ())) for item in module_map.values()
            ),
            "capability_grant_count": len(grant_pairs),
            "event_type_count": len({self._text(name, "event name") for name in event_names}),
            "configuration_key_count": len({self._text(key, "configuration key") for key in configs}),
            "health_included": health is not None,
            "audit_integrity_included": audit is not None,
        }
        return DiscoveryReport(
            report_id=str(uuid4()),
            generated_at=datetime.now(UTC).isoformat(),
            module_count=len(module_map),
            enabled_module_count=enabled,
            capability_grant_count=len(grant_pairs),
            event_type_count=int(inventory["event_type_count"]),
            findings=tuple(findings),
            inventory=inventory,
        )

    @staticmethod
    def _sequence(value: object, name: str, maximum: int) -> Sequence[object]:
        if not isinstance(value, (tuple, list)):
            raise ValueError(f"{name} must be a list or tuple")
        if len(value) > maximum:
            raise ValueError(f"{name} exceeds the configured discovery limit")
        return value

    def _text(self, value: object, name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
        if len(value) > self.policy.max_text_length:
            raise ValueError(f"{name} exceeds the configured text limit")
        return value.strip()
