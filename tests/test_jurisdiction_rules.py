from worldcore.jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry


def rule(**kwargs):
    values = dict(country_code="cz", jurisdiction_code="country", rule_type="sales",
                  rule_id="consumer-sales", version=1)
    values.update(kwargs)
    return JurisdictionRule(**values)


def active_rule(**kwargs):
    values = dict(status="active", decision="allow",
                  source_reference="https://example.invalid/law",
                  source_publisher="Example authority",
                  reviewed_at="2026-01-01T00:00:00Z",
                  review_due_at="2027-01-01T00:00:00Z",
                  reviewer="legal-reviewer", owner="compliance-owner")
    values.update(kwargs)
    return rule(**values)


def test_missing_rule_requires_manual_review(tmp_path):
    result = JurisdictionRuleRegistry(tmp_path / "rules.db").evaluate(
        "CZ", "COUNTRY", "sales", "consumer-sales")
    assert result["decision"] == "manual_review_required"
    assert result["reason"] == "rule_missing"


def test_unverified_rule_never_allows(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(rule(decision="allow"))
    result = registry.evaluate("CZ", "COUNTRY", "sales", "consumer-sales")
    assert result["decision"] == "manual_review_required"
    assert result["reason"] == "rule_not_active"


def test_active_reviewed_rule_can_return_explicit_decision(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(active_rule())
    result = registry.evaluate("CZ", "COUNTRY", "sales", "consumer-sales",
                               at="2026-06-01T00:00:00Z")
    assert result["decision"] == "allow"
    assert result["reason"] == "active_reviewed_rule"


def test_expired_rule_requires_manual_review(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(active_rule(effective_until="2026-05-01T00:00:00Z"))
    result = registry.evaluate("CZ", "COUNTRY", "sales", "consumer-sales",
                               at="2026-06-01T00:00:00Z")
    assert result["decision"] == "manual_review_required"
    assert result["reason"] == "expired"


def test_overdue_review_requires_manual_review(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(active_rule(review_due_at="2026-05-01T00:00:00Z"))
    result = registry.evaluate("CZ", "COUNTRY", "sales", "consumer-sales",
                               at="2026-06-01T00:00:00Z")
    assert result["reason"] == "review_overdue"


def test_future_rule_requires_manual_review(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(active_rule(effective_from="2027-01-01T00:00:00Z"))
    result = registry.evaluate("CZ", "COUNTRY", "sales", "consumer-sales",
                               at="2026-06-01T00:00:00Z")
    assert result["reason"] == "not_yet_effective"


def test_versions_are_immutable(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(rule())
    registry.register(rule(version=2, status="reviewed"))
    assert registry.get("CZ", "COUNTRY", "sales", "consumer-sales")["version"] == 2
    assert registry.get("CZ", "COUNTRY", "sales", "consumer-sales", 1)["version"] == 1


def test_non_increasing_version_rejected(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(rule())
    try:
        registry.register(rule())
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate version accepted")


def test_active_rule_requires_review_provenance(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    try:
        registry.register(rule(status="active", decision="allow"))
    except ValueError:
        pass
    else:
        raise AssertionError("active rule without evidence accepted")


def test_invalid_dates_and_decisions_rejected(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    for item in (rule(effective_from="tomorrow"), rule(decision="approved"),
                 rule(effective_from="2026-01-01T00:00:00",
                      effective_until="2027-01-01T00:00:00Z")):
        try:
            registry.register(item)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid rule accepted")


def test_json_parameters_are_persisted(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(rule(parameters={"threshold": 10, "mode": "manual"}))
    assert registry.get("CZ", "COUNTRY", "sales", "consumer-sales")["parameters"]["threshold"] == 10


def test_status_never_claims_global_coverage(tmp_path):
    status = JurisdictionRuleRegistry(tmp_path / "rules.db").registry_status()
    assert status["record_count"] == 0
    assert status["global_coverage_complete"] is False
    assert status["legal_compliance_certified"] is False



def test_review_schedule_reports_overdue_upcoming_and_expired_latest_rules(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(active_rule(rule_id="overdue", review_due_at="2026-05-01T00:00:00Z"))
    registry.register(active_rule(rule_id="upcoming", review_due_at="2026-06-20T00:00:00Z"))
    registry.register(active_rule(rule_id="expired", effective_until="2026-05-15T00:00:00Z"))
    registry.register(active_rule(rule_id="versioned", version=1, review_due_at="2026-05-01T00:00:00Z"))
    registry.register(active_rule(rule_id="versioned", version=2, review_due_at="2027-01-01T00:00:00Z"))

    report = registry.review_schedule(at="2026-06-01T00:00:00Z", window_days=30)
    by_id = {item["rule_id"]: item for item in report["items"]}
    assert by_id["overdue"]["review_state"] == "overdue"
    assert by_id["upcoming"]["review_state"] == "due_soon"
    assert by_id["expired"]["validity_state"] == "expired"
    assert by_id["versioned"]["version"] == 2
    assert by_id["versioned"]["review_state"] == "current"


def test_review_schedule_flags_missing_deadline_and_validates_window(tmp_path):
    registry = JurisdictionRuleRegistry(tmp_path / "rules.db")
    registry.register(rule(status="reviewed"))
    report = registry.review_schedule(at="2026-06-01T00:00:00Z")
    assert report["items"][0]["review_state"] == "missing_due_date"
    assert report["counts"]["missing_due_date"] == 1
    try:
        registry.review_schedule(window_days=366)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid review window accepted")
