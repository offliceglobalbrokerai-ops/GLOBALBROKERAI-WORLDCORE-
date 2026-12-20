import pytest

from worldcore.justice_bulk_batch_planner import (
    JusticeBulkPlanError,
    plan_bulk_batches,
)


BASE = "https://rozhodnuti.justice.cz/api/opendata"


def day(value, count):
    year, month, _ = value.split("-")
    return {
        "year": int(year),
        "month": int(month),
        "day": value,
        "declared_count": count,
        "source_uri": f"{BASE}/{year}/{month}/{int(value[-2:]):02d}?page=0",
    }


def test_groups_complete_days_under_target_and_counts_declarations_only():
    result = plan_bulk_batches([
        day("2026-01-01", 2),
        day("2026-01-02", 3),
        day("2026-01-03", 4),
    ], target_records_per_batch=5)
    assert result["batch_count"] == 2
    assert [x["source_declared_records"] for x in result["batches"]] == [5, 4]
    assert all(x["execution_status"] == "planned_not_fetched" for x in result["batches"])
    assert result["imported_records"] == 0
    assert result["verified_records"] == 0


def test_single_oversized_day_is_kept_whole_and_flagged():
    result = plan_bulk_batches([day("2026-01-01", 12)], target_records_per_batch=5)
    assert result["batch_count"] == 1
    assert result["batches"][0]["oversized_single_day"] is True
    assert result["batches"][0]["source_declared_records"] == 12


def test_batch_ids_are_deterministic_and_input_order_independent():
    rows = [day("2026-01-02", 3), day("2026-01-01", 2)]
    first = plan_bulk_batches(rows, target_records_per_batch=5)
    second = plan_bulk_batches(list(reversed(rows)), target_records_per_batch=5)
    assert first["batches"][0]["batch_id"] == second["batches"][0]["batch_id"]


def test_duplicate_dates_are_rejected():
    with pytest.raises(JusticeBulkPlanError, match="duplicate"):
        plan_bulk_batches([day("2026-01-01", 1), day("2026-01-01", 1)])


def test_parent_date_mismatch_is_rejected():
    row = day("2026-01-01", 1)
    row["month"] = 2
    with pytest.raises(JusticeBulkPlanError, match="parent"):
        plan_bulk_batches([row])


def test_non_official_uri_is_rejected():
    row = day("2026-01-01", 1)
    row["source_uri"] = "https://example.com/data"
    with pytest.raises(ValueError):
        plan_bulk_batches([row])


@pytest.mark.parametrize("target", [0, -1, True, 1.5])
def test_invalid_target_is_rejected(target):
    with pytest.raises(JusticeBulkPlanError):
        plan_bulk_batches([], target_records_per_batch=target)
