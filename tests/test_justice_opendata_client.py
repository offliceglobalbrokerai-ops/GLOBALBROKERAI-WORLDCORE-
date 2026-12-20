from urllib.parse import urlparse, parse_qs
import pytest
from worldcore.justice_opendata_client import (
    JusticeOpenDataError, day_page_url, days_url, extract_records,
    extract_catalog_entries, declared_count, iter_day_pages, months_url,
    record_detail_uri, years_url, parse_year_catalogue, parse_month_catalogue,
    parse_day_catalogue, iter_calendar_days,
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



def test_live_api_year_catalogue_shape_is_supported():
    payload = [
        {"rok": 2020, "pocet": 797,
         "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2020"},
        {"rok": 2021, "pocet": 150939,
         "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2021"},
    ]
    entries = extract_catalog_entries(payload, id_key="rok",
                                      count_key="pocet", link_key="odkaz")
    assert declared_count(entries, count_key="pocet") == 151736


def test_catalogue_rejects_bad_counts_and_non_list_payloads():
    with pytest.raises(JusticeOpenDataError):
        extract_catalog_entries({"rok": 2026}, id_key="rok",
                                count_key="pocet", link_key="odkaz")
    with pytest.raises(JusticeOpenDataError):
        extract_catalog_entries([{"rok": 2026, "pocet": -1,
                                  "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026"}],
                                id_key="rok", count_key="pocet", link_key="odkaz")
    with pytest.raises(JusticeOpenDataError):
        extract_catalog_entries([{"rok": 2026, "pocet": 1,
                                  "odkaz": "https://attacker.example/api/opendata/2026"}],
                                id_key="rok", count_key="pocet", link_key="odkaz")
    with pytest.raises(JusticeOpenDataError):
        declared_count([{"pocet": True}], count_key="pocet")


def test_api_uri_validation_blocks_external_and_non_https_links():
    from worldcore.justice_opendata_client import validate_api_uri
    assert validate_api_uri("https://rozhodnuti.justice.cz/api/opendata/2026")
    for uri in ("http://rozhodnuti.justice.cz/api/opendata/2026",
                "https://evil.example/api/opendata/2026",
                "https://rozhodnuti.justice.cz.evil.example/api/opendata/2026",
                "https://rozhodnuti.justice.cz/api/opendataevil/2026",
                "https://rozhodnuti.justice.cz/other"):
        with pytest.raises(JusticeOpenDataError):
            validate_api_uri(uri)


def test_declared_count_is_not_claimed_as_unique_count():
    from worldcore.justice_opendata_client import declared_count
    assert declared_count([{"pocet": 10}, {"pocet": 20}],
                          count_key="pocet") == 30



def test_parse_year_month_day_catalogues_and_parent_validation():
    years = parse_year_catalogue([{
        "rok": 2026, "pocet": 12,
        "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026",
    }])
    months = parse_month_catalogue([{
        "rok": 2026, "mesic": 12, "pocet": 4,
        "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026/12",
    }], expected_year=2026)
    days = parse_day_catalogue([{
        "datum": "2026-12-01", "pocet": 4,
        "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026/12/01",
    }], expected_year=2026, expected_month=12)
    assert years[0]["rok"] == 2026
    assert months[0]["mesic"] == 12
    assert days[0]["datum"] == "2026-12-01"
    with pytest.raises(JusticeOpenDataError):
        parse_day_catalogue([{
            "datum": "2026-11-30", "pocet": 1,
            "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026/11/30",
        }], expected_year=2026, expected_month=12)


def test_iter_calendar_days_traverses_only_validated_official_links():
    calls = []
    def fetch(url):
        calls.append(url)
        if url.endswith("/2026"):
            return [{"rok": 2026, "mesic": 12, "pocet": 1,
                     "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026/12"}]
        if url.endswith("/2026/12"):
            return [{"datum": "2026-12-01", "pocet": 1,
                     "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026/12/01"}]
        raise AssertionError("unexpected URL")
    root = [{"rok": 2026, "pocet": 1,
             "odkaz": "https://rozhodnuti.justice.cz/api/opendata/2026"}]
    rows = list(iter_calendar_days(fetch, root))
    assert rows == [{
        "year": 2026, "month": 12, "day": "2026-12-01",
        "declared_count": 1,
        "source_uri": "https://rozhodnuti.justice.cz/api/opendata/2026/12/01",
    }]
    assert len(calls) == 2


def test_calendar_traversal_rejects_foreign_catalogue_link():
    root = [{"rok": 2026, "pocet": 1,
             "odkaz": "https://attacker.example/api/opendata/2026"}]
    with pytest.raises(JusticeOpenDataError):
        list(iter_calendar_days(lambda _: [], root))
