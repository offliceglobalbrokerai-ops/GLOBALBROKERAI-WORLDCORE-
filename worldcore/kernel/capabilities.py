"""Explicit, deny-by-default capability policy."""

from dataclasses import dataclass, field


@dataclass
class CapabilityPolicy:
    """Tracks explicitly granted capabilities per module.

    Unknown modules and capabilities are denied. This is an application-level
    policy boundary, not an operating-system sandbox.
    """

    grants: dict[str, set[str]] = field(default_factory=dict)

    def grant(self, module_id: str, capability: str) -> None:
        self._validate(module_id, capability)
        self.grants.setdefault(module_id, set()).add(capability)

    def revoke(self, module_id: str, capability: str) -> bool:
        allowed = self.grants.get(module_id)
        if not allowed or capability not in allowed:
            return False
        allowed.remove(capability)
        if not allowed:
            self.grants.pop(module_id, None)
        return True

    def is_allowed(self, module_id: str, capability: str) -> bool:
        return capability in self.grants.get(module_id, set())

    @staticmethod
    def _validate(module_id: str, capability: str) -> None:
        if not module_id.strip() or not capability.strip():
            raise ValueError("module_id and capability must be non-empty")
