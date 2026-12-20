from worldcore.legal_esbirka_mapper import map_esbirka_record


def test_maps_official_act_version_fields_and_references():
    mapped = map_esbirka_record({
        "typ": "právní-akt-znění",
        "iri": "esel-esb:eli/cz/sb/1000/1/2002-01-01",
        "akt-iri": "esel-esb:eli/cz/sb/1000/1",
        "akt-citace": "1/1000 Sb.",
        "znění-id": 1,
        "znění-kód": "SB-1000-0001_2002-01-01",
        "znění-dokument-id": 60423,
        "znění-datum-účinnosti-od": "2002-01-01",
        "znění-datum-účinnosti-do": "2002-12-31",
        "cis-esb-typ-znění-položka": "KONSOL",
        "cis-esb-stav-vyhlášení-aktu-položka": "PUBLIKOV",
        "právní-akt-znění-fragment": [{"iri": "urn:fragment:1"}],
        "znění-vazba-akt": [{"typ": "vazba-akt", "vazba-akt-id": 5,
                             "právní-akt-znění": {"iri": "urn:act:2"}}],
    })
    assert mapped["record_family"] == "act_version"
    assert mapped["effective_from"] == "2002-01-01"
    assert mapped["references"]["version_fragments"][0]["iri"] == "urn:fragment:1"
    assert mapped["references"]["related_versions"][0]["iri"] == "urn:act:2"


def test_maps_official_metadata_field_names_and_dates():
    mapped = map_esbirka_record({
        "typ": "právní-akt-metadata",
        "iri": "urn:metadata:1",
        "akt-iri": "urn:act:1",
        "metadata-název": "Zákon o testu",
        "metadata-název-citace": "o testu",
        "metadata-název-zkrácený": "testovací zákon",
        "metadata-datum-účinnosti-od": "2027-01-01",
        "metadata-datum-platnosti-od": "2026-01-01",
        "metadata-datum-platnosti-do": None,
        "cis-esb-územní-platnost": {"iri": "urn:scope:CR"},
    })
    assert mapped["title"] == "Zákon o testu"
    assert mapped["title_citation"] == "o testu"
    assert mapped["effective_from"] == "2027-01-01"
    assert mapped["references"]["territorial_scope"][0]["iri"] == "urn:scope:CR"


def test_maps_fragment_hierarchy_and_text_reference():
    mapped = map_esbirka_record({
        "typ": "právní-akt-znění-fragment",
        "iri": "urn:version:1/document/part_1",
        "znění-fragment-id": 199,
        "znění-fragment-předek": {"iri": "urn:parent"},
        "znění-fragment-citace": "Část 1",
        "znění-fragment-hierarchie": "/1",
        "znění-fragment-odlišná-účinnost": "2027-01-01",
        "právní-akt-fragment": {"iri": "urn:text:1", "fragment-id": 9},
    })
    assert mapped["record_family"] == "version_fragment"
    assert mapped["hierarchy"] == "/1"
    assert mapped["different_effective_date"] == "2027-01-01"
    assert mapped["references"]["text_fragment"][0]["iri"] == "urn:text:1"


def test_maps_consolidation_edges_with_source_target_and_amendment():
    mapped = map_esbirka_record({
        "typ": "právní-akt-vazba-konsolidační",
        "iri": "urn:relation:1",
        "vazba-konsolidační-id": 1,
        "vazba-konsolidační-účinnost-od": "2027-01-01",
        "cis-esb-typ-novelizační-instrukce": {"iri": "urn:instruction:ZAMENUJE"},
        "cis-esb-typ-novelizační-instrukce-položka": "ZAMENUJE",
        "znění-fragment-novela": {"iri": "urn:amendment"},
        "znění-fragment-zdroj": {"iri": "urn:source"},
        "znění-fragment-cíl": {"iri": "urn:target"},
    })
    assert mapped["record_family"] == "consolidation_relation"
    assert mapped["instruction_code"] == "ZAMENUJE"
    assert mapped["references"]["instruction_type"][0]["iri"] == "urn:instruction:ZAMENUJE"
    assert mapped["references"]["source_fragment"][0]["iri"] == "urn:source"
    assert mapped["references"]["target_fragment"][0]["iri"] == "urn:target"


def test_unknown_source_type_is_preserved_as_unmapped():
    mapped = map_esbirka_record({"typ": "nový-typ", "iri": "urn:new:1", "extra": "x"})
    assert mapped["record_family"] == "unmapped"
    assert mapped["unmapped_fields"] == ["extra", "iri", "typ"]


def test_rejects_record_without_stable_source_iri():
    import pytest
    with pytest.raises(ValueError, match="iri"):
        map_esbirka_record({"typ": "právní-akt-fragment"})
