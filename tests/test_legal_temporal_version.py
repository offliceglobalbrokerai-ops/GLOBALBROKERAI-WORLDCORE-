from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_temporal_version import (
    AmendmentRelation,
    LegalTemporalVersionEngine,
    LegalTextVersion,
)


def setup(tmp_path):
    db = tmp_path / "worldcore.db"
    sources = LegalSourceRegistry(db)
    sources.register(LegalSource(
        source_id="cz-law", jurisdiction_id="CZ", publisher="Official",
        base_url="https://laws.example.cz", access_method="open_data",
        authority_level="official", status="active",
    ), version=1)
    archive = LegalRawArchive(tmp_path / "raw", db)
    def archived(doc_id, payload):
        return archive.archive(RawLegalDocument(
            jurisdiction_id="CZ", source_id="cz-law",
            external_document_id=doc_id,
            source_url=f"https://laws.example.cz/{doc_id}",
            rights_status="permitted",
        ), payload)
    engine = LegalTemporalVersionEngine(archive, db)
    return engine, archive, archived


def test_records_and_resolves_temporal_versions(tmp_path):
    engine, _, archived = setup(tmp_path)
    a = archived("act-1-v1", b"original")
    b = archived("act-1-v2", b"amended")
    engine.add_version(LegalTextVersion(
        "CZ", "act-1", "v1", "ACT", a["archive_id"],
        "1999-12-31", "2000-01-01", "2010-01-01", "enactment",
    ))
    engine.add_version(LegalTextVersion(
        "CZ", "act-1", "v2", "ACT", b["archive_id"],
        "2009-12-15", "2010-01-01", None, "consolidation",
    ))
    assert engine.version_at("CZ", "act-1", "2005-05-01")["version_id"] == "v1"
    assert engine.version_at("CZ", "act-1", "2010-01-01")["version_id"] == "v2"
    assert engine.version_at("CZ", "act-1", "1999-12-31") is None


def test_rejects_overlapping_effective_intervals(tmp_path):
    engine, _, archived = setup(tmp_path)
    a = archived("a", b"a")
    b = archived("b", b"b")
    engine.add_version(LegalTextVersion(
        "CZ", "act-1", "v1", "ACT", a["archive_id"],
        "2000-01-01", "2000-01-01", "2010-01-01",
    ))
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v2", "ACT", b["archive_id"],
            "2009-01-01", "2009-01-01", None,
        ))
    except ValueError as exc:
        assert "overlaps" in str(exc)
    else:
        raise AssertionError("overlapping legal versions accepted")


def test_allows_parallel_provision_scopes(tmp_path):
    engine, _, archived = setup(tmp_path)
    a = archived("p1", b"paragraph 1")
    b = archived("p2", b"paragraph 2")
    engine.add_version(LegalTextVersion(
        "CZ", "act-1", "p1-v1", "§1", a["archive_id"],
        "2000-01-01", "2000-01-01",
    ))
    engine.add_version(LegalTextVersion(
        "CZ", "act-1", "p2-v1", "§2", b["archive_id"],
        "2000-01-01", "2000-01-01",
    ))
    assert len(engine.list_versions("CZ", "act-1", "§1")) == 1
    assert len(engine.list_versions("CZ", "act-1", "§2")) == 1


def test_version_idempotency_and_conflict_detection(tmp_path):
    engine, _, archived = setup(tmp_path)
    a = archived("v1", b"same")
    record = LegalTextVersion(
        "CZ", "act-1", "v1", "ACT", a["archive_id"],
        "2000-01-01", "2000-01-01",
    )
    first = engine.add_version(record)
    second = engine.add_version(record)
    assert first["record_id"] == second["record_id"]
    b = archived("v1-other", b"different")
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v1", "ACT", b["archive_id"],
            "2000-01-01", "2000-01-01",
        ))
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting version ID accepted")


def test_rejects_missing_or_wrong_jurisdiction_archive(tmp_path):
    engine, archive, archived = setup(tmp_path)
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v1", "ACT", "missing",
            "2000-01-01", "2000-01-01",
        ))
    except LookupError:
        pass
    else:
        raise AssertionError("missing archive reference accepted")
    wrong = archive.archive(RawLegalDocument(
        jurisdiction_id="SK", source_id="sk-law", external_document_id="sk",
        source_url="https://sk.example/sk", rights_status="permitted",
    ), b"sk")
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v1", "ACT", wrong["archive_id"],
            "2000-01-01", "2000-01-01",
        ))
    except ValueError:
        pass
    else:
        raise AssertionError("cross-jurisdiction archive reference accepted")


def test_amendment_relation_is_linked_to_source_evidence(tmp_path):
    engine, _, archived = setup(tmp_path)
    source = archived("amendment-1", b"amendment")
    relation = engine.add_amendment_relation(AmendmentRelation(
        jurisdiction_id="CZ", amending_act_id="act-2", amended_act_id="act-1",
        relation_type="amends", published_on="2010-01-01",
        effective_from="2010-02-01", source_archive_id=source["archive_id"],
        target_scope_id="§5", target_version_id="v2",
        provision_reference="čl. II bod 3",
    ))
    assert relation["amended_act_id"] == "act-1"
    assert engine.list_amendments("CZ", "act-1")[0]["target_scope_id"] == "§5"


def test_rejects_invalid_dates_and_non_permitted_archive_rights(tmp_path):
    engine, archive, _ = setup(tmp_path)
    raw = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-law", external_document_id="restricted",
        source_url="https://laws.example.cz/restricted", rights_status="restricted",
    ), b"restricted")
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v1", "ACT", raw["archive_id"],
            "2000-01-01", "2000-01-01",
        ))
    except PermissionError:
        pass
    else:
        raise AssertionError("restricted archive content accepted")
    good = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-law", external_document_id="good",
        source_url="https://laws.example.cz/good", rights_status="permitted",
    ), b"good")
    try:
        engine.add_version(LegalTextVersion(
            "CZ", "act-1", "v2", "ACT", good["archive_id"],
            "01-01-2000", "2000-01-01",
        ))
    except ValueError:
        pass
    else:
        raise AssertionError("noncanonical date accepted")


def test_coverage_never_claims_verified_legal_content(tmp_path):
    engine, _, _ = setup(tmp_path)
    status = engine.coverage_status()
    assert status["version_record_count"] == 0
    assert status["temporal_metadata_verified"] is False
    assert status["consolidated_text_generated"] is False
