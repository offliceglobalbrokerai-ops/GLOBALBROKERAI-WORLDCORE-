import pytest

from worldcore.tenant_access import TenantAccessService


class FakeOrganizations:
    def require(self, organization_id, user_id, minimum_role):
        return "member"


@pytest.mark.parametrize(
    ("organization_id", "user_id"),
    [
        ("", "user-1"),
        ("   ", "user-1"),
        ("org-1", ""),
        ("org-1", "   "),
        (None, "user-1"),
        ("org-1", None),
    ],
)
def test_tenant_resolution_rejects_missing_or_blank_identity(
    organization_id, user_id
):
    service = TenantAccessService(FakeOrganizations())

    with pytest.raises(PermissionError, match="authenticated user"):
        service.resolve(organization_id, user_id)


def test_tenant_resource_must_match_resolved_organization():
    from worldcore.tenant_access import TenantContext

    context = TenantContext(
        organization_id="org-a", user_id="user-1", role="member"
    )

    with pytest.raises(PermissionError, match="active organization"):
        TenantAccessService.assert_resource_tenant(
            {"tenant_id": "org-b"}, context
        )


@pytest.mark.parametrize(
    "minimum_role", ["", "superuser", "GLOBAL_ADMIN", None, [], {}, 1]
)
def test_tenant_resolution_rejects_unknown_minimum_role(minimum_role):
    service = TenantAccessService(FakeOrganizations())

    with pytest.raises(PermissionError, match="valid organization role"):
        service.resolve("org-1", "user-1", minimum_role)


@pytest.mark.parametrize("returned_role", ["global_admin", None, [], {}, 1])
def test_tenant_resolution_rejects_invalid_role_returned_by_membership_service(
    returned_role,
):
    class InvalidRoleOrganizations:
        def require(self, organization_id, user_id, minimum_role):
            return returned_role

    service = TenantAccessService(InvalidRoleOrganizations())
    with pytest.raises(PermissionError, match="invalid role"):
        service.resolve("org-1", "user-1")


@pytest.mark.parametrize(
    "resource",
    [None, [], "tenant-resource", {}, {"tenant_id": None}, {"tenant_id": "org-b"}],
)
def test_tenant_resource_boundary_rejects_malformed_or_unowned_resources(resource):
    from worldcore.tenant_access import TenantContext

    context = TenantContext(
        organization_id="org-a", user_id="user-1", role="member"
    )

    with pytest.raises(PermissionError, match="active organization"):
        TenantAccessService.assert_resource_tenant(resource, context)


@pytest.mark.parametrize(
    "context",
    [
        None,
        object(),
        type("Context", (), {
            "organization_id": "org-a",
            "user_id": "user-1",
            "role": "owner",
        })(),
    ],
)
def test_tenant_resource_boundary_requires_resolved_context_type(context):
    with pytest.raises(PermissionError, match="resolved tenant context"):
        TenantAccessService.assert_resource_tenant(
            {"tenant_id": "org-a"}, context
        )


def test_tenant_resource_boundary_rejects_invalid_context_fields():
    from worldcore.tenant_access import TenantContext

    invalid_contexts = [
        TenantContext("", "user-1", "member"),
        TenantContext("org-a", "", "member"),
        TenantContext("org-a", "user-1", "global_admin"),
    ]

    for context in invalid_contexts:
        with pytest.raises(PermissionError, match="resolved tenant context"):
            TenantAccessService.assert_resource_tenant(
                {"tenant_id": "org-a"}, context
            )
