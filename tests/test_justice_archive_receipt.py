import hashlib

import pytest

from worldcore.justice_http_transport import JusticeHttpResponse
from worldcore.justice_archive_receipt import (
    JusticeArchiveReceiptError,
    build_page_archive_receipt,
)


def response(body=b'{"items": [1, 2]}'):
    return JusticeHttpResponse(
        requested_uri="https://rozhodnuti.justice.cz/api/opendata/2026/12/20?page=0",
        final_uri="https://rozhodnuti.justice.cz/api/opendata/2026/12/20?page=0",
        status_code=200,
        content_type="application/json; charset=utf-8",
        etag='"abc"',
        last_modified="Sat, 20 Dec 2026 10:00:00 GMT",
        retrieved_at_utc="2026-12-20T10:00:00+00:00",
        raw_body=body,
        payload={"items": [1, 2]},
    )


def test_receipt_hashes_exact_raw_bytes_and_records_metadata():
    raw = b'{"items": [1, 2]}'
    receipt = build_page_archive_receipt(
        response(raw), batch_id="justice-2026-12-20-a", page_number=0, record_count=2
    )
    assert receipt["raw_response_sha256"] == hashlib.sha256(raw).hexdigest()
    assert receipt["raw_response_bytes"] == len(raw)
    assert receipt["record_count"] == 2
    assert receipt["payload_persisted"] is False
    assert receipt["legal_reuse_approved"] is False


def test_receipt_rejects_non_200_status():
    bad = response()
    bad = JusticeHttpResponse(**{**bad.__dict__, "status_code": 206})
    with pytest.raises(JusticeArchiveReceiptError):
        build_page_archive_receipt(bad, batch_id="b1", page_number=0, record_count=2)


def test_receipt_rejects_invalid_counts():
    with pytest.raises(JusticeArchiveReceiptError):
        build_page_archive_receipt(response(), batch_id="b1", page_number=-1, record_count=2)
