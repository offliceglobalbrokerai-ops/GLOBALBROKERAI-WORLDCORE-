from worldcore.jurisdiction_sources import LegalSource, LegalSourceRegistry
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_document_ingest import (
    IngestAuthorization,
    LegalDocumentIngest,
    LegalIngestRequest,
)


def setup(tmp_path, *, source_status="reviewed"):
    db = tmp_path / "worldcore.db"
    sources = LegalSourceRegistry(db)
    sources.register(LegalSource(
        source_id="cz-law",
        jurisdiction_id="CZ",
        publisher="Official publisher",
        base_url="https://laws.example.cz",
        access_method="open_data",
        authority_level="official",
        status=source_status,
    ), version=1)
    archive = LegalRawArchive(tmp_path / "raw", db)
    ingest = LegalDocumentIngest(sources, archive, db)
    document = RawLegalDocument(
        jurisdiction_id="CZ",
        source_id="cz-law",
        external_document_id="act-1.xml",
        source_url="https://laws.example.cz/acts/1",
        rights_status="permitted",
        media_type="application/xml",
    )
    auth = IngestAuthorization(
        permission_verified=True,
        rights_basis="Reviewed open-data licence and terms",
        verified_by="reviewer-1",
        verified_at="2026-12-20T08:00:00Z",
    )
    return ingest, document, auth, archive


def test_ingest_archives_and_creates_receipt(tmp_path):
    ingest, document, auth, archive = setup(tmp_path)
    receipt = ingest.ingest(LegalIngestRequest(document, auth, b"<act/>"))
    assert receipt["source_id"] == "cz-law"
    assert receipt["jurisdiction_id"] == "CZ"
    assert archive.read_content(receipt["archive_id"]) == b"<act/>"
    assert ingest.get_receipt(receipt["ingest_id"])["content_sha256"] == receipt["content_sha256"]


def test_ingest_is_idempotent_for_same_document_and_bytes(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    request = LegalIngestRequest(document, auth, b"<act/>")
    first = ingest.ingest(request)
    second = ingest.ingest(request)
    assert first["ingest_id"] == second["ingest_id"]
    assert ingest.ingest_status()["receipt_count"] == 1


def test_requires_explicit_rights_verification(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    unverified = IngestAuthorization(False, auth.rights_basis, auth.verified_by, auth.verified_at)
    try:
        ingest.ingest(LegalIngestRequest(document, unverified, b"x"))
    except PermissionError:
        pass
    else:
        raise AssertionError("unverified rights accepted")


def test_requires_reviewed_or_active_source(tmp_path):
    ingest, document, auth, _ = setup(tmp_path, source_status="unverified")
    try:
        ingest.ingest(LegalIngestRequest(document, auth, b"x"))
    except PermissionError:
        pass
    else:
        raise AssertionError("unreviewed source accepted")


def test_rejects_jurisdiction_mismatch(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    wrong = RawLegalDocument(
        jurisdiction_id="US", source_id=document.source_id,
        external_document_id="x", source_url=document.source_url,
    )
    try:
        ingest.ingest(LegalIngestRequest(wrong, auth, b"x"))
    except ValueError:
        pass
    else:
        raise AssertionError("jurisdiction mismatch accepted")


def test_rejects_url_outside_registered_source(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    wrong = RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-law", external_document_id="x",
        source_url="https://evil.example/act",
    )
    try:
        ingest.ingest(LegalIngestRequest(wrong, auth, b"x"))
    except ValueError:
        pass
    else:
        raise AssertionError("unregistered source URL accepted")


def test_rejects_future_or_timezone_naive_rights_review(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    for timestamp in ("2026-12-20T08:00:00", "2999-01-01T00:00:00Z"):
        bad = IngestAuthorization(True, auth.rights_basis, auth.verified_by, timestamp)
        try:
            ingest.ingest(LegalIngestRequest(document, bad, b"x"))
        except ValueError:
            pass
        else:
            raise AssertionError("invalid rights review timestamp accepted")


def test_receipt_pagination_and_status(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    ingest.ingest(LegalIngestRequest(document, auth, b"x"))
    assert len(ingest.list_receipts(jurisdiction_id="CZ")) == 1
    assert ingest.ingest_status()["jurisdiction_count"] == 1

def test_rejects_host_suffix_attack_and_unpermitted_rights(tmp_path):
    ingest, document, auth, _ = setup(tmp_path)
    for wrong in (
        RawLegalDocument(
            jurisdiction_id="CZ", source_id="cz-law", external_document_id="x",
            source_url="https://laws.example.cz.attacker.invalid/acts/1",
            rights_status="permitted",
        ),
        RawLegalDocument(
            jurisdiction_id="CZ", source_id="cz-law", external_document_id="y",
            source_url="https://laws.example.cz/acts/2",
            rights_status="unknown",
        ),
    ):
        try:
            ingest.ingest(LegalIngestRequest(wrong, auth, b"x"))
        except (ValueError, PermissionError):
            pass
        else:
            raise AssertionError("untrusted source origin or unpermitted rights accepted")
