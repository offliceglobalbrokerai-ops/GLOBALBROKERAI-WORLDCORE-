from worldcore.legal_hierarchy_audit import audit_hierarchy


def fragment(iri, parent=None, text="urn:text:1", hierarchy="/1"):
    refs = {"parent": [{"iri": parent}] if parent else [],
            "text_fragment": [{"iri": text}] if text else []}
    return {"source_iri": iri, "record_family": "version_fragment",
            "fragment_id": iri, "hierarchy": hierarchy, "references": refs}


def test_hierarchy_links_resolve_to_parent_and_text_fragment():
    records = [
        fragment("urn:root", text="urn:text-root"),
        fragment("urn:child", parent="urn:root", text="urn:text-child"),
        {"source_iri": "urn:text-root", "record_family": "text_fragment", "fragment_id": 1},
        {"source_iri": "urn:text-child", "record_family": "text_fragment", "fragment_id": 2},
    ]
    report = audit_hierarchy(records)
    assert report["passed"] is True
    assert report["warning_count"] == 0


def test_missing_parent_and_text_are_warnings_not_invented_links():
    report = audit_hierarchy([fragment("urn:child", parent="urn:missing", text=None)])
    codes = {item["code"] for item in report["warnings"]}
    assert "parent_not_imported" in codes
    assert "missing_text_fragment_reference" in codes
    assert report["passed"] is True


def test_parent_cycle_is_an_error():
    report = audit_hierarchy([
        fragment("urn:a", parent="urn:b"),
        fragment("urn:b", parent="urn:a"),
    ])
    assert report["passed"] is False
    assert any(item["code"] == "hierarchy_parent_cycle" for item in report["issues"])


def test_wrong_family_parent_or_text_reference_is_an_error():
    records = [
        fragment("urn:child", parent="urn:not-fragment", text="urn:not-text"),
        {"source_iri": "urn:not-fragment", "record_family": "legal_act"},
        {"source_iri": "urn:not-text", "record_family": "version_fragment"},
    ]
    report = audit_hierarchy(records)
    codes = {item["code"] for item in report["issues"]}
    assert "parent_reference_wrong_family" in codes
    assert "text_reference_wrong_family" in codes
