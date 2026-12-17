"""Regression contract: optional Premium configuration must not affect Free Core."""
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.entitlements import (
    FREE_FEATURES,
    PREMIUM_FEATURES,
    feature_catalogue,
    is_feature_enabled,
    trusted_premium_grants,
)


def test_free_catalogue_is_identical_with_no_or_all_premium_grants():
    baseline = feature_catalogue()
    all_grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": ",".join(PREMIUM_FEATURES)}
    )
    configured = feature_catalogue(all_grants)

    assert configured["free_core"] == baseline["free_core"]
    assert configured["billing_required_for_free"] is False
    assert configured["remote_license_validation"] is False
    assert configured["automatic_paid_fallback"] is False
    assert tuple(configured["free_core"]["features"]) == FREE_FEATURES


def test_free_features_cannot_be_disabled_by_premium_configuration():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": ",".join(PREMIUM_FEATURES)}
    )
    for feature_id in FREE_FEATURES:
        assert is_feature_enabled(feature_id)
        assert is_feature_enabled(feature_id, trusted_grants=grants)


def test_unknown_and_unlisted_features_remain_denied():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": "unknown.feature,free.fake,admin.root"}
    )
    assert grants == frozenset()
    assert not is_feature_enabled("unknown.feature", trusted_grants=grants)
    assert not is_feature_enabled("free.fake", trusted_grants=grants)
    assert not is_feature_enabled("admin.root", trusted_grants=grants)


def test_premium_grant_does_not_claim_implementation_readiness():
    grants = trusted_premium_grants(
        {"WORLDCORE_PREMIUM_FEATURES": ",".join(PREMIUM_FEATURES)}
    )
    catalogue = feature_catalogue(grants)
    assert all(
        item["grant_enabled"] is True
        and item["implementation_status"] == "planned"
        for item in catalogue["premium"]["features"]
    )


def test_free_health_and_entitlement_api_do_not_require_billing(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    monkeypatch.setenv(
        "WORLDCORE_PREMIUM_FEATURES", ",".join(PREMIUM_FEATURES)
    )
    client = TestClient(create_app(database_path=tmp_path / "free-contract.sqlite3"))

    health = client.get("/health")
    entitlements = client.get("/entitlements")

    assert health.status_code == 200
    assert entitlements.status_code == 200
    payload = entitlements.json()
    assert payload["free_core"]["permanent"] is True
    assert payload["free_core"]["expires"] is False
    assert payload["billing_required_for_free"] is False
    assert tuple(payload["free_core"]["features"]) == FREE_FEATURES
