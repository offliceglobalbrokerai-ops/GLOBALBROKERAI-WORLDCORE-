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


def test_run_audit_writes_year_month_day_and_page_receipts(tmp_path):
    import json
    from worldcore.justice_audit_runner import run_audit

    base = "https://rozhodnuti.justice.cz/api/opendata"
    year_uri = base
    month_uri = base + "/2026"
    day_uri = base + "/2026/12"
    page0_uri = base + "/2026/12/20?page=0"
    page1_uri = base + "/2026/12/20?page=1"

    class FakeTransport:
        def fetch_response(self, uri):
            payloads = {
                year_uri: [{"rok": 2026, "pocet": 1, "odkaz": month_uri}],
                month_uri: [{"mesic": 12, "pocet": 1, "odkaz": day_uri}],
                day_uri: [{"datum": "2026-12-20", "pocet": 1, "odkaz": page0_uri}],
                page0_uri: {"items": [{"id": "decision-1"}]},
                page1_uri: {"items": []},
            }
            payload = payloads[uri]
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

        def fetch_json(self, uri):
            return self.fetch_response(uri).payload

    summary = run_audit(
        output_dir=tmp_path,
        start_year=2026,
        end_year=2026,
        max_days=1,
        max_pages_per_day=5,
        transport=FakeTransport(),
    )
    lines = (tmp_path / summary["receipts_file"]).read_text(encoding="utf-8").splitlines()
    receipts = [json.loads(line) for line in lines]
    assert [r["calendar_level"] for r in receipts if r["record_kind"] == "calendar_catalogue"] == [
        "years", "months", "days"
    ]
    assert summary["receipts_written"] == 5
    assert summary["expected_records_from_selected_day_catalogues"] == 1
    assert summary["retrieved_records"] == 1
    assert summary["raw_fingerprints_are_verified_unique_decisions"] is False


def test_audit_day_rejects_repeated_nonempty_page_payload():
    import pytest
    from worldcore.justice_audit_runner import JusticeAuditRunnerError

    repeated = {"items": [{"id": "same-page"}]}
    fetcher = FakeFetcher({0: repeated, 1: repeated, 2: {"items": []}})
    with pytest.raises(JusticeAuditRunnerError, match="repeated page payload"):
        audit_day(
            {"year": 2026, "month": 12, "day": "2026-12-20", "declared_count": 2},
            fetch_response=fetcher,
            batch_id="repeat-page-test",
            max_pages=5,
        )


def test_audit_day_rejects_invalid_page_cap():
    import pytest
    from worldcore.justice_audit_runner import JusticeAuditRunnerError

    fetcher = FakeFetcher({0: {"items": []}})
    with pytest.raises(JusticeAuditRunnerError, match="max_pages"):
        audit_day(
            {"year": 2026, "month": 12, "day": "2026-12-20", "declared_count": 0},
            fetch_response=fetcher,
            batch_id="invalid-cap-test",
            max_pages=0,
        )



def test_run_audit_persists_exact_raw_bodies_when_archive_dir_is_set(tmp_path):
    import json
    from worldcore.justice_audit_runner import run_audit

    base = "https://rozhodnuti.justice.cz/api/opendata"
    payloads = {
        base: [{"rok": 2026, "pocet": 1, "odkaz": base + "/2026"}],
        base + "/2026": [{"mesic": 12, "pocet": 1, "odkaz": base + "/2026/12"}],
        base + "/2026/12": [{"datum": "2026-12-20", "pocet": 1,
                              "odkaz": base + "/2026/12/20?page=0"}],
        base + "/2026/12/20?page=0": {"items": [{"id": "decision-1"}]},
        base + "/2026/12/20?page=1": {"items": []},
    }

    class FakeTransport:
        def fetch_response(self, uri):
            payload = payloads[uri]
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            return JusticeHttpResponse(
                requested_uri=uri, final_uri=uri, status_code=200,
                content_type="application/json", etag=None, last_modified=None,
                retrieved_at_utc="2026-12-20T10:00:00+00:00",
                raw_body=raw, payload=payload,
                response_headers=(("Content-Type", "application/json"),),
            )

    archive = tmp_path / "raw"
    summary = run_audit(
        output_dir=tmp_path / "out", start_year=2026, end_year=2026,
        max_days=1, max_pages_per_day=5, transport=FakeTransport(),
        raw_archive_dir=archive,
    )
    assert summary["raw_http_bodies_persisted"] is True
    assert summary["raw_archive_items_persisted"] == 5
    manifests = list(archive.rglob("*.manifest.json"))
    bodies = [path for path in archive.rglob("*.json")
              if not path.name.endswith(".manifest.json")]
    assert len(bodies) == 5
    assert len(manifests) == 5



def test_audit_runner_accepts_stable_batch_id_for_archive_resume(tmp_path):
    import json
    from worldcore.justice_audit_runner import run_audit

    base = "https://rozhodnuti.justice.cz/api/opendata"
    payloads = {
        base: [{"rok": 2026, "pocet": 1, "odkaz": base + "/2026"}],
        base + "/2026": [{"mesic": 12, "pocet": 1, "odkaz": base + "/2026/12"}],
        base + "/2026/12": [{"datum": "2026-12-20", "pocet": 1,
                              "odkaz": base + "/2026/12/20?page=0"}],
        base + "/2026/12/20?page=0": {"items": [{"id": "decision-1"}]},
        base + "/2026/12/20?page=1": {"items": []},
    }

    class FakeTransport:
        def fetch_response(self, uri):
            payload = payloads[uri]
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            return JusticeHttpResponse(
                requested_uri=uri, final_uri=uri, status_code=200,
                content_type="application/json", etag=None, last_modified=None,
                retrieved_at_utc="2026-12-20T10:00:00+00:00",
                raw_body=raw, payload=payload,
            )

    archive = tmp_path / "raw"
    kwargs = dict(
        output_dir=tmp_path / "out", start_year=2026, end_year=2026,
        max_days=1, max_pages_per_day=5, transport=FakeTransport(),
        raw_archive_dir=archive, batch_id="stable-batch-2026",
    )
    first = run_audit(**kwargs)
    second = run_audit(**kwargs)
    assert first["batch_id"] == second["batch_id"] == "stable-batch-2026"
    assert second["raw_archive_items_persisted"] == 5
    assert second["daily_summaries"][0]["raw_page_payloads_persisted"] is True
