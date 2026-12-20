import json
from urllib.parse import parse_qs, urlparse

import pytest

from worldcore.czech_esbirka_chronological_registry import (
    CzechESbirkaChronologicalRegistry,
    CzechChronologicalRegistryError,
)
from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry


def registry(tmp_path, status="active"):
    sources = LegalSourceRegistry(tmp_path / "sources.db")
    sources.register(
        LegalSource(
            source_id="CZ-ESBIRKA-REST",
            jurisdiction_id="CZ",
            publisher="Ministerstvo vnitra České republiky",
            base_url="https://api.e-sbirka.gov.cz",
            access_method="api",
            authority_level="official",
            status=status,
            authentication_required=True,
        ),
        version=1,
    )
    return sources


def act(number, month=1):
    return {
        "staleUrl": f"/sb/2020/{number}",
        "nazev": f"Zákon {number}",
        "kodDokumentuSbirky": f"{number}/2020 Sb.",
        "dokumentySbírkyRejstrikInfo": [{"datum": f"2020-{month:02d}-10"}],
    }


def engine(tmp_path, payloads=None):
    calls = []

    def transport(url, headers, timeout):
        parsed = urlparse(url)
        calls.append((parsed.path, parse_qs(parsed.query), headers))
        payload = payloads.get(parsed.path, {}) if payloads else {}
        return 200, json.dumps(payload, ensure_ascii=False).encode(), "application/json"

    return CzechESbirkaChronologicalRegistry(
        registry(tmp_path), tmp_path / "chronology.db", transport=transport
    ), calls


def test_fetch_years_uses_configured_route_and_runtime_key(tmp_path):
    e, calls = engine(tmp_path, {"/years": {"seznam": [{"rok": 2020}]}})
    result = e.fetch_years(endpoint_path="/years", api_key="runtime-key")
    assert result.records == ({"rok": 2020},)
    assert calls[0][2]["esel-api-access-key"] == "runtime-key"


def test_fetch_months_passes_configured_year_parameter(tmp_path):
    e, calls = engine(tmp_path, {"/months": {"dokumentySbírkyVMesici": []}})
    result = e.fetch_months(
        2020, endpoint_path="/months", api_key="key", query_parameter="rok"
    )
    assert result.records == ()
    assert calls[0][1]["rok"] == ["2020"]


def test_extracts_nested_acts_and_months(tmp_path):
    e, _ = engine(tmp_path)
    payload = {
        "dokumentySbírkyVMesici": [
            {"mesic": 2, "sbirkyDokumentuSbírky": [
                {"dokumentySbírkyRejstrikInfo": [{"datum": "2020-02-01"}],
                 "dokumenty": [act(1, 2), act(2, 2)]}
            ]}
        ]
    }
    records = e.extract_act_records(payload, 2020)
    assert len(records) == 2
    assert {r["source_month"] for r in records} == {2}


def test_deduplicates_same_stale_url_in_extraction(tmp_path):
    e, _ = engine(tmp_path)
    records = e.extract_act_records([act(1), act(1)], 2020)
    assert len(records) == 1


def test_stage_replay_is_idempotent(tmp_path):
    e, _ = engine(tmp_path)
    records = e.extract_act_records([act(1)], 2020)
    assert e.stage_records(records)["inserted_unique"] == 1
    assert e.stage_records(records)["unchanged"] == 1


def test_changed_payload_for_same_stale_url_is_rejected(tmp_path):
    e, _ = engine(tmp_path)
    first = e.extract_act_records([act(1)], 2020)
    e.stage_records(first)
    changed = act(1)
    changed["nazev"] = "Jiný název"
    second = e.extract_act_records([changed], 2020)
    with pytest.raises(CzechChronologicalRegistryError, match="version review"):
        e.stage_records(second)


def test_rejects_inactive_source_before_transport(tmp_path):
    e, calls = engine(tmp_path, {"months": {"seznam": []}})
    e.source_registry = registry(tmp_path, status="reviewed")
    with pytest.raises(CzechChronologicalRegistryError, match="approval"):
        e.fetch_years(endpoint_path="/years", api_key="key")
    assert calls == []


def test_rejects_invalid_year_and_endpoint(tmp_path):
    e, _ = engine(tmp_path)
    with pytest.raises(ValueError):
        e.fetch_months(1800, endpoint_path="/months", api_key="key", query_parameter="rok")
    with pytest.raises(CzechChronologicalRegistryError, match="unsafe"):
        e.fetch_years(endpoint_path="https://evil.example/years", api_key="key")


def test_ten_thousand_synthetic_acts_and_checkpoints(tmp_path):
    e, _ = engine(tmp_path)
    for offset in range(0, 10_000, 500):
        records = e.extract_act_records(
            [act(number, (number % 12) + 1) for number in range(offset + 1, offset + 501)],
            2020,
        )
        result = e.stage_records(records)
        assert result["inserted_unique"] == 500
    assert e.status()["staged_unique_acts"] == 10_000
    check = e.verify_checkpoints()
    assert check["checkpoint_count"] == 10
    assert check["finding_count"] == 0
    assert check["integrity_verified"] is True



def test_year_completes_only_after_all_twelve_months(tmp_path):
    e, _ = engine(tmp_path)
    for month in range(1, 12):
        e.mark_month_progress(2020, month, completed=True, item_count=month)
    assert e.complete_year_if_all_months_processed(2020) is False
    e.mark_month_progress(2020, 12, completed=True, item_count=12)
    assert e.complete_year_if_all_months_processed(2020) is True
    assert e.status()["completed_years"] == 1


def test_incomplete_month_prevents_year_completion(tmp_path):
    e, _ = engine(tmp_path)
    for month in range(1, 13):
        e.mark_month_progress(2020, month, completed=(month != 6), item_count=0)
    assert e.complete_year_if_all_months_processed(2020) is False
    assert e.status()["completed_years"] == 0
