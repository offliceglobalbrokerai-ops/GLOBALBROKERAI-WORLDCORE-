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
