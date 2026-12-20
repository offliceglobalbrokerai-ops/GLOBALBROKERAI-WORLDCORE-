from __future__ import annotations

import hashlib

import pytest

from worldcore.czech_legal_xml_structure_adapter import (
    CzechLegalXMLAdapterError,
    CzechLegalXMLStructureAdapter,
)


def xml(body: str, **attrs: str) -> bytes:
    base = {
        "format-id": CzechLegalXMLStructureAdapter.XML_FORMAT_ID,
        "format-version": "1.0.0",
        "schema-id": CzechLegalXMLStructureAdapter.SCHEMA_ID,
        "schema-version": "1.0.0",
        "jurisdiction-id": "CZ",
        "act-id": "1/2020",
        "version-id": "v1",
        "effective-from": "2020-01-01",
    }
    base.update(attrs)
    rendered = " ".join(f'{key}="{value}"' for key, value in base.items())
    return f"<legal-structure {rendered}>{body}</legal-structure>".encode()


def test_converts_nested_nodes_and_preserves_fragment():
    adapter = CzechLegalXMLStructureAdapter()
    raw = xml(
        '<node id="part1" type="part" label="ČÁST I" ordinal="0" source-excerpt="ČÁST I">'
        '<text></text><node id="par1" type="paragraph" label="§ 1" ordinal="0" '
        'citation-fragment="#par_1" source-excerpt="§ 1 Text"><text>Text zákona</text>'
        '</node></node>'
    )
    result = adapter.convert_with_provenance(raw)
    assert hashlib.sha256(raw).hexdigest() == result["original_xml_sha256"]
    assert result["live_esbirka_schema_compatibility_verified"] is False
    import json
    envelope = json.loads(result["normalized_json"])
    assert envelope["nodes"][1]["parent_node_id"] == "part1"
    assert envelope["nodes"][1]["citation_fragment"] == "#par_1"
    assert envelope["nodes"][1]["text"] == "Text zákona"


def test_rejects_dtd_and_entities():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(b'<!DOCTYPE x [<!ENTITY e "x">]><x/>') 


def test_rejects_wrong_format_version():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(xml('<node/>', **{"format-version": "9.0.0"}))


def test_rejects_non_czech_jurisdiction():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(xml('<node/>', **{"jurisdiction-id": "SK"}))


def test_rejects_invalid_effective_interval():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(xml('<node id="n" type="part" label="I" ordinal="0" '
                            'effective-until="2019-01-01" source-excerpt="I"><text/></node>'))


def test_rejects_duplicate_or_missing_text_child():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(xml('<node id="n" type="part" label="I" ordinal="0" '
                            'source-excerpt="I"><text/><text/></node>'))


def test_rejects_malformed_xml():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(b"<legal-structure>")


def test_rejects_unknown_nested_element():
    adapter = CzechLegalXMLStructureAdapter()
    with pytest.raises(CzechLegalXMLAdapterError):
        adapter.convert(xml('<node id="n" type="part" label="I" ordinal="0" '
                            'source-excerpt="I"><text/><unexpected/></node>'))
