"""Synthetic end-to-end coverage for planner -> executor -> downloader -> raw archive.

These tests use deterministic in-memory HTTP responses. They do not contact
Justice Open Data and do not import canonical court decisions.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from worldcore.justice_bulk_batch_planner import plan_bulk_batches
from worldcore.justice_bulk_executor import (
    JusticeBulkExecutionError,
    _validate_plan,
    execute_bulk_plan,
)
from worldcore.justice_http_transport import JusticeHttpResponse


BASE = "https://rozhodnuti.justice.cz/api/opendata"


def source_day(value: str, count: int) -> dict[str, Any]:
    year, month, day = value.split("-")
    return {
        "year": int(year),
        "month": int(month),
        "day": value,
        "declared_count": count,
        "source_uri": f"{BASE}/{year}/{month}/{int(day):02d}?page=0",
    }


class SyntheticJusticeSource:
    def __init__(self, pages: dict[str, dict[int, dict[str, Any]]]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, uri: str) -> JusticeHttpResponse:
        self.calls.append(uri)
        base, query = uri.split("?", 1)
        page = int(query.removeprefix("page="))
        payload = self.pages[base][page]
        raw = json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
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
            response_headers=(("Content-Type", "application/json"),),
        )


def run(plan: dict[str, Any], source: SyntheticJusticeSource, archive: Path):
    return execute_bulk_plan(
        plan,
        fetch_response=source,
        archive_root=archive,
        min_interval_seconds=0,
        sleep=lambda _: None,
    )


def test_full_pipeline_archives_multiple_pages_and_terminal_pages(tmp_path):
    plan = plan_bulk_batches(
        [source_day("2026-12-19", 2), source_day("2026-12-20", 1)],
        target_records_per_batch=2,
    )
    source = SyntheticJusticeSource({
        f"{BASE}/2026/12/19": {
            0: {"items": [{"id": "a"}]},
            1: {"items": [{"id": "b"}]},
            2: {"items": []},
        },
        f"{BASE}/2026/12/20": {
            0: {"items": [{"id": "c"}]},
            1: {"items": []},
        },
    })

    result = run(plan, source, tmp_path)

    assert result["execution_status"] == "completed_raw_download_only"
    assert result["batch_count"] == 2
    assert result["completed_batches"] == 2
    assert result["raw_rows_downloaded"] == 3
    assert result["canonical_decisions_imported"] == 0
    assert result["verified_decisions"] == 0
    assert result["legal_reuse_approved"] is False
    assert len(source.calls) == 5

    manifests = list(tmp_path.glob("**/*.manifest.json"))
    checkpoints = list(tmp_path.glob("**/checkpoints/*.json"))
    assert len(manifests) == 5
    assert len(checkpoints) == 2
    for checkpoint in checkpoints:
        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
        assert saved["terminal_empty_page_seen"] is True
        assert saved["pages"][-1]["record_count"] == 0


def test_pipeline_reports_declared_count_mismatch_without_importing(tmp_path):
    plan = plan_bulk_batches([source_day("2026-12-20", 2)])
    source = SyntheticJusticeSource({
        f"{BASE}/2026/12/20": {
            0: {"items": [{"id": "only-one"}]},
            1: {"items": []},
        },
    })

    result = run(plan, source, tmp_path)

    assert result["execution_status"] == "completed_raw_download_with_reconciliation_issues"
    assert result["batch_statuses"][plan["batches"][0]["batch_id"]] == (
        "downloaded_with_reconciliation_mismatch"
    )
    assert result["raw_rows_downloaded"] == 1
    assert result["canonical_decisions_imported"] == 0
    assert result["verified_decisions"] == 0


def test_pipeline_resumes_after_mid_day_failure_without_refetching_archived_page(tmp_path):
    plan = plan_bulk_batches([source_day("2026-12-20", 2)])
    base = f"{BASE}/2026/12/20"

    class InterruptAfterFirstPage(SyntheticJusticeSource):
        def __call__(self, uri: str) -> JusticeHttpResponse:
            if "page=1" in uri:
                self.calls.append(uri)
                raise OSError("synthetic connection interruption")
            return super().__call__(uri)

    first = InterruptAfterFirstPage({
        base: {
            0: {"items": [{"id": "a"}]},
            1: {"items": [{"id": "b"}]},
            2: {"items": []},
        },
    })
    with pytest.raises(JusticeBulkExecutionError, match="stopped"):
        run(plan, first, tmp_path)

    assert any("page=0" in uri for uri in first.calls)
    assert any("page=1" in uri for uri in first.calls)

    resumed = SyntheticJusticeSource({
        base: {
            1: {"items": [{"id": "b"}]},
            2: {"items": []},
        },
    })
    result = run(plan, resumed, tmp_path)

    assert all("page=0" not in uri for uri in resumed.calls)
    assert result["execution_status"] == "completed_raw_download_only"
    assert result["raw_rows_downloaded"] == 2
    assert result["canonical_decisions_imported"] == 0


def test_pipeline_revalidates_raw_archive_before_accepting_completed_resume(tmp_path):
    plan = plan_bulk_batches([source_day("2026-12-20", 1)])
    base = f"{BASE}/2026/12/20"
    pages = {
        base: {
            0: {"items": [{"id": "authentic"}]},
            1: {"items": []},
        },
    }
    first = SyntheticJusticeSource(pages)
    run(plan, first, tmp_path)

    archived_body = next(
        path for path in (
            tmp_path / plan["batches"][0]["batch_id"] / "decision_page"
        ).glob("*page-000000.*.json")
        if not path.name.endswith(".manifest.json")
    )
    archived_body.write_bytes(b'{"items":[{"id":"altered"}]}')

    retry = SyntheticJusticeSource(pages)
    with pytest.raises(JusticeBulkExecutionError, match="stopped"):
        run(plan, retry, tmp_path)
    assert retry.calls == []



def test_planner_builds_deterministic_500k_declared_record_workload():
    first_day = date(2020, 1, 1)
    source_days = [
        source_day((first_day + timedelta(days=index)).isoformat(), 500)
        for index in range(1_000)
    ]

    plan = plan_bulk_batches(source_days, target_records_per_batch=5_000)
    repeated = plan_bulk_batches(
        list(reversed(source_days)), target_records_per_batch=5_000
    )

    assert plan["calendar_days"] == 1_000
    assert plan["source_declared_records_total"] == 500_000
    assert plan["batch_count"] == 100
    assert all(batch["source_declared_records"] == 5_000 for batch in plan["batches"])
    assert all(batch["day_count"] == 10 for batch in plan["batches"])
    assert [
        (batch["batch_id"], batch["plan_sha256"]) for batch in plan["batches"]
    ] == [
        (batch["batch_id"], batch["plan_sha256"]) for batch in repeated["batches"]
    ]
    assert plan["imported_records"] == 0
    assert plan["verified_records"] == 0
    assert plan["execution_status"] == "plan_only"
    plan_digest, executor_batches = _validate_plan(plan)
    assert len(plan_digest) == 64
    assert len(executor_batches) == 100
