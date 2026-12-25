"""Commercial licensing acceptance tests for the current entitlement boundary.

These tests verify only capabilities implemented by the current repository:
permanent local Free Core and operator-controlled Premium grants. They do not
pretend that signed commercial licences, checkout, renewals or billing exist.
"""
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.entitlements import (
    FREE_FEATURES,
    PREMIUM_FEATURES,
    feature_catalogue,
    is_feature_enabled,
    trusted_premium_grants,
)


def test_free_core_is_independent_of_premium_license_configuration():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": ",".join(PREMIUM_FEATURES)}
    )
    for feature in FREE_FEATURES:
        assert is_feature_enabled(feature, trusted_grants=grants) is True


def test_premium_requires_an_exact_server_side_allowlist_entry():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": "analytics.advanced,*,premium.all"}
    )
    assert grants == frozenset({"analytics.advanced"})
    assert is_feature_enabled("analytics.advanced", trusted_grants=grants) is True
    for feature in PREMIUM_FEATURES:
        if feature != "analytics.advanced":
            assert is_feature_enabled(feature, trusted_grants=grants) is False


def test_unknown_and_malformed_license_identifiers_are_denied():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": "unknown.feature,*,analytics.advanced;workspace.multi_tenant"}
    )
    assert grants == frozenset()
    assert is_feature_enabled("unknown.feature", trusted_grants=grants) is False
    assert is_feature_enabled("analytics.advanced", trusted_grants=grants) is False


def test_premium_grant_never_claims_implementation_readiness():
    feature = PREMIUM_FEATURES[0]
    catalogue = feature_catalogue(frozenset({feature}))
    entries = {item["feature_id"]: item for item in catalogue["premium"]["features"]}
    assert entries[feature]["grant_enabled"] is True
    assert entries[feature]["implementation_status"] == "planned"
    assert "not proof" in catalogue["premium"]["notice"]


def test_free_core_has_no_expiry_remote_license_or_billing_dependency():
    catalogue = feature_catalogue()
    assert catalogue["free_core"]["permanent"] is True
    assert catalogue["free_core"]["expires"] is False
    assert catalogue["billing_required_for_free"] is False
    assert catalogue["remote_license_validation"] is False
    assert catalogue["automatic_paid_fallback"] is False


def test_entitlements_api_does_not_accept_client_supplied_premium_grants(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_PREMIUM_FEATURES", raising=False)
    client = TestClient(create_app(database_path=tmp_path / "licensing-acceptance.db"))

    response = client.get(
        "/entitlements",
        params={"feature": "analytics.advanced", "grant": "true", "license": "valid"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert all(item["grant_enabled"] is False for item in payload["premium"]["features"])
    assert all(item["implementation_status"] == "planned" for item in payload["premium"]["features"])
