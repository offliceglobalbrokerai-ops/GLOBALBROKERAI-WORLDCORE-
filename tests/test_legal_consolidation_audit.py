from worldcore.legal_consolidation_audit import audit_consolidation_relations


def relation():
    return {
        "source_iri": "urn:relation:1",
        "record_family": "consolidation_relation",
        "relation_id": 1,
        "effective_from": "2027-01-01",
        "instruction_code": "ZAMENUJE",
        "references": {
            "amendment_fragment": [{"iri": "urn:amendment"}],
            "source_fragment": [{"iri": "urn:source"}],
            "target_fragment": [{"iri": "urn:target"}],
        },
    }


def fragment(iri):
    return {"source_iri": iri, "record_family": "version_fragment", "fragment_id": iri}


def test_complete_consolidation_relation_resolves_all_three_fragments():
    report = audit_consolidation_relations([
        relation(), fragment("urn:amendment"), fragment("urn:source"), fragment("urn:target")
    ])
    assert report["passed"] is True
    assert report["issue_count"] == 0
    assert report["warning_count"] == 0


def test_unimported_consolidation_endpoints_are_warnings():
    report = audit_consolidation_relations([relation()])
    assert report["passed"] is True
    assert report["warning_count"] == 3
    assert all(item["code"] == "consolidation_endpoint_not_imported" for item in report["warnings"])


def test_missing_endpoint_is_an_error_not_an_assumed_relationship():
    item = relation()
    item["references"]["target_fragment"] = []
    report = audit_consolidation_relations([item])
    assert report["passed"] is False
    assert any(item["code"] == "consolidation_endpoint_cardinality" for item in report["issues"])


def test_endpoint_of_wrong_record_family_is_an_error():
    item = relation()
    report = audit_consolidation_relations([
        item,
        fragment("urn:amendment"),
        {"source_iri": "urn:source", "record_family": "legal_act"},
        fragment("urn:target"),
    ])
    assert report["passed"] is False
    assert any(item["code"] == "consolidation_endpoint_wrong_family" for item in report["issues"])


def test_missing_effective_date_and_instruction_code_are_warnings():
    item = relation()
    item["effective_from"] = None
    item["instruction_code"] = None
    report = audit_consolidation_relations([item])
    codes = {entry["code"] for entry in report["warnings"]}
    assert "consolidation_effective_date_missing" in codes
    assert "consolidation_instruction_code_unverified" in codes


def test_unknown_instruction_code_is_reported_as_unverified():
    item = relation()
    item["instruction_code"] = "NOT_IN_VERIFIED_CATALOG"
    report = audit_consolidation_relations([item])
    assert report["passed"] is True
    assert any(
        entry["code"] == "consolidation_instruction_code_unverified"
        for entry in report["warnings"]
    )


def test_known_instruction_code_is_not_reported_as_unverified():
    report = audit_consolidation_relations([relation()])
    assert not any(
        entry["code"] == "consolidation_instruction_code_unverified"
        for entry in report["warnings"]
    )
