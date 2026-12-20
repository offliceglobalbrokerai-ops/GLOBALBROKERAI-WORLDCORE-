import pytest

from worldcore.justice_detail_link import (
    JusticeDetailLinkError,
    validate_public_decision_page_uri,
)


def test_accepts_observed_official_decision_page_route():
    uri = "https://rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    assert validate_public_decision_page_uri(uri) == uri


@pytest.mark.parametrize("uri", [
    "http://rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    "https://evil.example/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    "https://rozhodnuti.justice.cz.evil.example/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    "https://rozhodnuti.justice.cz/api/finaldoc/48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    "https://rozhodnuti.justice.cz/rozhodnuti/?id=not-a-uuid",
    "https://rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2&id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
    "https://user@rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2",
])
def test_rejects_unverified_or_unsafe_detail_routes(uri):
    with pytest.raises(JusticeDetailLinkError):
        validate_public_decision_page_uri(uri)


def test_rejects_malformed_query():
    with pytest.raises(JusticeDetailLinkError):
        validate_public_decision_page_uri(
            "https://rozhodnuti.justice.cz/rozhodnuti/?id"
        )



def test_classifies_valid_public_page_shape_without_claiming_record_binding():
    from worldcore.justice_detail_link import classify_daily_detail_link

    uri = "https://rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    result = classify_daily_detail_link(uri)
    assert result["detail_link_raw"] == uri
    assert result["detail_link_validated_uri"] == uri
    assert result["source_detail_page_id"] == "48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    assert result["detail_link_classification_status"] == (
        "public_html_route_shape_validated_source_binding_unverified"
    )
    assert result["detail_link_validation_error"] is None


def test_preserves_rejected_raw_link_exactly():
    from worldcore.justice_detail_link import classify_daily_detail_link

    raw = " https://evil.example/decision "
    result = classify_daily_detail_link(raw)
    assert result["detail_link_raw"] == raw
    assert result["detail_link_validated_uri"] is None
    assert result["detail_link_classification_status"] == "rejected"
    assert result["detail_link_validation_error"]


def test_missing_and_non_text_links_are_distinguished():
    from worldcore.justice_detail_link import classify_daily_detail_link

    assert classify_daily_detail_link(None)["detail_link_classification_status"] == "missing"
    invalid = classify_daily_detail_link({"url": "not-a-string"})
    assert invalid["detail_link_classification_status"] == "rejected"
    assert invalid["detail_link_validated_uri"] is None


def test_rejects_malformed_authority_without_leaking_urlsplit_error():
    with pytest.raises(JusticeDetailLinkError):
        validate_public_decision_page_uri(
            "https://[malformed/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
        )


def test_classifies_community_openapi_finaldoc_example_as_unverified_candidate():
    from worldcore.justice_detail_link import classify_daily_detail_link

    uri = (
        "https://rozhodnuti.justice.cz/api/finaldoc/"
        "1d6380c9-0364-498a-b494-d162a90121cb"
    )
    result = classify_daily_detail_link(uri)
    assert result["detail_link_raw"] == uri
    assert result["detail_link_kind"] == "api_detail_candidate"
    assert result["detail_endpoint_candidate"] == uri
    assert result["source_detail_page_id"] == "1d6380c9-0364-498a-b494-d162a90121cb"
    assert result["detail_link_classification_status"] == (
        "community_openapi_example_route_shape_unverified"
    )
    assert result["detail_link_validated_uri"] is None


def test_rejects_finaldoc_candidate_with_query_or_fragment():
    from worldcore.justice_detail_link import classify_daily_detail_link

    base = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"
    for uri in (base + "?next=https://evil.example", base + "#fragment"):
        result = classify_daily_detail_link(uri)
        assert result["detail_link_classification_status"] == "rejected"
        assert result["detail_endpoint_candidate"] is None
