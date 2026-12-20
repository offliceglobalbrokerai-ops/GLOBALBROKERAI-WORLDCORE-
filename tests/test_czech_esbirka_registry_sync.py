import json
from urllib.parse import urlparse, parse_qs

import pytest

from worldcore.czech_esbirka_registry_sync import (
    CzechESbirkaRegistrySync,
    CzechESbirkaRegistrySyncError,
)
from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry


def make_registry(tmp_path, *, status="active"):
    registry = LegalSourceRegistry(tmp_path / "sources.db")
    registry.register(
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
    return registry


def item(number, *, title=None):
    return {
        "staleUrl": f"/sb/2026/{number}",
        "nazev": title or f"Právní akt {number}",
        "kodDokumentuSbírky": f"{number}/2026 Sb.",
        "dokumentySbírkyRejstrikInfo": [{"datum": "2026-01-01"}],
    }


def make_engine(tmp_path, pages):
    calls = []

    def transport(url, headers, timeout):
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        start = int(params["start"][0])
        count = int(params["pocet"][0])
        calls.append((start, count, params["typRejstriku"][0]))
        values = pages.get(start, [])
        return 200, json.dumps({"seznam": values}, ensure_ascii=False).encode(), "application/json"

    engine = CzechESbirkaRegistrySync(
        make_registry(tmp_path), tmp_path / "registry.db", transport=transport
    )
    return engine, calls


def test_paginates_all_configured_pages_and_stages_items(tmp_path):
    engine, calls = make_engine(tmp_path, {
        0: [item(1), item(2)],
        2: [item(3)],
    })
    result = engine.sync_registry(
        "VYHLASENE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="runtime-key",
        run_id="run-1",
        page_size=2,
    )
    assert result["records_seen"] == 3
    assert result["unique_records_staged"] == 3
    assert result["complete"] is True
    assert [call[0] for call in calls] == [0, 2]
    assert engine.status()["staged_unique_registry_items"] == 3
    saved_run = engine.get_run("run-1")
    assert saved_run["next_start"] == 3
    assert saved_run["completed"] is True


def test_replay_is_idempotent(tmp_path):
    engine, _ = make_engine(tmp_path, {0: [item(1)]})
    args = dict(
        registry_type="UCINNE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="runtime-key",
        run_id="run-replay",
        page_size=10,
    )
    first = engine.sync_registry(**args)
    second = engine.sync_registry(**args)
    assert first["unique_records_staged"] == 1
    assert second["unique_records_staged"] == 0
    assert second["unchanged_records"] == 1


def test_rejects_inactive_source_before_transport(tmp_path):
    called = []
    engine = CzechESbirkaRegistrySync(
        make_registry(tmp_path, status="reviewed"),
        transport=lambda *_: called.append(True) or (200, b'{"seznam":[]}', "application/json"),
    )
    with pytest.raises(CzechESbirkaRegistrySyncError, match="approval"):
        engine.fetch_page(
            "UCINNE_PRAVNI_AKTY",
            registry_endpoint_path="/configured/registry",
            api_key="key",
        )
    assert called == []


def test_rejects_unsupported_registry_type(tmp_path):
    engine, _ = make_engine(tmp_path, {})
    with pytest.raises(CzechESbirkaRegistrySyncError, match="unsupported"):
        engine.fetch_page(
            "ALL_LAWS",
            registry_endpoint_path="/configured/registry",
            api_key="key",
        )


def test_rejects_schema_drift(tmp_path):
    engine = CzechESbirkaRegistrySync(
        make_registry(tmp_path),
        transport=lambda *_: (200, b'{"wrong":[]}', "application/json"),
    )
    with pytest.raises(CzechESbirkaRegistrySyncError, match="schema mismatch"):
        engine.fetch_page(
            "UCINNE_PRAVNI_AKTY",
            registry_endpoint_path="/configured/registry",
            api_key="key",
        )


def test_rejects_repeated_pages(tmp_path):
    same = [item(1), item(2)]
    engine, _ = make_engine(tmp_path, {0: same, 2: same})
    with pytest.raises(CzechESbirkaRegistrySyncError, match="repeated page"):
        engine.sync_registry(
            "UCINNE_PRAVNI_AKTY",
            registry_endpoint_path="/configured/registry",
            api_key="key",
            run_id="run-loop",
            page_size=2,
            max_pages=3,
        )


def test_rejects_changed_payload_for_same_stale_url(tmp_path):
    engine, _ = make_engine(tmp_path, {0: [item(1, title="Original")]})
    engine.sync_registry(
        "UCINNE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="key",
        run_id="run-original",
        page_size=10,
    )
    page = engine.fetch_page(
        "UCINNE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="key",
    )
    changed = dict(page.records[0])
    changed["nazev"] = "Changed title"
    changed_page = type(page)(
        registry_type=page.registry_type,
        start=page.start,
        requested_count=page.requested_count,
        returned_count=1,
        records=(changed,),
        raw_sha256="changed",
    )
    with pytest.raises(CzechESbirkaRegistrySyncError, match="manual version review"):
        engine.stage_page(changed_page)


def test_page_size_is_bounded(tmp_path):
    engine, _ = make_engine(tmp_path, {})
    with pytest.raises(ValueError, match="count"):
        engine.fetch_page(
            "UCINNE_PRAVNI_AKTY",
            registry_endpoint_path="/configured/registry",
            api_key="key",
            count=1001,
        )



def test_ten_thousand_registry_metadata_records_create_ten_checkpoints(tmp_path):
    pages = {}
    for page_number in range(20):
        start = page_number * 500
        pages[start] = [item(number) for number in range(start + 1, start + 501)]
    engine, calls = make_engine(tmp_path, pages)
    pages[10_000] = []
    result = engine.sync_registry(
        "VYHLASENE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="runtime-key",
        run_id="ten-thousand",
        page_size=500,
        max_pages=21,
    )
    status = engine.status()
    verification = engine.verify_checkpoints()
    assert result["records_seen"] == 10_000
    assert result["unique_records_staged"] == 10_000
    assert result["complete"] is True
    assert len(calls) == 21
    assert status["checkpoint_count"] == 10
    assert verification["finding_count"] == 0
    assert verification["checkpoint_integrity_verified"] is True



def test_run_id_cannot_be_reused_for_another_registry(tmp_path):
    engine, _ = make_engine(tmp_path, {0: []})
    engine.sync_registry(
        "UCINNE_PRAVNI_AKTY",
        registry_endpoint_path="/configured/registry",
        api_key="key",
        run_id="stable-run",
        page_size=10,
    )
    with pytest.raises(CzechESbirkaRegistrySyncError, match="different registry"):
        engine._save_run("stable-run", "ZRUSENE_PRAVNI_AKTY", 0, False)
