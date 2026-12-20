import json

import pytest

from worldcore.justice_bulk_downloader import (
    JusticeBulkDownloadError,
    download_day_pages,
)
from worldcore.justice_http_transport import JusticeHttpResponse


BASE = "https://rozhodnuti.justice.cz/api/opendata/2026/12/20"


class Fetcher:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, uri):
        self.calls.append(uri)
        page = int(uri.split("page=")[1])
        payload = self.pages[page]
        raw = json.dumps(payload, separators=(",", ":")).encode()
        return JusticeHttpResponse(
            requested_uri=uri, final_uri=uri, status_code=200,
            content_type="application/json", etag=None, last_modified=None,
            retrieved_at_utc="2026-12-20T10:00:00+00:00",
            raw_body=raw, payload=payload,
        )


DAY = {"year": 2026, "month": 12, "day": "2026-12-20", "declared_count": 3}


def test_download_archives_pages_and_terminal_empty_checkpoint(tmp_path):
    fetcher = Fetcher({0: {"items": [{"id": 1}, {"id": 2}]},
                       1: {"items": [{"id": 3}]}, 2: {"items": []}})
    result = download_day_pages(
        DAY, fetch_response=fetcher, archive_root=tmp_path, batch_id="batch-01",
        min_interval_seconds=0, sleep=lambda _: None,
    )
    assert result["retrieved_raw_rows"] == 3
    assert result["terminal_empty_page_seen"] is True
    assert result["canonical_decisions_imported"] == 0
    assert len(list((tmp_path / "batch-01" / "decision_page").glob("*.json"))) == 6


def test_resume_starts_after_last_checkpointed_page(tmp_path):
    first_fetcher = Fetcher({0: {"items": [{"id": 1}]}})
    with pytest.raises(JusticeBulkDownloadError, match="page limit"):
        download_day_pages(
            DAY, fetch_response=first_fetcher, archive_root=tmp_path, batch_id="batch-02",
            max_pages=1, min_interval_seconds=0,
        )
    second_fetcher = Fetcher({1: {"items": [{"id": 2}, {"id": 3}]}, 2: {"items": []}})
    result = download_day_pages(
        DAY, fetch_response=second_fetcher, archive_root=tmp_path, batch_id="batch-02",
        max_pages=4, min_interval_seconds=0,
    )
    assert [uri.split("page=")[1] for uri in second_fetcher.calls] == ["1", "2"]
    assert result["retrieved_raw_rows"] == 3


def test_resume_rejects_tampered_archived_page(tmp_path):
    fetcher = Fetcher({0: {"items": [{"id": 1}]}})
    with pytest.raises(JusticeBulkDownloadError, match="page limit"):
        download_day_pages(
            DAY, fetch_response=fetcher, archive_root=tmp_path, batch_id="batch-03",
            max_pages=1, min_interval_seconds=0,
        )
    body = next((tmp_path / "batch-03" / "decision_page").glob("*.json"))
    body.write_bytes(b"tampered")
    with pytest.raises(JusticeBulkDownloadError, match="integrity"):
        download_day_pages(
            DAY, fetch_response=Fetcher({1: {"items": []}}), archive_root=tmp_path,
            batch_id="batch-03", max_pages=3, min_interval_seconds=0,
        )


def test_repeated_page_payload_is_rejected(tmp_path):
    same = {"items": [{"id": "duplicate-page"}]}
    with pytest.raises(JusticeBulkDownloadError, match="repeated page"):
        download_day_pages(
            DAY, fetch_response=Fetcher({0: same, 1: same}), archive_root=tmp_path,
            batch_id="batch-04", max_pages=3, min_interval_seconds=0,
        )


def test_terminal_checkpoint_is_idempotent_and_does_not_fetch_again(tmp_path):
    fetcher = Fetcher({0: {"items": []}})
    download_day_pages(
        {**DAY, "declared_count": 0}, fetch_response=fetcher,
        archive_root=tmp_path, batch_id="batch-05", min_interval_seconds=0,
    )
    again = Fetcher({})
    result = download_day_pages(
        {**DAY, "declared_count": 0}, fetch_response=again,
        archive_root=tmp_path, batch_id="batch-05", min_interval_seconds=0,
    )
    assert result["terminal_empty_page_seen"] is True
    assert again.calls == []


def test_checkpoint_cannot_hide_an_empty_terminal_page(tmp_path):
    fetcher = Fetcher({0: {"items": []}})
    download_day_pages(
        {**DAY, "declared_count": 0}, fetch_response=fetcher,
        archive_root=tmp_path, batch_id="batch-07", min_interval_seconds=0,
    )
    checkpoint = tmp_path / "batch-07" / "checkpoints" / "2026-12-20.json"
    value = json.loads(checkpoint.read_text())
    value["terminal_empty_page_seen"] = False
    checkpoint.write_text(json.dumps(value))
    with pytest.raises(JusticeBulkDownloadError, match="does not mark it terminal"):
        download_day_pages(
            {**DAY, "declared_count": 0}, fetch_response=Fetcher({}),
            archive_root=tmp_path, batch_id="batch-07", min_interval_seconds=0,
        )


def test_checkpoint_rejects_boolean_page_number(tmp_path):
    fetcher = Fetcher({0: {"items": [{"id": 1}]}})
    with pytest.raises(JusticeBulkDownloadError, match="page limit"):
        download_day_pages(
            DAY, fetch_response=fetcher, archive_root=tmp_path, batch_id="batch-08",
            max_pages=1, min_interval_seconds=0,
        )
    checkpoint = tmp_path / "batch-08" / "checkpoints" / "2026-12-20.json"
    value = json.loads(checkpoint.read_text())
    value["pages"][0]["page_number"] = False
    checkpoint.write_text(json.dumps(value))
    with pytest.raises(JusticeBulkDownloadError, match="page sequence"):
        download_day_pages(
            DAY, fetch_response=Fetcher({1: {"items": []}}), archive_root=tmp_path,
            batch_id="batch-08", max_pages=3, min_interval_seconds=0,
        )


def test_checkpoint_identity_mismatch_is_rejected(tmp_path):
    fetcher = Fetcher({0: {"items": []}})
    download_day_pages(
        {**DAY, "declared_count": 0}, fetch_response=fetcher,
        archive_root=tmp_path, batch_id="batch-06", min_interval_seconds=0,
    )
    checkpoint = tmp_path / "batch-06" / "checkpoints" / "2026-12-20.json"
    value = json.loads(checkpoint.read_text())
    value["batch_id"] = "other-batch"
    checkpoint.write_text(json.dumps(value))
    with pytest.raises(JusticeBulkDownloadError, match="identity"):
        download_day_pages(
            DAY, fetch_response=Fetcher({}), archive_root=tmp_path,
            batch_id="batch-06", min_interval_seconds=0,
        )



def test_checkpoint_rejects_symlink_target(tmp_path):
    checkpoint_dir = tmp_path / "batch-symlink" / "checkpoints"
    checkpoint_dir.mkdir(parents=True)
    outside = tmp_path / "outside-checkpoint.json"
    outside.write_text("{}", encoding="utf-8")
    (checkpoint_dir / "2026-12-20.json").symlink_to(outside)
    with pytest.raises(JusticeBulkDownloadError, match="regular file"):
        download_day_pages(
            DAY, fetch_response=Fetcher({}), archive_root=tmp_path,
            batch_id="batch-symlink", min_interval_seconds=0,
        )


def test_checkpoint_rejects_symlinked_checkpoint_directory(tmp_path):
    outside = tmp_path / "outside-checkpoints"
    outside.mkdir()
    batch_dir = tmp_path / "batch-symlink-dir"
    batch_dir.mkdir()
    (batch_dir / "checkpoints").symlink_to(outside, target_is_directory=True)
    with pytest.raises(JusticeBulkDownloadError, match="real directory"):
        download_day_pages(
            DAY, fetch_response=Fetcher({}), archive_root=tmp_path,
            batch_id="batch-symlink-dir", min_interval_seconds=0,
        )



def test_checkpoint_creates_missing_archive_and_batch_directories(tmp_path):
    archive_root = tmp_path / "new-archive-root"
    result = download_day_pages(
        {**DAY, "declared_count": 0}, fetch_response=Fetcher({0: {"items": []}}),
        archive_root=archive_root, batch_id="batch-new", min_interval_seconds=0,
    )
    assert result["terminal_empty_page_seen"] is True
    assert (archive_root / "batch-new" / "checkpoints" / "2026-12-20.json").is_file()
