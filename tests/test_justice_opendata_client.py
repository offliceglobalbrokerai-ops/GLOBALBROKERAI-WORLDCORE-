from urllib.parse import urlparse, parse_qs
import pytest
from worldcore.justice_opendata_client import (
    JusticeOpenDataError, day_page_url, days_url, extract_records,
    iter_day_pages, months_url, record_detail_uri, years_url,
)

def test_calendar_urls_match_documented_hierarchy():
    assert years_url() == "https://rozhodnuti.justice.cz/api/opendata"
    assert months_url(2026).endswith("/2026")
    assert days_url(2026, 3).endswith("/2026/03")
    parsed = urlparse(day_page_url(2026, 3, 9, 2))
    assert parsed.path.endswith("/2026/03/09")
    assert parse_qs(parsed.query) == {"page": ["2"]}

@pytest.mark.parametrize("args", [(2026, 0, 1), (2026, 13, 1),
                                  (2026, 1, 0), (2026, 1, 32),
                                  (2026, 1, 1, -1)])
def test_invalid_day_coordinates_are_rejected(args):
    with pytest.raises(JusticeOpenDataError):
        day_page_url(*args)

def test_extract_records_preserves_original_record_objects():
    records = [{"id": "x", "court": "court-code"}]
    assert extract_records({"data": records}) is records
    assert extract_records(records) is records

def test_unknown_response_shape_fails_closed():
    with pytest.raises(JusticeOpenDataError):
        extract_records({"year": 2026, "count": 10})

def test_day_pages_stop_on_first_empty_page():
    responses = {0: {"data": [{"id": "a"}]}, 1: {"data": [{"id": "b"}]}, 2: {"data": []}}
    requested = []
    def fetch(url):
        page = int(parse_qs(urlparse(url).query)["page"][0])
        requested.append(page)
        return responses[page]
    pages = list(iter_day_pages(fetch, 2026, 3, 9))
    assert [page for page, _, _ in pages] == [0, 1]
    assert [row["id"] for _, _, rows in pages for row in rows] == ["a", "b"]
    assert requested == [0, 1, 2]

def test_max_pages_guard_prevents_silent_truncation():
    with pytest.raises(JusticeOpenDataError, match="pagination may be incomplete"):
        list(iter_day_pages(lambda _: [{"id": "still-more"}], 2026, 3, 9, max_pages=1))

def test_detail_uri_is_returned_as_untrusted_data():
    assert record_detail_uri({"detailUrl": "https://example.test/x"}) == "https://example.test/x"
    assert record_detail_uri({"detailUrl": " "}) is None
