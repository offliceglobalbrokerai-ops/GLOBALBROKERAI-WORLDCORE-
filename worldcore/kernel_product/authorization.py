"""Small fail-closed RBAC policy for the standalone Kernel Core product.

This module evaluates already-authenticated local principals. It does not
authenticate credentials, create sessions, or grant operating-system access.
"""
from __future__ import annotations

from dataclasses import dataclass


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": frozenset({
        "kernel.status.read",
        "kernel.components.read",
        "kernel.modules.read",
        "kernel.workers.read",
        "kernel.audit.read",
    }),
    "operator": frozenset({
        "kernel.status.read",
        "kernel.components.read",
        "kernel.modules.read",
        "kernel.workers.read",
        "kernel.audit.read",
        "kernel.workers.control",
    }),
    "security_admin": frozenset({
        "kernel.status.read",
        "kernel.components.read",
        "kernel.modules.read",
        "kernel.workers.read",
        "kernel.audit.read",
        "kernel.policy.manage",
        "kernel.credentials.manage",
        "kernel.sandbox.manage",
    }),
    "owner": frozenset({
        "kernel.status.read",
        "kernel.components.read",
        "kernel.modules.read",
        "kernel.workers.read",
        "kernel.audit.read",
        "kernel.workers.control",
        "kernel.policy.manage",
        "kernel.credentials.manage",
        "kernel.sandbox.manage",
        "kernel.users.manage",
        "kernel.roles.manage",
    }),
}

KNOWN_PERMISSIONS = frozenset().union(*ROLE_PERMISSIONS.values())
TENANT_SCOPED_PERMISSIONS = frozenset({
    "kernel.workers.read",
    "kernel.workers.control",
    "kernel.audit.read",
})


@dataclass(frozen=True)
class Principal:
    """Authenticated actor identity passed to authorization checks."""

    actor_id: str
    role: str
    tenant_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.actor_id, str) or not self.actor_id.strip():
            raise ValueError("actor_id must be a non-empty string")
        if self.actor_id != self.actor_id.strip() or len(self.actor_id) > 128:
            raise ValueError(
                "actor_id must be at most 128 characters without outer whitespace"
            )
        if not isinstance(self.role, str) or self.role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role")
        if self.tenant_id is not None:
            if (
                not isinstance(self.tenant_id, str)
                or not self.tenant_id.strip()
                or self.tenant_id != self.tenant_id.strip()
                or len(self.tenant_id) > 128
            ):
                raise ValueError("tenant_id must be a non-empty string of at most 128 characters")


class AuthorizationPolicy:
    """Deterministic role and tenant-scope checks; unknown permissions deny."""

    def allows(
        self,
        principal: Principal,
        permission: str,
        *,
        resource_tenant_id: str | None = None,
    ) -> bool:
        if not isinstance(principal, Principal) or not isinstance(permission, str):
            return False
        if permission not in KNOWN_PERMISSIONS:
            return False
        if permission not in ROLE_PERMISSIONS[principal.role]:
            return False
        if permission in TENANT_SCOPED_PERMISSIONS and resource_tenant_id is None:
            return False
        if resource_tenant_id is not None:
            if (
                not isinstance(resource_tenant_id, str)
                or not resource_tenant_id.strip()
                or principal.tenant_id is None
                or principal.tenant_id != resource_tenant_id
            ):
                return False
        return True

    def require(
        self,
        principal: Principal,
        permission: str,
        *,
        resource_tenant_id: str | None = None,
    ) -> None:
        if not self.allows(
            principal, permission, resource_tenant_id=resource_tenant_id
        ):
            raise PermissionError(f"permission denied: {permission}")
