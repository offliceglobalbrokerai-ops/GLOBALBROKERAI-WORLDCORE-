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
