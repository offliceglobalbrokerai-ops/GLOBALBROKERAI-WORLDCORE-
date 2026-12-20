from worldcore.legal_esbirka_mapper import map_esbirka_record


def test_maps_act_version_dates_and_fragment_links():
    source = {
        "typ": "právní-akt-znění",
        "iri": "urn:version:1",
        "akt-iri": "urn:act:1",
        "akt-citace": "1/2024 Sb.",
        "znění-id": 12,
        "znění-datum-účinnosti-od": "2024-01-01",
        "znění-datum-účinnosti-do": "2024-12-31",
        "právní-akt-znění-fragment": [{"iri": "urn:fragment:1"}],
    }
    mapped = map_esbirka_record(source)
    assert mapped["record_family"] == "act_version"
    assert mapped["effective_from"] == "2024-01-01"
    assert mapped["references"]["version_fragments"] == ["urn:fragment:1"]


def test_maps_fragment_text_without_confusing_it_with_hierarchy():
    mapped = map_esbirka_record({
        "typ": "právní-akt-fragment",
        "iri": "urn:text:1",
        "fragment-id": 9,
        "fragment-text": "Text ustanovení.",
        "fragment-base": {"iri": "urn:text:0"},
    })
    assert mapped["record_family"] == "text_fragment"
    assert mapped["text"] == "Text ustanovení."
    assert mapped["references"]["base_fragment"] == ["urn:text:0"]


def test_unknown_source_type_is_preserved_as_unmapped():
    mapped = map_esbirka_record({"typ": "nový-typ", "iri": "urn:new:1", "extra": "x"})
    assert mapped["record_family"] == "unmapped"
    assert mapped["unmapped_fields"] == ["extra", "iri", "typ"]


def test_rejects_record_without_stable_source_iri():
    import pytest
    with pytest.raises(ValueError, match="iri"):
        map_esbirka_record({"typ": "právní-akt-fragment"})
