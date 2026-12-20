from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


def doc(**overrides):
    values = dict(
        jurisdiction_id="CZ",
        source_id="cz-esbirka",
        external_document_id="222-2016-sb.pdf",
        source_url="https://e-sbirka.gov.cz/sb/2016/222",
        rights_status="unknown",
        media_type="application/pdf",
        language="cs",
    )
    values.update(overrides)
    return RawLegalDocument(**values)


def test_archive_and_read_content(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    saved = archive.archive(doc(), b"official document fixture")
    assert archive.read_content(saved["archive_id"]) == b"official document fixture"
    assert saved["byte_length"] == len(b"official document fixture")


def test_same_document_and_bytes_are_idempotent(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    first = archive.archive(doc(), b"same bytes")
    second = archive.archive(doc(), b"same bytes")
    assert first["archive_id"] == second["archive_id"]
    assert archive.archive_status()["document_count"] == 1


def test_changed_bytes_create_new_immutable_record(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    first = archive.archive(doc(), b"version one")
    second = archive.archive(doc(), b"version two")
    assert first["archive_id"] != second["archive_id"]
    assert archive.read_content(first["archive_id"]) == b"version one"
    assert archive.read_content(second["archive_id"]) == b"version two"


def test_identical_bytes_share_content_object(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    first = archive.archive(doc(external_document_id="a.pdf"), b"shared bytes")
    second = archive.archive(doc(external_document_id="b.pdf"), b"shared bytes")
    assert first["content_sha256"] == second["content_sha256"]
    assert first["storage_key"] == second["storage_key"]
    assert archive.archive_status()["unique_object_count"] == 1


def test_rejects_http_and_embedded_credentials(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    for url in ("http://example.org/doc", "https://user:pass@example.org/doc"):
        try:
            archive.archive(doc(source_url=url), b"x")
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe source URL accepted")


def test_rejects_naive_timestamps_and_invalid_rights(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    for item in (doc(published_at="2026-01-01T00:00:00"),
                 doc(rights_status="assumed_public_domain")):
        try:
            archive.archive(item, b"x")
        except ValueError:
            pass
        else:
            raise AssertionError("invalid metadata accepted")


def test_enforces_document_size_limit(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db",
                              max_document_bytes=3)
    try:
        archive.archive(doc(), b"four")
    except ValueError:
        pass
    else:
        raise AssertionError("oversized document accepted")


def test_detects_content_tampering(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    saved = archive.archive(doc(), b"original")
    path = tmp_path / "objects" / saved["content_sha256"][:2] / saved["content_sha256"][2:]
    path.write_bytes(b"tampered")
    try:
        archive.read_content(saved["archive_id"])
    except OSError:
        pass
    else:
        raise AssertionError("tampered content was returned")


def test_pagination_and_filters(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    archive.archive(doc(external_document_id="a"), b"a")
    archive.archive(doc(external_document_id="b"), b"b")
    archive.archive(doc(jurisdiction_id="US", source_id="us-gov",
                        external_document_id="c"), b"c")
    assert len(archive.list_documents(jurisdiction_id="CZ")) == 2
    assert len(archive.list_documents(source_id="us-gov")) == 1
    assert len(archive.list_documents(limit=1, offset=1)) == 1


def test_rejects_invalid_pagination(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", tmp_path / "archive.db")
    for limit, offset in ((0, 0), (1001, 0), (1, -1)):
        try:
            archive.list_documents(limit=limit, offset=offset)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid pagination accepted")
