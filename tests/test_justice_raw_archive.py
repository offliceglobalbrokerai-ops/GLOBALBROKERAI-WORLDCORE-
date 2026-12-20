import hashlib
import json

import pytest

from worldcore.justice_http_transport import JusticeHttpResponse
from worldcore.justice_raw_archive import JusticeRawArchiveError, persist_raw_response


def make_response(body=b'{"ok":true}'):
    return JusticeHttpResponse(
        requested_uri="https://rozhodnuti.justice.cz/api/opendata/2026",
        final_uri="https://rozhodnuti.justice.cz/api/opendata/2026",
        status_code=200,
        content_type="application/json",
        etag='"tag"',
        last_modified="Sat, 20 Dec 2026 10:00:00 GMT",
        retrieved_at_utc="2026-12-20T10:00:00+00:00",
        raw_body=body,
        payload={"ok": True},
        response_headers=(("Content-Type", "application/json"), ("ETag", '"tag"')),
    )


def test_persist_raw_response_keeps_exact_bytes_and_manifest(tmp_path):
    raw = b'{ "ok" : true }\n'
    result = persist_raw_response(
        make_response(raw), archive_root=tmp_path, batch_id="batch-01",
        item_id="years", record_kind="catalogue",
    )
    body = tmp_path / result["raw_response_file"]
    manifest_path = tmp_path / result["manifest_file"]
    assert body.read_bytes() == raw
    assert result["raw_response_sha256"] == hashlib.sha256(raw).hexdigest()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["response_headers"][0] == ["Content-Type", "application/json"]
    assert manifest["legal_reuse_approved"] is False


def test_archive_refuses_overwrite(tmp_path):
    response = make_response()
    persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                         item_id="years", record_kind="catalogue")
    with pytest.raises(JusticeRawArchiveError, match="already exists"):
        persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                             item_id="years", record_kind="catalogue")


@pytest.mark.parametrize("bad", ["../escape", "", "contains spaces", "x/y"])
def test_archive_rejects_unsafe_identifiers(tmp_path, bad):
    with pytest.raises(JusticeRawArchiveError):
        persist_raw_response(make_response(), archive_root=tmp_path, batch_id=bad,
                             item_id="years", record_kind="catalogue")



def test_archive_is_idempotent_when_existing_pair_matches(tmp_path):
    response = make_response()
    first = persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                                 item_id="years", record_kind="catalogue")
    second = persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                                  item_id="years", record_kind="catalogue")
    assert first["raw_response_sha256"] == second["raw_response_sha256"]
    assert second["resumed_existing"] is True


def test_archive_detects_tampered_existing_body(tmp_path):
    response = make_response()
    first = persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                                 item_id="years", record_kind="catalogue")
    body = tmp_path / first["raw_response_file"]
    body.write_bytes(b"tampered")
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_response(response, archive_root=tmp_path, batch_id="batch-01",
                             item_id="years", record_kind="catalogue")


def test_persist_raw_detail_response_archives_non_json_bytes(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import persist_raw_detail_response

    body = b"%PDF-1.7\x00binary"
    digest = hashlib.sha256(body).hexdigest()
    response = JusticeRawDetailResponse(
        requested_uri="https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
        final_uri="https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
        status_code=200,
        content_type="application/pdf",
        etag=None,
        last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00",
        raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
        raw_response_sha256=digest,
    )
    result = persist_raw_detail_response(
        response, archive_root=tmp_path, batch_id="batch-01", item_id="detail-01"
    )
    assert (tmp_path / result["raw_response_file"]).read_bytes() == body
    manifest_bytes = (tmp_path / result["manifest_file"]).read_bytes()
    assert manifest_bytes.endswith(b"\n")
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    assert manifest["content_type"] == "application/pdf"
    assert manifest["detail_route_contract_verified"] is False
    assert manifest["detail_response_importable"] is False
    assert manifest["decision_record_promoted"] is False
    assert manifest["source_verified"] is False
    assert manifest["legal_reuse_approved"] is False


def test_detail_archive_rejects_tampered_identity_metadata(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import persist_raw_detail_response

    body = b"raw-detail"
    response = JusticeRawDetailResponse(
        requested_uri="https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
        final_uri="https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb",
        status_code=200, content_type="application/pdf", etag=None, last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00", raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )
    result = persist_raw_detail_response(response, archive_root=tmp_path,
                                         batch_id="batch-01", item_id="detail-02")
    manifest_path = tmp_path / result["manifest_file"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["requested_uri"] = "https://evil.example/forged"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_detail_response(response, archive_root=tmp_path,
                                    batch_id="batch-01", item_id="detail-02")


def test_non_200_detail_is_archived_as_evidence_not_importable(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import persist_raw_detail_response

    body = b"not-found"
    uri = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"
    response = JusticeRawDetailResponse(
        requested_uri=uri, final_uri=uri, status_code=404, content_type="text/html",
        etag=None, last_modified=None, retrieved_at_utc="2026-12-20T12:00:00+00:00",
        raw_body=body, response_headers=(("Content-Type", "text/html"),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )
    result = persist_raw_detail_response(response, archive_root=tmp_path,
                                         batch_id="batch-01", item_id="detail-404")
    manifest = json.loads((tmp_path / result["manifest_file"]).read_text(encoding="utf-8"))
    assert manifest["http_status"] == 404
    assert manifest["detail_response_importable"] is False
    assert manifest["decision_record_promoted"] is False


def test_archive_rejects_symlinked_batch_directory(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "batch-01").symlink_to(outside, target_is_directory=True)
    with pytest.raises(JusticeRawArchiveError, match="real directory"):
        persist_raw_response(
            make_response(), archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )


def test_archive_rejects_symlinked_existing_body(tmp_path):
    result = persist_raw_response(
        make_response(), archive_root=tmp_path, batch_id="batch-01",
        item_id="years", record_kind="catalogue",
    )
    body = tmp_path / result["raw_response_file"]
    outside = tmp_path / "outside-body"
    outside.write_bytes(make_response().raw_body)
    body.unlink()
    body.symlink_to(outside)
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_response(
            make_response(), archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )



def test_archive_detects_broken_symlink_as_existing_entry(tmp_path):
    response = make_response()
    digest = hashlib.sha256(response.raw_body).hexdigest()
    item_dir = tmp_path / "batch-01" / "catalogue"
    item_dir.mkdir(parents=True)
    body = item_dir / f"years.{digest}.json"
    body.symlink_to(item_dir / "missing-target")
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_response(
            response, archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )


def test_archive_preserves_body_when_manifest_creation_fails(tmp_path, monkeypatch):
    import worldcore.justice_raw_archive as archive

    original = archive._atomic_create

    def fail_manifest(path, content):
        if path.name.endswith(".manifest.json"):
            raise OSError("simulated manifest write failure")
        return original(path, content)

    monkeypatch.setattr(archive, "_atomic_create", fail_manifest)
    with pytest.raises(OSError, match="simulated manifest"):
        persist_raw_response(
            make_response(), archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )
    item_dir = tmp_path / "batch-01" / "catalogue"
    bodies = list(item_dir.glob("*.json"))
    assert len(bodies) == 1
    assert bodies[0].read_bytes() == make_response().raw_body
    assert not list(item_dir.glob("*.manifest.json"))



def test_archive_rejects_tampered_source_identity_metadata(tmp_path):
    response = make_response()
    result = persist_raw_response(
        response, archive_root=tmp_path, batch_id="batch-01",
        item_id="years", record_kind="catalogue",
    )
    manifest_path = tmp_path / result["manifest_file"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["requested_uri"] = "https://evil.example/forged"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_response(
            response, archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )


def test_archive_rejects_non_object_manifest(tmp_path):
    response = make_response()
    result = persist_raw_response(
        response, archive_root=tmp_path, batch_id="batch-01",
        item_id="years", record_kind="catalogue",
    )
    manifest_path = tmp_path / result["manifest_file"]
    manifest_path.write_text("[]", encoding="utf-8")
    with pytest.raises(JusticeRawArchiveError, match="integrity verification"):
        persist_raw_response(
            response, archive_root=tmp_path, batch_id="batch-01",
            item_id="years", record_kind="catalogue",
        )


def test_detail_archive_binds_exact_daily_source_record(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import persist_raw_detail_response

    uri = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"
    daily = {
        "soud": "Okresní soud v Mostě",
        "jednaciCislo": "14 C 263/2020-19",
        "datumVydani": "2020-09-22",
        "odkaz": uri,
    }
    body = b"%PDF-1.7 linked"
    response = JusticeRawDetailResponse(
        requested_uri=uri, final_uri=uri, status_code=200,
        content_type="application/pdf", etag=None, last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00", raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )
    result = persist_raw_detail_response(
        response, archive_root=tmp_path, batch_id="batch-01",
        item_id="1d6380c9-0364-498a-b494-d162a90121cb",
        source_daily_record=daily,
    )
    manifest = json.loads((tmp_path / result["manifest_file"]).read_text(encoding="utf-8"))
    assert manifest["source_daily_record_binding_status"] == "uri_and_uuid_matched"
    assert manifest["source_daily_detail_uri"] == uri
    assert manifest["source_daily_detail_uuid"] == "1d6380c9-0364-498a-b494-d162a90121cb"
    assert len(manifest["source_daily_record_fingerprint_sha256"]) == 64
    assert manifest["source_daily_court_name"] == "Okresní soud v Mostě"
    assert manifest["decision_record_promoted"] is False
    assert manifest["legal_reuse_approved"] is False


def test_detail_archive_rejects_daily_record_uri_mismatch(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import JusticeRawArchiveError, persist_raw_detail_response

    uri = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"
    daily = {
        "soud": "Okresní soud v Mostě",
        "jednaciCislo": "14 C 263/2020-19",
        "datumVydani": "2020-09-22",
        "odkaz": uri.replace("1d6380c9-0364-498a-b494-d162a90121cb",
                             "48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2"),
    }
    body = b"wrong binding"
    response = JusticeRawDetailResponse(
        requested_uri=uri, final_uri=uri, status_code=200,
        content_type="application/pdf", etag=None, last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00", raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )
    with pytest.raises(JusticeRawArchiveError, match="cannot be bound"):
        persist_raw_detail_response(
            response, archive_root=tmp_path, batch_id="batch-01",
            item_id="1d6380c9-0364-498a-b494-d162a90121cb",
            source_daily_record=daily,
        )


def test_detail_archive_requires_item_id_to_equal_source_uuid(tmp_path):
    import hashlib
    from worldcore.justice_detail_probe import JusticeRawDetailResponse
    from worldcore.justice_raw_archive import JusticeRawArchiveError, persist_raw_detail_response

    uri = "https://rozhodnuti.justice.cz/api/finaldoc/1d6380c9-0364-498a-b494-d162a90121cb"
    daily = {
        "soud": "Okresní soud v Mostě",
        "jednaciCislo": "14 C 263/2020-19",
        "datumVydani": "2020-09-22",
        "odkaz": uri,
    }
    body = b"wrong item id"
    response = JusticeRawDetailResponse(
        requested_uri=uri, final_uri=uri, status_code=200,
        content_type="application/pdf", etag=None, last_modified=None,
        retrieved_at_utc="2026-12-20T12:00:00+00:00", raw_body=body,
        response_headers=(("Content-Type", "application/pdf"),),
        raw_response_sha256=hashlib.sha256(body).hexdigest(),
    )
    with pytest.raises(JusticeRawArchiveError, match="cannot be bound"):
        persist_raw_detail_response(
            response, archive_root=tmp_path, batch_id="batch-01",
            item_id="another-id", source_daily_record=daily,
        )
