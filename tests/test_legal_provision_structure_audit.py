from worldcore.legal_provision_structure_audit import audit_provision_structure


def provision(iri="urn:provision:1", fragment_id=1, text_ref="urn:text:1", hierarchy="/1"):
    return {
        "source_iri": iri,
        "record_family": "version_fragment",
        "fragment_id": fragment_id,
        "hierarchy": hierarchy,
        "references": {"text_fragment": [{"iri": text_ref}] if text_ref else []},
    }


def text_fragment(iri="urn:text:1", fragment_id=1, text="§ 1 Test"):
    return {"source_iri": iri, "record_family": "text_fragment", "fragment_id": fragment_id, "text": text}


def test_complete_fragment_and_text_are_structurally_valid():
    report = audit_provision_structure([provision(), text_fragment()])
    assert report["passed"] is True
    assert report["issue_count"] == 0


def test_missing_fragment_id_is_issue():
    report = audit_provision_structure([provision(fragment_id=None), text_fragment()])
    assert "fragment_id_missing" in {x["code"] for x in report["issues"]}


def test_duplicate_fragment_ids_within_family_are_issues():
    report = audit_provision_structure([
        provision(), provision(iri="urn:provision:2"),
        text_fragment(), text_fragment(iri="urn:text:2"),
    ])
    assert "duplicate_fragment_id_within_family" in {x["code"] for x in report["issues"]}


def test_malformed_hierarchy_path_is_issue():
    report = audit_provision_structure([provision(hierarchy="§ 1"), text_fragment()])
    assert "hierarchy_path_malformed" in {x["code"] for x in report["issues"]}


def test_missing_hierarchy_path_is_warning():
    report = audit_provision_structure([provision(hierarchy=None), text_fragment()])
    assert "hierarchy_path_missing" in {x["code"] for x in report["warnings"]}


def test_missing_text_reference_is_issue():
    report = audit_provision_structure([provision(text_ref=None)])
    assert "text_fragment_reference_not_exactly_one" in {x["code"] for x in report["issues"]}


def test_unimported_text_reference_is_warning():
    report = audit_provision_structure([provision(text_ref="urn:text:absent")])
    assert "text_fragment_not_imported" in {x["code"] for x in report["warnings"]}


def test_empty_text_is_issue():
    report = audit_provision_structure([provision(), text_fragment(text="  ")])
    assert "text_fragment_text_empty" in {x["code"] for x in report["issues"]}


def test_legal_completeness_is_never_claimed():
    report = audit_provision_structure([provision(), text_fragment()])
    assert report["complete_legal_text_proven"] is False
