from __future__ import annotations

import hashlib

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_consolidation import LegalConsolidationEngine, ProvisionSnapshot
from worldcore.legal_provision_change_detector import LegalProvisionChangeDetector


def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    engine = LegalConsolidationEngine(archive, ":memory:")
    def add_source(name, payload):
        return archive.archive(RawLegalDocument(
            jurisdiction_id="CZ", source_id="official-source",
            external_document_id=name, source_url=f"https://example.gov.cz/{name}",
            rights_status="permitted",
        ), payload)
    source_a = add_source("a", b"official source version A")
    source_b = add_source("b", b"official source version B")
    def add(text, start, source, end=None):
        return engine.add_snapshot(ProvisionSnapshot(
            jurisdiction_id="CZ", act_id="1/1993", provision_id="§1",
            text=text, effective_from=start, effective_until=end,
            source_archive_id=source["archive_id"], source_excerpt="reviewed excerpt",
            extraction_method="manual_review", reviewed_by="reviewer",
            reviewed_at="2026-12-19T10:00:00+01:00",
        ))
    return engine, source_a, source_b, add


def compare(engine, old, new):
    return LegalProvisionChangeDetector(engine).compare(old, new)


def test_added_text_segment(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("Alpha", "2020-01-01", a, "2021-01-01")
    new = add("Alpha beta", "2021-01-01", b)
    result = compare(engine, old, new)
    assert result["changed"] is True
    assert any(x["change_type"] == "added" for x in result["changes"])


def test_removed_text_segment(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("Alpha beta", "2020-01-01", a, "2021-01-01")
    new = add("Alpha", "2021-01-01", b)
    assert any(x["change_type"] == "removed"
               for x in compare(engine, old, new)["changes"])


def test_replaced_text_segment(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("Alpha beta", "2020-01-01", a, "2021-01-01")
    new = add("Alpha gamma", "2021-01-01", b)
    assert any(x["change_type"] == "changed"
               for x in compare(engine, old, new)["changes"])


def test_identical_text_is_reported(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("Stejný text", "2020-01-01", a, "2021-01-01")
    new = add("Stejný text", "2021-01-01", b)
    result = compare(engine, old, new)
    assert result["comparison_status"] == "identical"
    assert result["change_count"] == 0


def test_whitespace_only_difference_is_separated(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("Jedna  dvě", "2020-01-01", a, "2021-01-01")
    new = add("Jedna dvě", "2021-01-01", b)
    result = compare(engine, old, new)
    assert result["comparison_status"] == "whitespace_only"
    assert result["whitespace_normalized_equal"] is True


def test_offsets_reconstruct_changed_spans(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("abc", "2020-01-01", a, "2021-01-01")
    new = add("aXYZc", "2021-01-01", b)
    result = compare(engine, old, new)
    change = result["changes"][0]
    assert old["text"][change["before_start"]:change["before_end"]] == change["before_text"]
    assert new["text"][change["after_start"]:change["after_end"]] == change["after_text"]


def test_cross_jurisdiction_snapshots_rejected(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("A", "2020-01-01", a, "2021-01-01")
    # A second stored record is not silently accepted as the same provision.
    from worldcore.legal_consolidation import ProvisionSnapshot
    sk_source = engine.archive.archive(RawLegalDocument(
        jurisdiction_id="SK", source_id="sk", external_document_id="sk-a",
        source_url="https://example.sk/a", rights_status="permitted",
    ), b"SK source")
    sk = engine.archive
    other = LegalConsolidationEngine(sk, ":memory:")
    foreign = other.add_snapshot(ProvisionSnapshot(
        jurisdiction_id="SK", act_id="1/1993", provision_id="§1", text="B",
        effective_from="2021-01-01", effective_until=None,
        source_archive_id=sk_source["archive_id"], source_excerpt="excerpt",
        extraction_method="manual_review", reviewed_by="reviewer",
        reviewed_at="2026-12-19T10:00:00+01:00",
    ))
    with pytest.raises(ValueError, match="same jurisdiction"):
        compare(engine, old, foreign)


def test_missing_snapshot_rejected(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("A", "2020-01-01", a, "2021-01-01")
    new = add("B", "2021-01-01", b)
    altered = dict(new, snapshot_id="not-stored")
    with pytest.raises(LookupError, match="not stored"):
        compare(engine, old, altered)


def test_out_of_order_dates_rejected(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("A", "2020-01-01", a, "2021-01-01")
    new = add("B", "2021-01-01", b)
    with pytest.raises(ValueError, match="later"):
        compare(engine, old, new)


def test_source_archive_hash_and_rights_are_checked(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("A", "2020-01-01", a, "2021-01-01")
    new = add("B", "2021-01-01", b)
    engine.archive.read_content = lambda _archive_id: b"tampered"
    with pytest.raises(ValueError, match="source content hash"):
        compare(engine, old, new)


def test_no_legal_interpretation_is_claimed(tmp_path):
    engine, a, b, add = setup(tmp_path)
    old = add("A", "2020-01-01", a, "2021-01-01")
    new = add("B", "2021-01-01", b)
    result = compare(engine, old, new)
    assert result["semantic_legal_effect_verified"] is False
    assert result["legal_validity_verified"] is False
    assert result["full_provision_completeness_verified"] is False
