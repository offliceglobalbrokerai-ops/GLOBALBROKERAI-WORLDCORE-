import pytest

from worldcore.justice_daily_record import (
    JusticeDailyRecordError,
    map_daily_record,
)


def test_maps_documented_daily_fields_without_inference():
    raw = {
        "jednaciCislo": "14 C 263/2020-19",
        "soud": "Okresní soud v Mostě",
        "autor": "JUDr. Příklad",
        "ecli": "ECLI:CZ:OSMO:2020:14.C.263.2020.2",
        "predmetRizeni": "Předmět řízení",
        "datumVydani": "2020-09-22",
        "datumZverejneni": "2020-10-20",
        "klicovaSlova": ["pojištění", "škoda"],
        "zminenaUstanoveni": ["§ 142 zákona"],
        "odkaz": "https://rozhodnuti.justice.cz/api/finaldoc/example-id",
    }
    mapped = map_daily_record(raw)
    assert mapped["court_name_original"] == raw["soud"]
    assert mapped["source_identifier_raw"] == raw["jednaciCislo"]
    assert mapped["source_identifier_field"] == "jednaciCislo"
    assert mapped["source_identifier_declared_label"] == "Spisová značka"
    assert mapped["identifier_classification_status"] == "unverified"
    assert "docket_number_raw" not in mapped
    assert mapped["file_number_raw"] is None
    assert mapped["ecli"] == raw["ecli"]
    assert mapped["decision_type"] == "unknown"
    assert mapped["judicial_role"] == "unknown"
    assert mapped["case_identity_established"] is False
    assert mapped["detail_fetched"] is False
    assert mapped["detail_uri_candidate"] == raw["odkaz"]
    assert mapped["detail_link_raw"] == raw["odkaz"]
    assert mapped["detail_link_classification_status"] == "rejected"
    assert mapped["detail_link_validated_uri"] is None
    assert mapped["source_detail_page_id"] is None
    assert mapped["detail_link_kind"] == "unknown"
    assert mapped["detail_endpoint_candidate"] is None


def test_missing_court_or_docket_is_rejected():
    with pytest.raises(JusticeDailyRecordError):
        map_daily_record({"jednaciCislo": "X"})
    with pytest.raises(JusticeDailyRecordError):
        map_daily_record({"soud": "Soud"})


def test_invalid_dates_are_rejected():
    with pytest.raises(JusticeDailyRecordError):
        map_daily_record({
            "soud": "Soud", "jednaciCislo": "X", "datumVydani": "31.12.2020"
        })


def test_keyword_fields_must_be_string_lists():
    with pytest.raises(JusticeDailyRecordError):
        map_daily_record({
            "soud": "Soud", "jednaciCislo": "X", "klicovaSlova": "not-a-list"
        })


def test_non_string_author_is_rejected():
    with pytest.raises(JusticeDailyRecordError):
        map_daily_record({
            "soud": "Soud", "jednaciCislo": "X", "autor": {"name": "x"}
        })


def test_optional_empty_values_are_normalized_to_null_or_empty_list():
    mapped = map_daily_record({"soud": "Soud", "jednaciCislo": "X", "autor": " "})
    assert mapped["author_as_published"] is None
    assert mapped["keywords"] == []
    assert mapped["legal_provisions"] == []


def test_daily_mapper_preserves_and_classifies_valid_public_page_candidate():
    uri = (
        "https://rozhodnuti.justice.cz/rozhodnuti/"
        "?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    )
    mapped = map_daily_record({
        "soud": "Okresní soud v Berouně",
        "jednaciCislo": "18 C 360/2025-29",
        "odkaz": uri,
    })
    assert mapped["detail_link_raw"] == uri
    assert mapped["detail_link_validated_uri"] == uri
    assert mapped["source_detail_page_id"] == "48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"
    assert mapped["detail_link_classification_status"] == (
        "public_html_route_shape_validated_source_binding_unverified"
    )

def test_daily_mapper_preserves_valid_finaldoc_candidate_without_promoting_it():
    uri = (
        "https://rozhodnuti.justice.cz/api/finaldoc/"
        "1d6380c9-0364-498a-b494-d162a90121cb"
    )
    mapped = map_daily_record({
        "soud": "Okresní soud v Mostě",
        "jednaciCislo": "14 C 263/2020-19",
        "odkaz": uri,
    })
    assert mapped["detail_link_raw"] == uri
    assert mapped["detail_link_kind"] == "api_detail_candidate"
    assert mapped["detail_endpoint_candidate"] == uri
    assert mapped["source_detail_page_id"] == "1d6380c9-0364-498a-b494-d162a90121cb"
    assert mapped["detail_link_classification_status"] == (
        "community_openapi_example_route_shape_unverified"
    )
    assert mapped["detail_link_validated_uri"] is None
    assert mapped["detail_fetched"] is False
