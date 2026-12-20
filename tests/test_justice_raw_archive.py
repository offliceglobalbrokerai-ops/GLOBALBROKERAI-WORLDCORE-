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
