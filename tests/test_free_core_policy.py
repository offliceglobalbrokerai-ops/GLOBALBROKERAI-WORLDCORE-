import pytest

from worldcore.free_core_policy import FreeCoreAccessPolicy, FreeCorePolicyError


def test_catalogue_features_are_included_without_billing():
    policy = FreeCoreAccessPolicy()
    snapshot = policy.snapshot()

    assert snapshot["permanently_free"] is True
    assert snapshot["billing_required"] is False
    assert snapshot["remote_license_required"] is False
    assert snapshot["payment_required"] is False
    assert snapshot["features"]
    assert all(policy.allows(feature) for feature in snapshot["features"])


def test_unknown_or_paid_features_are_denied_by_default():
    policy = FreeCoreAccessPolicy()

    assert policy.evaluate("workspace.personal_plus").allowed is False
    assert policy.evaluate("unknown.capability").allowed is False
    assert policy.evaluate("execution.hosted_runtime").reason == "not_in_free_core_allowlist"


def test_require_access_rejects_features_outside_free_core():
    policy = FreeCoreAccessPolicy()

    with pytest.raises(FreeCorePolicyError):
        policy.require_access("analytics.advanced")


@pytest.mark.parametrize("invalid", ["", "   ", "contains whitespace", None, 42])
def test_invalid_feature_ids_are_rejected(invalid):
    policy = FreeCoreAccessPolicy()

    with pytest.raises(FreeCorePolicyError):
        policy.evaluate(invalid)


def test_policy_is_independent_of_payment_or_remote_license_state():
    policy = FreeCoreAccessPolicy()

    # No payment, subscription, licence, or network arguments exist in this API.
    assert policy.allows("kernel.core") is True
    assert policy.allows("database.sqlite") is True
