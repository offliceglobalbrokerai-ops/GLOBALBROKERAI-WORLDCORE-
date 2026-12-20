from worldcore.legal_metadata_audit import audit_metadata


def metadata(**overrides):
    record = {
        "source_iri": "urn:metadata:1",
        "record_family": "legal_act_metadata",
        "metadata_id": "meta-1",
        "act_iri": "urn:act:1",
        "official_citation": "1/2025 Sb.",
        "title": "Testovací zákon",
        "eli": "https://example.test/eli/1/2025",
        "effective_from": "2025-01-01",
        "effective_to": None,
        "valid_from": "2024-12-01",
        "valid_to": None,
    }
    record.update(overrides)
    return record


def act():
    return {"source_iri": "urn:act:1", "record_family": "legal_act"}


def test_valid_metadata_and_act_reference_pass():
    report = audit_metadata([act(), metadata()])
    assert report["passed"] is True
    assert report["issue_count"] == 0


def test_missing_metadata_id_is_issue():
    report = audit_metadata([act(), metadata(metadata_id=None)])
    assert "metadata_id_missing" in {x["code"] for x in report["issues"]}


def test_duplicate_metadata_id_is_issue():
    second = metadata(source_iri="urn:metadata:2")
    report = audit_metadata([act(), metadata(), second])
    assert "duplicate_metadata_id" in {x["code"] for x in report["issues"]}


def test_missing_act_is_warning_not_assumed_valid():
    report = audit_metadata([metadata()])
    assert report["passed"] is True
    assert "metadata_act_not_imported" in {x["code"] for x in report["warnings"]}


def test_wrong_act_family_is_issue():
    report = audit_metadata([
        {"source_iri": "urn:act:1", "record_family": "act_version"},
        metadata(),
    ])
    assert "metadata_act_wrong_family" in {x["code"] for x in report["issues"]}


def test_invalid_calendar_date_is_issue():
    report = audit_metadata([act(), metadata(effective_from="2025-02-30")])
    assert "metadata_date_invalid" in {x["code"] for x in report["issues"]}


def test_reversed_effective_interval_is_issue():
    report = audit_metadata([act(), metadata(effective_from="2025-03-01", effective_to="2025-02-01")])
    assert "metadata_date_interval_invalid" in {x["code"] for x in report["issues"]}


def test_missing_eli_is_warning_and_does_not_prove_completeness():
    report = audit_metadata([act(), metadata(eli=None)])
    assert "metadata_eli_missing" in {x["code"] for x in report["warnings"]}
    assert report["legal_completeness_proven"] is False
