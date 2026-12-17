from worldcore.entitlements import (
    FREE_FEATURES, PREMIUM_FEATURES, feature_catalogue, is_feature_enabled,
    trusted_premium_grants,
)


def test_free_features_are_always_enabled():
    for feature in FREE_FEATURES:
        assert is_feature_enabled(feature)


def test_free_core_has_no_expiry_or_billing_dependency():
    catalogue = feature_catalogue()
    assert catalogue["tier"] == "free"
    assert catalogue["free_core"]["permanent"] is True
    assert catalogue["free_core"]["expires"] is False
    assert catalogue["billing_required_for_free"] is False
    assert catalogue["remote_license_validation"] is False
    assert catalogue["automatic_paid_fallback"] is False


def test_premium_features_are_denied_without_trusted_grant():
    for feature in PREMIUM_FEATURES:
        assert not is_feature_enabled(feature)


def test_premium_feature_requires_explicit_trusted_grant():
    feature = PREMIUM_FEATURES[0]
    assert is_feature_enabled(feature, trusted_grants=frozenset({feature}))


def test_trusted_grants_are_read_from_server_allowlist_only():
    grants = trusted_premium_grants({
        "WORLDCORE_PREMIUM_FEATURES": "analytics.advanced, unknown.feature, ,workspace.team_collaboration"
    })
    assert grants == frozenset({"analytics.advanced", "workspace.team_collaboration"})
    assert is_feature_enabled("analytics.advanced", trusted_grants=grants)
    assert not is_feature_enabled("intelligence.semantic_search", trusted_grants=grants)


def test_unknown_features_are_denied():
    assert not is_feature_enabled("unknown.feature")


def test_catalogue_distinguishes_grant_from_implementation_status():
    feature = PREMIUM_FEATURES[0]
    catalogue = feature_catalogue(frozenset({feature}))
    entries = {item["feature_id"]: item for item in catalogue["premium"]["features"]}
    assert entries[feature]["grant_enabled"] is True
    assert entries[feature]["implementation_status"] == "planned"
    assert entries[PREMIUM_FEATURES[1]]["grant_enabled"] is False
    assert "not proof" in catalogue["premium"]["notice"]
