"""Execution identity selector validation tests."""
import pytest

from worldcore.kernel.execution import validate_execution_identity


@pytest.mark.parametrize("tenant_id", [
    "tenant.alpha", "T-01", "customer:eu-west_1",
])
def test_execution_identity_accepts_canonical_tenant_ids(tenant_id):
    validate_execution_identity(tenant_id, "user.123")


@pytest.mark.parametrize("tenant_id", [
    "", " tenant", "../tenant", "tenant/path", "tenant\nalpha", "équipe", "x" * 129,
])
def test_execution_identity_rejects_noncanonical_tenant_ids(tenant_id):
    with pytest.raises(ValueError, match="tenant_id"):
        validate_execution_identity(tenant_id, "user.123")


@pytest.mark.parametrize("principal_id", [
    "", " user", "user/name", "user\nname", "équipe", "x" * 161,
])
def test_execution_identity_rejects_noncanonical_principal_ids(principal_id):
    with pytest.raises(ValueError, match="principal_id"):
        validate_execution_identity("tenant.alpha", principal_id)


def test_execution_identity_allows_missing_principal_for_legacy_non_pdp_mode():
    validate_execution_identity("tenant.alpha", None)


def test_execution_identity_rejects_non_string_values():
    with pytest.raises(ValueError, match="tenant_id"):
        validate_execution_identity(None, None)
    with pytest.raises(ValueError, match="principal_id"):
        validate_execution_identity("tenant.alpha", 123)
