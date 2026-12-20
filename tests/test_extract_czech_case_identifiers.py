import json

from scripts.extract_czech_case_identifiers import make_records, normalize


def test_preserves_original_case_number_and_source_locator():
    row = {"spisová značka": "  2 T 86/2016  ", "court_name": "Okresní soud"}
    records = make_records(row, "test-source", "https://example.test/data", 1)
    assert len(records) == 1
    record = records[0]
    assert record["original_value"] == "2 T 86/2016"
    assert record["identifier_type"] == "case_number"
    assert record["source"]["locator"] == "$.spisová značka"
    assert record["verification_status"] == "unverified"


def test_extracts_case_number_from_text_without_claiming_verified():
    row = {"full_text": "Rozhodnutí ve věci 21 Cdo 1234/2020 bylo vydáno."}
    records = make_records(row, "test-source", "https://example.test/decision", 7)
    assert any(r["original_value"] == "21 Cdo 1234/2020" for r in records)
    assert all(r["verification_status"] == "unverified" for r in records)


def test_ecli_is_separate_identifier_type():
    row = {"ecli": "ECLI:CZ:NS:2020:21.CDO.1234.2020.1"}
    records = make_records(row, "test-source", "https://example.test/decision", 2)
    assert records[0]["identifier_type"] == "ecli"


def test_normalization_does_not_change_source_original():
    assert normalize("  2   T 86/2016 ") == "2 T 86/2016"
    record = make_records({"case_number": " 2   T 86/2016 "}, "s", "https://example.test", 1)[0]
    assert record["original_value"] == "2   T 86/2016"
    assert record["normalized_search_value"] == "2 T 86/2016"
