"""Tenant context and deny-by-default organization authorization."""
from __future__ import annotations
from dataclasses import dataclass
from worldcore.organization_access import OrganizationAccessService

@dataclass(frozen=True)
class TenantContext:
    organization_id: str
    user_id: str
    role: str

class TenantAccessService:
    """Resolve organization membership before exposing tenant-owned resources."""
    def __init__(self, organizations: OrganizationAccessService):
        self.organizations = organizations

    def resolve(self, organization_id: str, user_id: str, minimum_role: str = "member") -> TenantContext:
        if (
            not isinstance(organization_id, str)
            or not organization_id.strip()
            or not isinstance(user_id, str)
            or not user_id.strip()
        ):
            raise PermissionError("An authenticated user and organization are required")
        if minimum_role not in {"viewer", "member", "admin", "owner"}:
            raise PermissionError("A valid organization role is required")
        role = self.organizations.require(organization_id, user_id, minimum_role)
        if role not in {"viewer", "member", "admin", "owner"}:
            raise PermissionError("Organization membership returned an invalid role")
        return TenantContext(organization_id=organization_id, user_id=user_id, role=role)

    @staticmethod
    def assert_resource_tenant(resource: dict, context: TenantContext) -> None:
        if resource.get("tenant_id") != context.organization_id:
            raise PermissionError("Resource does not belong to the active organization")
