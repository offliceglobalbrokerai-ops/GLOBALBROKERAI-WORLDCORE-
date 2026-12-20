import json

import pytest

from worldcore.justice_bulk_batch_planner import plan_bulk_batches
from worldcore.justice_bulk_executor import (
    JusticeBulkExecutionError,
    execute_bulk_plan,
)
from worldcore.justice_http_transport import JusticeHttpResponse


BASE = "https://rozhodnuti.justice.cz/api/opendata"


def make_day(value, count):
    year, month, day = value.split("-")
    return {
        "year": int(year), "month": int(month), "day": value,
        "declared_count": count,
        "source_uri": f"{BASE}/{year}/{month}/{int(day):02d}?page=0",
    }


class Fetcher:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, uri):
        self.calls.append(uri)
        page = int(uri.split("page=")[1])
        payload = self.pages[uri.split("?", 1)[0]][page]
        raw = json.dumps(payload, separators=(",", ":")).encode()
        return JusticeHttpResponse(
            requested_uri=uri, final_uri=uri, status_code=200,
            content_type="application/json", etag=None, last_modified=None,
            retrieved_at_utc="2026-12-20T10:00:00+00:00",
            raw_body=raw, payload=payload,
        )


def test_executor_runs_all_batches_and_records_raw_only_status(tmp_path):
    plan = plan_bulk_batches([
        make_day("2026-12-19", 1), make_day("2026-12-20", 2),
    ], target_records_per_batch=10)
    pages = {
        f"{BASE}/2026/12/19": {0: {"items": [{"id": "a"}]}, 1: {"items": []}},
        f"{BASE}/2026/12/20": {0: {"items": [{"id": "b"}, {"id": "c"}]}, 1: {"items": []}},
    }
    result = execute_bulk_plan(
        plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    assert result["completed_batches"] == 1
    assert result["raw_rows_downloaded"] == 3
    assert result["canonical_decisions_imported"] == 0
    assert result["execution_status"] == "completed_raw_download_only"


def test_executor_resumes_after_day_failure_without_redownloading_completed_day(tmp_path):
    plan = plan_bulk_batches([
        make_day("2026-12-19", 1), make_day("2026-12-20", 1),
    ], target_records_per_batch=10)
    day1 = f"{BASE}/2026/12/19"

    class FailsOnSecondDay:
        def __init__(self):
            self.calls = []

        def __call__(self, uri):
            self.calls.append(uri)
            if "/2026/12/20?" in uri:
                raise OSError("simulated interruption")
            payload = {"items": [{"id": "first"}]} if "page=0" in uri else {"items": []}
            raw = json.dumps(payload).encode()
            return JusticeHttpResponse(
                requested_uri=uri, final_uri=uri, status_code=200,
                content_type="application/json", etag=None, last_modified=None,
                retrieved_at_utc="2026-12-20T10:00:00+00:00",
                raw_body=raw, payload=payload,
            )

    failing = FailsOnSecondDay()
    with pytest.raises(JusticeBulkExecutionError, match="stopped"):
        execute_bulk_plan(
            plan, fetch_response=failing, archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )
    second_calls = []

    def resume(uri):
        second_calls.append(uri)
        payload = {"items": [{"id": "second"}]} if "page=0" in uri else {"items": []}
        raw = json.dumps(payload).encode()
        return JusticeHttpResponse(
            requested_uri=uri, final_uri=uri, status_code=200,
            content_type="application/json", etag=None, last_modified=None,
            retrieved_at_utc="2026-12-20T10:00:00+00:00", raw_body=raw, payload=payload,
        )

    result = execute_bulk_plan(
        plan, fetch_response=resume, archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    assert all(day1 not in uri for uri in second_calls)
    assert result["completed_batches"] == 1
    assert result["raw_rows_downloaded"] == 2


def test_completed_resume_revalidates_archived_page_before_trusting_state(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 1)])
    pages = {
        f"{BASE}/2026/12/20": {
            0: {"items": [{"id": "decision-1"}]},
            1: {"items": []},
        }
    }
    first_fetcher = Fetcher(pages)
    first = execute_bulk_plan(
        plan, fetch_response=first_fetcher, archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    assert first["execution_status"] == "completed_raw_download_only"

    body = next(
        (tmp_path / plan["batches"][0]["batch_id"] / "decision_page")
        .glob("*page-000000.*.json")
    )
    body.write_bytes(b'{"items":[{"id":"tampered"}]}')

    retry_fetcher = Fetcher(pages)
    with pytest.raises(JusticeBulkExecutionError, match="stopped"):
        execute_bulk_plan(
            plan, fetch_response=retry_fetcher, archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )
    assert retry_fetcher.calls == []


def test_executor_rejects_malformed_saved_day_result(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    pages = {f"{BASE}/2026/12/20": {0: {"items": []}}}
    execute_bulk_plan(
        plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    state_path = next((tmp_path / "_control").glob("execution-*.json"))
    state = json.loads(state_path.read_text())
    batch_id = plan["batches"][0]["batch_id"]
    state["batches"][batch_id]["days"]["2026-12-20"] = {"terminal_empty_page_seen": True}
    state_path.write_text(json.dumps(state))
    with pytest.raises(JusticeBulkExecutionError, match="malformed day result"):
        execute_bulk_plan(
            plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )


def test_executor_rejects_empty_plan(tmp_path):
    plan = {"plan_version": "1.0.0", "batches": []}
    with pytest.raises(JusticeBulkExecutionError, match="at least one batch"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )


def test_executor_rejects_plan_with_mismatched_source_uri(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    plan["batches"][0]["days"][0]["source_uri"] = f"{BASE}/2026/12/19?page=0"
    with pytest.raises(JusticeBulkExecutionError, match="source URI"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )


def test_executor_rejects_changed_plan_on_resume(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    pages = {f"{BASE}/2026/12/20": {0: {"items": []}}}
    execute_bulk_plan(
        plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    changed = dict(plan)
    changed["source_declared_records_total"] = 1
    with pytest.raises(JusticeBulkExecutionError, match="another or changed plan"):
        execute_bulk_plan(
            changed, fetch_response=Fetcher(pages), archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )



def test_executor_refuses_existing_lock_without_fetching(tmp_path):
    control = tmp_path / "_control"
    control.mkdir()
    (control / "executor.lock").write_text('{"pid":123,"plan_sha256":"unknown"}')
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    fetcher = Fetcher({f"{BASE}/2026/12/20": {0: {"items": []}}})
    with pytest.raises(JusticeBulkExecutionError, match="executor.lock"):
        execute_bulk_plan(
            plan, fetch_response=fetcher, archive_root=tmp_path,
            min_interval_seconds=0,
        )
    assert fetcher.calls == []


def test_executor_rejects_symlinked_state_file(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    from worldcore.justice_bulk_executor import _canonical_digest
    digest = _canonical_digest(plan)
    control = tmp_path / "_control"
    control.mkdir()
    outside = tmp_path / "outside-state.json"
    outside.write_text("{}", encoding="utf-8")
    (control / f"execution-{digest}.json").symlink_to(outside)
    with pytest.raises(JusticeBulkExecutionError, match="regular file"):
        execute_bulk_plan(
            plan, fetch_response=Fetcher({f"{BASE}/2026/12/20": {0: {"items": []}}}),
            archive_root=tmp_path, min_interval_seconds=0,
        )



def test_executor_creates_missing_archive_root(tmp_path):
    archive_root = tmp_path / "new-archive-root"
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    result = execute_bulk_plan(
        plan, fetch_response=Fetcher({f"{BASE}/2026/12/20": {0: {"items": []}}}),
        archive_root=archive_root, min_interval_seconds=0, sleep=lambda _: None,
    )
    assert result["execution_status"] == "completed_raw_download_only"
    assert (archive_root / "_control").is_dir()



def test_executor_rejects_saved_day_with_forged_count_reconciliation(tmp_path):
    plan = plan_bulk_batches([make_day("2026-12-20", 1)])
    pages = {f"{BASE}/2026/12/20": {0: {"items": [{"id": "one"}]}, 1: {"items": []}}}
    execute_bulk_plan(
        plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    state_path = next((tmp_path / "_control").glob("execution-*.json"))
    state = json.loads(state_path.read_text())
    batch_id = plan["batches"][0]["batch_id"]
    state["batches"][batch_id]["days"]["2026-12-20"]["count_matches_declared"] = False
    state_path.write_text(json.dumps(state))
    with pytest.raises(JusticeBulkExecutionError, match="malformed day result"):
        execute_bulk_plan(
            plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )



@pytest.mark.parametrize("mutation", ["total", "batch_total", "batch_digest", "calendar_days"])
def test_executor_rejects_inconsistent_planner_aggregates(tmp_path, mutation):
    plan = plan_bulk_batches([make_day("2026-12-20", 2)])
    if mutation == "total":
        plan["source_declared_records_total"] = 999
    elif mutation == "batch_total":
        plan["batches"][0]["source_declared_records"] = 999
    elif mutation == "batch_digest":
        plan["batches"][0]["plan_sha256"] = "0" * 64
    else:
        plan["calendar_days"] = 999
    with pytest.raises(JusticeBulkExecutionError):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )



@pytest.mark.parametrize("field", ["imported_records", "verified_records"])
def test_executor_rejects_boolean_import_counters(tmp_path, field):
    plan = plan_bulk_batches([make_day("2026-12-20", 0)])
    plan[field] = False
    with pytest.raises(JusticeBulkExecutionError, match="imported or verified"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )



@pytest.mark.parametrize("mutation", ["declared_count", "batch_status", "top_status"])
def test_executor_rejects_forged_resume_state_against_plan(tmp_path, mutation):
    plan = plan_bulk_batches([make_day("2026-12-20", 1)])
    pages = {
        f"{BASE}/2026/12/20": {0: {"items": [{"id": "a"}]}, 1: {"items": []}},
    }
    fetcher = Fetcher(pages)
    execute_bulk_plan(
        plan, fetch_response=fetcher, archive_root=tmp_path,
        min_interval_seconds=0, sleep=lambda _: None,
    )
    state_path = next((tmp_path / "_control").glob("execution-*.json"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    batch_id = plan["batches"][0]["batch_id"]
    if mutation == "declared_count":
        state["batches"][batch_id]["days"]["2026-12-20"]["declared_count"] = 99
    elif mutation == "batch_status":
        state["batches"][batch_id]["status"] = "downloaded_with_reconciliation_mismatch"
    else:
        state["execution_status"] = "completed_raw_download_with_reconciliation_issues"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(JusticeBulkExecutionError):
        execute_bulk_plan(
            plan, fetch_response=Fetcher(pages), archive_root=tmp_path,
            min_interval_seconds=0, sleep=lambda _: None,
        )



def test_executor_rejects_reordered_days_even_with_valid_batch_digest(tmp_path):
    import hashlib

    plan = plan_bulk_batches([
        make_day("2026-12-19", 1), make_day("2026-12-20", 1),
    ], target_records_per_batch=10)
    batch = plan["batches"][0]
    batch["days"].reverse()
    identity = {
        "source_id": plan["source_id"],
        "adapter_version": plan["adapter_version"],
        "target_records_per_batch": plan["target_records_per_batch"],
        "days": batch["days"],
    }
    encoded = json.dumps(
        identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    batch["plan_sha256"] = digest
    batch["batch_id"] = f"justice-bulk-{digest[:20]}"
    batch["start_date"] = batch["days"][0]["day"]
    batch["end_date"] = batch["days"][-1]["day"]
    with pytest.raises(JusticeBulkExecutionError, match="chronological"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )



def test_executor_rejects_multi_day_batch_above_target_even_with_recomputed_hash(tmp_path):
    import hashlib

    plan = plan_bulk_batches([
        make_day("2026-12-19", 3), make_day("2026-12-20", 3),
    ], target_records_per_batch=10)
    plan["target_records_per_batch"] = 5
    batch = plan["batches"][0]
    identity = {
        "source_id": plan["source_id"],
        "adapter_version": plan["adapter_version"],
        "target_records_per_batch": 5,
        "days": batch["days"],
    }
    encoded = json.dumps(
        identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    batch["plan_sha256"] = digest
    batch["batch_id"] = f"justice-bulk-{digest[:20]}"
    with pytest.raises(JusticeBulkExecutionError, match="exceeds target"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )


def test_executor_rejects_reversed_batch_order(tmp_path):
    plan = plan_bulk_batches([
        make_day("2026-12-19", 1), make_day("2026-12-20", 1),
    ], target_records_per_batch=1)
    plan["batches"].reverse()
    for number, batch in enumerate(plan["batches"], start=1):
        batch["batch_number"] = number
    with pytest.raises(JusticeBulkExecutionError, match="chronological"):
        execute_bulk_plan(
            plan, fetch_response=lambda _: None, archive_root=tmp_path,
            min_interval_seconds=0,
        )
