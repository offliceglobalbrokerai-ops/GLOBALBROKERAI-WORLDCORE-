import hashlib
import json

import pytest

from worldcore.justice_json_parser import (
    JusticeJSONParserError,
    parse_justice_json_document,
)


BODY = json.dumps({
    "decision": {
        "court": "Okresní soud v Mostě",
        "date": "2020-09-22",
        "identifier": "14 C 263/2020-19",
        "kind": "judgment",
    }
}, ensure_ascii=False).encode("utf-8")
PATHS = {
    "court_name_original": "/decision/court",
    "decision_date": "/decision/date",
    "docket_number": "/decision/identifier",
    "decision_type": "/decision/kind",
}


def test_explicit_json_pointers_extract_labelled_text_and_bind_raw_hash():
    result = parse_justice_json_document(BODY, "application/json; charset=utf-8",
                                         field_paths=PATHS)
    assert result["extracted_text"] == (
        "Soud: Okresní soud v Mostě\n"
        "Datum vydání: 2020-09-22\n"
        "Číslo jednací: 14 C 263/2020-19\n"
        "Rozsudek"
    )
    assert result["raw_body_sha256"] == hashlib.sha256(BODY).hexdigest()
    assert result["field_evidence"]["docket_number"]["json_pointer"] == (
        "/decision/identifier"
    )
    assert result["canonical_record_promotion_allowed"] is False
    assert result["legal_reuse_approved"] is False


def test_vendor_json_media_type_is_supported():
    result = parse_justice_json_document(
        BODY, "application/vnd.example+json", field_paths=PATHS
    )
    assert result["content_type"] == "application/vnd.example+json"


@pytest.mark.parametrize("body", [
    b'{"a":1,"a":2}',
    b'{"a":NaN}',
    b'{"a":Infinity}',
    b'{"a":1} trailing',
    b'{"a":',
])
def test_duplicate_keys_nonstandard_constants_and_malformed_json_are_rejected(body):
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(body, "application/json", field_paths={"court_name_original": "/a"})


def test_non_utf8_and_non_object_top_level_are_rejected():
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(b'{"x":"\xff"}', "application/json",
                                     field_paths={"court_name_original": "/x"})
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(b'[]', "application/json",
                                     field_paths={"court_name_original": "/0"})


def test_wrong_media_type_and_size_limit_are_rejected():
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "text/html", field_paths=PATHS)
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json", field_paths=PATHS,
                                    max_bytes=10)


def test_missing_path_non_text_value_and_unknown_field_are_rejected():
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json",
                                    field_paths={"court_name_original": "/missing"})
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json",
                                    field_paths={"court_name_original": "/decision"})
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json",
                                    field_paths={"author": "/decision/court"})


def test_depth_node_limits_and_decision_type_allowlist():
    nested = b'{"a":{"b":{"c":"x"}}}'
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(nested, "application/json",
                                    field_paths={"court_name_original": "/a/b/c"},
                                    max_depth=2)
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json", field_paths=PATHS,
                                    max_nodes=2)
    unknown_type = json.dumps({"kind": "maybe"}).encode()
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(
            unknown_type, "application/json",
            field_paths={"decision_type": "/kind"},
        )


def test_invalid_pointer_escape_and_array_index_are_rejected():
    body = b'{"a/b":["value"]}'
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(body, "application/json",
                                    field_paths={"court_name_original": "/a~2b"})
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(body, "application/json",
                                    field_paths={"court_name_original": "/a~1b/01"})


def test_parser_output_flows_into_existing_candidate_extractor():
    from worldcore.justice_identity_candidate_extractor import (
        build_identity_verification_metadata,
        extract_identity_candidates,
    )

    parsed = parse_justice_json_document(BODY, "application/json", field_paths=PATHS)
    candidate = extract_identity_candidates(
        raw_body=BODY,
        content_type=parsed["content_type"],
        extracted_text=parsed["extracted_text"],
        extractor_id="justice-json-parser",
        extractor_version="1.0",
    )
    metadata = build_identity_verification_metadata(candidate)
    assert candidate["extraction_status"] == "candidate_complete"
    assert metadata["source_identifier_classification"] == "cislo_jednaci"
    assert metadata["extraction_source_body_sha256"] == parsed["raw_body_sha256"]
    assert metadata["extraction_status"] == "complete"


def test_invalid_limit_configuration_is_rejected():
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json", field_paths=PATHS,
                                    max_depth=True)
    with pytest.raises(JusticeJSONParserError):
        parse_justice_json_document(BODY, "application/json", field_paths=PATHS,
                                    max_nodes=0)
