"""Tenant context and deny-by-default organization authorization.

Tenant identity is resolved from an authenticated user plus an existing membership.
A caller-supplied tenant identifier is only a selector; it never grants access.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from worldcore.organization_access import LEVEL, OrganizationAccessService

_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "owner": frozenset({"tenant.read", "tenant.write", "tenant.members.read", "tenant.members.manage", "tenant.settings.manage", "tenant.audit.read"}),
    "admin": frozenset({"tenant.read", "tenant.write", "tenant.members.read", "tenant.members.manage", "tenant.settings.manage", "tenant.audit.read"}),
    "member": frozenset({"tenant.read", "tenant.write", "tenant.members.read"}),
    "viewer": frozenset({"tenant.read"}),
}


@dataclass(frozen=True, slots=True)
class TenantContext:
    organization_id: str
    user_id: str
    role: str

    @property
    def tenant_id(self) -> str:
        """Canonical tenant identifier for tenant-scoped persistence APIs."""
        return self.organization_id


class TenantAccessService:
    """Resolve and enforce tenant membership and role-based resource permissions."""

    def __init__(self, organizations: OrganizationAccessService):
        self.organizations = organizations

    def resolve(self, organization_id: str, user_id: str, minimum_role: str = "member") -> TenantContext:
        if not isinstance(organization_id, str) or not organization_id.strip() or not isinstance(user_id, str) or not user_id.strip():
            raise PermissionError("An authenticated user and organization are required")
        if minimum_role not in LEVEL:
            raise ValueError("Unknown minimum organization role")
        role = self.organizations.require(organization_id, user_id, minimum_role)
        return TenantContext(organization_id=organization_id, user_id=user_id, role=role)

    def resolve_many(self, user_id: str, organization_ids: list[str]) -> tuple[TenantContext, ...]:
        """Resolve only organizations the principal belongs to; fail the whole request closed."""
        if not isinstance(user_id, str) or not user_id.strip():
            raise PermissionError("An authenticated user is required")
        if not isinstance(organization_ids, list) or len(organization_ids) > 100:
            raise ValueError("At most 100 organization IDs may be resolved")
        if any(not isinstance(value, str) or not value.strip() for value in organization_ids):
            raise ValueError("Every organization ID must be a non-empty string")
        if len(set(organization_ids)) != len(organization_ids):
            raise ValueError("Duplicate organization IDs are not allowed")
        return tuple(self.resolve(org_id, user_id, "viewer") for org_id in organization_ids)

    @staticmethod
    def require_permission(context: TenantContext, permission: str) -> None:
        if not isinstance(permission, str) or permission not in _ROLE_PERMISSIONS.get(context.role, frozenset()):
            raise PermissionError("Tenant permission denied")

    @staticmethod
    def assert_resource_tenant(resource: Mapping[str, Any], context: TenantContext) -> None:
        """Reject absent, malformed, or foreign tenant ownership metadata."""
        if not isinstance(resource, Mapping):
            raise PermissionError("Tenant-owned resource metadata is required")
        resource_tenant = resource.get("tenant_id")
        if not isinstance(resource_tenant, str) or not resource_tenant or resource_tenant != context.organization_id:
            raise PermissionError("Resource does not belong to the active organization")

    @classmethod
    def authorize_resource(cls, resource: Mapping[str, Any], context: TenantContext, permission: str) -> None:
        """Enforce both tenant ownership and the principal's organization role."""
        cls.assert_resource_tenant(resource, context)
        cls.require_permission(context, permission)
