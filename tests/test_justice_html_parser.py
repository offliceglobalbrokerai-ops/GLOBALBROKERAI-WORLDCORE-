import hashlib

import pytest

from worldcore.justice_html_parser import (
    JusticeHTMLParserError,
    parse_justice_html_document,
)


def test_visible_text_is_extracted_and_active_content_is_discarded():
    body = (
        "<html><head><title>not body text</title><style>.x{}</style></head>"
        "<body><h1>Soud: Okresní soud v Mostě</h1>"
        "<script>Číslo jednací: MALICIOUS</script>"
        "<p>Datum vydání: 2020-09-22</p>"
        "<p>Číslo jednací: 14 C 263/2020-19</p>"
        "<div hidden>Rozsudek hidden</div>"
        "<p>Rozsudek</p></body></html>"
    ).encode("utf-8")
    result = parse_justice_html_document(body, "text/html; charset=utf-8")
    assert result["extracted_text"] == (
        "Soud: Okresní soud v Mostě\n"
        "Datum vydání: 2020-09-22\n"
        "Číslo jednací: 14 C 263/2020-19\n"
        "Rozsudek"
    )
    assert result["raw_body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["active_content_executed"] is False
    assert result["external_resources_fetched"] is False


def test_entities_and_malformed_markup_are_handled_without_execution():
    body = b"<div>Soud: Okresn&iacute; soud v Most&#283;</div><p>Rozsudek"
    result = parse_justice_html_document(body, "text/html")
    assert result["extracted_text"] == "Soud: Okresní soud v Mostě\nRozsudek"


def test_hidden_attribute_aria_hidden_and_hidden_inline_style_are_omitted():
    body = (
        b"<p aria-hidden='true'>secret one</p>"
        b"<p style='color:red; display: none'>secret two</p>"
        b"<p style='visibility:hidden'>secret three</p>"
        b"<p>visible</p>"
    )
    result = parse_justice_html_document(body, "text/html")
    assert result["extracted_text"] == "visible"


@pytest.mark.parametrize("tag", ["script", "style", "noscript", "template", "iframe", "svg"])
def test_non_content_elements_are_removed(tag):
    body = f"<{tag}>secret</{tag}><p>visible</p>".encode()
    result = parse_justice_html_document(body, "text/html")
    assert result["extracted_text"] == "visible"


def test_wrong_media_type_and_invalid_utf8_are_rejected():
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>x</p>", "application/json")
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>\xff</p>", "text/html")


def test_size_depth_node_and_text_limits_are_enforced():
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>too long</p>", "text/html", max_bytes=2)
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<div><div>x</div></div>", "text/html",
                                    max_depth=1)
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>a</p><p>b</p>", "text/html",
                                    max_nodes=2)
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>abcdef</p>", "text/html",
                                    max_text_chars=2)


def test_invalid_limit_values_and_empty_visible_content_are_rejected():
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<p>x</p>", "text/html", max_depth=True)
    with pytest.raises(JusticeHTMLParserError):
        parse_justice_html_document(b"<script>hidden</script>", "text/html")


def test_html_parser_output_flows_into_identity_candidate_extractor():
    from worldcore.justice_identity_candidate_extractor import (
        build_identity_verification_metadata,
        extract_identity_candidates,
    )

    body = (
        "<p>Soud: Okresní soud v Mostě</p>"
        "<p>Číslo jednací: 14 C 263/2020-19</p>"
        "<p>Datum vydání: 2020-09-22</p>"
        "<p>Rozsudek</p>"
    ).encode("utf-8")
    parsed = parse_justice_html_document(body, "text/html")
    candidate = extract_identity_candidates(
        raw_body=body,
        content_type=parsed["content_type"],
        extracted_text=parsed["extracted_text"],
        extractor_id="justice-html-parser",
        extractor_version="1.0",
    )
    metadata = build_identity_verification_metadata(candidate)
    assert candidate["extraction_status"] == "candidate_complete"
    assert metadata["source_identifier_classification"] == "cislo_jednaci"
    assert metadata["extraction_source_body_sha256"] == parsed["raw_body_sha256"]
