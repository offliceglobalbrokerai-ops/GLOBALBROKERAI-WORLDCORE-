from pathlib import Path

from worldcore.justice_audit_runner import audit_day
from worldcore.justice_http_transport import JusticeHttpResponse


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, uri):
        self.calls.append(uri)
        page = int(uri.split("page=")[1])
        payload = self.pages[page]
        import json
        raw = json.dumps(payload, separators=(",", ":")).encode()
        return JusticeHttpResponse(
            requested_uri=uri,
            final_uri=uri,
            status_code=200,
            content_type="application/json",
            etag=None,
            last_modified=None,
            retrieved_at_utc="2026-12-20T10:00:00+00:00",
            raw_body=raw,
            payload=payload,
        )


def test_audit_day_counts_records_and_terminal_empty_page():
    fetcher = FakeFetcher({
        0: {"items": [{"id": "a"}, {"id": "b"}]},
        1: {"items": [{"id": "b"}]},
        2: {"items": []},
    })
    receipts, summary, fingerprints = audit_day(
        {"year": 2026, "month": 12, "day": "2026-12-20", "declared_count": 3},
        fetch_response=fetcher,
        batch_id="test-batch",
        max_pages=5,
    )
    assert len(receipts) == 3
    assert summary["retrieved"] == 3
    assert summary["unique_raw_records"] == 2
    assert summary["duplicates_within_day"] == 1
    assert summary["count_matches_expected"] is True
    assert len(fingerprints) == 2


def test_audit_day_fails_if_page_cap_prevents_terminal_empty_page():
    fetcher = FakeFetcher({0: {"items": [{"id": "a"}]}})
    import pytest
    from worldcore.justice_audit_runner import JusticeAuditRunnerError
    with pytest.raises(JusticeAuditRunnerError):
        audit_day(
            {"year": 2026, "month": 12, "day": "2026-12-20", "declared_count": 1},
            fetch_response=fetcher,
            batch_id="test-batch",
            max_pages=1,
        )
