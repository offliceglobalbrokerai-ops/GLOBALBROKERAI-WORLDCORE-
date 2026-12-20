"""Sequential resumable executor for planned Justice bulk batches."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import stat
from contextlib import contextmanager
from pathlib import Path
from datetime import date
from typing import Any, Callable, Mapping

from worldcore.justice_bulk_downloader import (
    download_day_pages,
)
from worldcore.justice_http_transport import JusticeHttpResponse
from worldcore.justice_opendata_client import day_page_url


class JusticeBulkExecutionError(RuntimeError):
    """Raised when a bulk plan or execution checkpoint is inconsistent."""


def _canonical_digest(value: Any) -> str:
    try:
        payload = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise JusticeBulkExecutionError("bulk plan is not canonical JSON") from exc
    return hashlib.sha256(payload).hexdigest()


def _ensure_real_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise JusticeBulkExecutionError("execution control path is not a real directory")


@contextmanager
def _exclusive_executor_lock(control_dir: Path, plan_digest: str):
    """Single-writer lock; an existing lock is never removed automatically."""
    _ensure_real_directory(control_dir.parent)
    _ensure_real_directory(control_dir)
    lock_path = control_dir / "executor.lock"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(lock_path, flags, 0o600)
    except FileExistsError as exc:
        raise JusticeBulkExecutionError(
            "another executor may be active; inspect and resolve executor.lock manually"
        ) from exc
    identity = os.fstat(fd)
    try:
        payload = json.dumps({"pid": os.getpid(), "plan_sha256": plan_digest}, sort_keys=True).encode("utf-8")
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        dir_fd = os.open(control_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        yield
    finally:
        try:
            current = lock_path.lstat()
            if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                lock_path.unlink()
                dir_fd = os.open(control_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        except FileNotFoundError:
            pass


def _write_state(path: Path, state: Mapping[str, Any]) -> None:
    _ensure_real_directory(path.parent.parent)
    _ensure_real_directory(path.parent)
    if path.exists() or path.is_symlink():
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise JusticeBulkExecutionError("execution state target is not a regular file")
        except FileNotFoundError as exc:
            raise JusticeBulkExecutionError("execution state target disappeared") from exc
    data = (json.dumps(state, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    fd, temp_name = tempfile.mkstemp(prefix=".bulk-state-", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        temp.unlink(missing_ok=True)


def _load_state(
    path: Path, *, plan_digest: str, batch_ids: list[str],
    expected_days_by_batch: Mapping[str, Mapping[str, int]],
) -> dict[str, Any]:
    if path.exists() or path.is_symlink():
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise JusticeBulkExecutionError("execution state target is not a regular file")
        except FileNotFoundError as exc:
            raise JusticeBulkExecutionError("execution state target disappeared") from exc
    else:
        return {
            "state_version": "1.0.0",
            "plan_sha256": plan_digest,
            "batch_ids": batch_ids,
            "batches": {},
            "execution_status": "in_progress",
        }
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JusticeBulkExecutionError("execution state is unreadable; refusing resume") from exc
    if (not isinstance(state, dict)
            or state.get("state_version") != "1.0.0"
            or state.get("plan_sha256") != plan_digest
            or state.get("batch_ids") != batch_ids
            or not isinstance(state.get("batches"), dict)
            or state.get("execution_status") not in {
                "in_progress", "completed_raw_download_only",
                "completed_raw_download_with_reconciliation_issues",
            }):
        raise JusticeBulkExecutionError("execution state belongs to another or changed plan")
    allowed_batch_statuses = {
        "pending", "in_progress", "interrupted_or_failed", "incomplete",
        "downloaded_with_reconciliation_mismatch", "downloaded_raw_only",
    }
    required_day_fields = {
        "date", "pages_including_terminal_empty_page", "retrieved_raw_rows",
        "declared_count", "count_matches_declared", "terminal_empty_page_seen",
        "resumed_from_checkpoint", "raw_pages_archived",
        "canonical_decisions_imported", "verified_decisions",
        "legal_reuse_approved", "status", "execution_status",
    }
    for batch_id, batch_state in state["batches"].items():
        if (batch_id not in batch_ids or not isinstance(batch_state, dict)
                or batch_state.get("status") not in allowed_batch_statuses
                or not isinstance(batch_state.get("days"), dict)):
            raise JusticeBulkExecutionError("execution state contains a malformed batch")
        expected_days = expected_days_by_batch.get(batch_id)
        if expected_days is None or not set(batch_state["days"]).issubset(set(expected_days)):
            raise JusticeBulkExecutionError("execution state contains an unknown planned day")
        for day_text, result in batch_state["days"].items():
            retrieved = result.get("retrieved_raw_rows") if isinstance(result, dict) else None
            declared = result.get("declared_count") if isinstance(result, dict) else None
            pages_count = result.get("pages_including_terminal_empty_page") if isinstance(result, dict) else None
            matches = result.get("count_matches_declared") if isinstance(result, dict) else None
            expected_status = (
                "downloaded" if type(retrieved) is int and type(declared) is int
                and retrieved == declared else "downloaded_count_mismatch"
            )
            if (not isinstance(day_text, str) or not isinstance(result, dict)
                    or not required_day_fields.issubset(result)
                    or result.get("date") != day_text
                    or type(declared) is not int or declared != expected_days[day_text]
                    or type(retrieved) is not int or retrieved < 0
                    or type(declared) is not int or declared < 0
                    or type(pages_count) is not int or pages_count < 1
                    or type(matches) is not bool or matches is not (retrieved == declared)
                    or type(result.get("terminal_empty_page_seen")) is not bool
                    or result.get("terminal_empty_page_seen") is not True
                    or type(result.get("resumed_from_checkpoint")) is not bool
                    or result.get("raw_pages_archived") is not True
                    or type(result.get("canonical_decisions_imported")) is not int
                    or result.get("canonical_decisions_imported") != 0
                    or type(result.get("verified_decisions")) is not int
                    or result.get("verified_decisions") != 0
                    or result.get("legal_reuse_approved") is not False
                    or result.get("status") != "raw_pages_downloaded_not_canonical_import"
                    or result.get("execution_status") != expected_status):
                raise JusticeBulkExecutionError("execution state contains a malformed day result")
        stored_days = batch_state["days"]
        all_days_present = set(stored_days) == set(expected_days)
        all_days_terminal = all(
            item.get("terminal_empty_page_seen") is True
            for item in stored_days.values()
        )
        any_count_mismatch = any(
            item.get("count_matches_declared") is False
            for item in stored_days.values()
        )
        status = batch_state["status"]
        if status == "downloaded_raw_only" and not (
            all_days_present and all_days_terminal and not any_count_mismatch
        ):
            raise JusticeBulkExecutionError("execution state claims a completed clean batch incorrectly")
        if status == "downloaded_with_reconciliation_mismatch" and not (
            all_days_present and all_days_terminal and any_count_mismatch
        ):
            raise JusticeBulkExecutionError("execution state claims a reconciliation mismatch incorrectly")
    completed_statuses = {
        "downloaded_raw_only", "downloaded_with_reconciliation_mismatch",
    }
    if state["execution_status"] != "in_progress":
        if set(state["batches"]) != set(batch_ids) or any(
            state["batches"][key]["status"] not in completed_statuses for key in batch_ids
        ):
            raise JusticeBulkExecutionError("execution state claims completion with unfinished batches")
        expected_top_status = (
            "completed_raw_download_with_reconciliation_issues"
            if any(state["batches"][key]["status"] == "downloaded_with_reconciliation_mismatch"
                   for key in batch_ids)
            else "completed_raw_download_only"
        )
        if state["execution_status"] != expected_top_status:
            raise JusticeBulkExecutionError("execution state completion status is inconsistent")
    return state


def _validate_plan(plan: Mapping[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(plan, Mapping) or plan.get("plan_version") != "1.0.0":
        raise JusticeBulkExecutionError("unsupported bulk plan")
    batches = plan.get("batches")
    if not isinstance(batches, list):
        raise JusticeBulkExecutionError("plan batches must be a list")
    if not batches:
        raise JusticeBulkExecutionError("bulk plan must contain at least one batch")
    source_id = plan.get("source_id")
    adapter_version = plan.get("adapter_version")
    target = plan.get("target_records_per_batch")
    if (not isinstance(source_id, str) or not source_id.strip()
            or not isinstance(adapter_version, str) or not adapter_version.strip()
            or type(target) is not int or target < 1):
        raise JusticeBulkExecutionError("plan source, adapter or batch target is invalid")
    if type(plan.get("batch_count")) is not int or plan["batch_count"] != len(batches):
        raise JusticeBulkExecutionError("plan batch_count does not match its batches")
    normalized: list[dict[str, Any]] = []
    batch_ids: set[str] = set()
    all_dates: set[str] = set()
    total_declared = 0
    previous_day_text: str | None = None
    for batch_index, batch in enumerate(batches, start=1):
        if not isinstance(batch, Mapping):
            raise JusticeBulkExecutionError("batch entry must be an object")
        batch_id = batch.get("batch_id")
        days = batch.get("days")
        safe_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
        if (not isinstance(batch_id, str) or not batch_id
                or batch_id[0] not in safe_chars[:62]
                or any(c not in safe_chars for c in batch_id)
                or len(batch_id) > 101 or not isinstance(days, list) or not days):
            raise JusticeBulkExecutionError("batch identity or day list is invalid")
        if batch_id in batch_ids:
            raise JusticeBulkExecutionError("duplicate batch id in plan")
        batch_ids.add(batch_id)
        if type(batch.get("batch_number")) is not int or batch["batch_number"] != batch_index:
            raise JusticeBulkExecutionError("batch number is inconsistent")
        if type(batch.get("day_count")) is not int or batch["day_count"] != len(days):
            raise JusticeBulkExecutionError("batch day_count does not match its days")
        if type(batch.get("source_declared_records")) is not int:
            raise JusticeBulkExecutionError("batch declared count must be an integer")
        if batch.get("execution_status") != "planned_not_fetched":
            raise JusticeBulkExecutionError("batch is not in planned_not_fetched state")
        clean_days = []
        batch_declared = 0
        for day in days:
            if not isinstance(day, Mapping):
                raise JusticeBulkExecutionError("day entry must be an object")
            year, month, day_text, count = (
                day.get("year"), day.get("month"), day.get("day"), day.get("declared_count")
            )
            if (type(year) is not int or type(month) is not int
                    or type(count) is not int or count < 0):
                raise JusticeBulkExecutionError("day coordinates or declared count are invalid")
            try:
                parsed_day = date.fromisoformat(day_text)
            except (TypeError, ValueError) as exc:
                raise JusticeBulkExecutionError("day must be a valid ISO date") from exc
            if parsed_day.year != year or parsed_day.month != month:
                raise JusticeBulkExecutionError("day does not match year/month")
            expected_uri = day_page_url(year, month, parsed_day.day, 0)
            if day.get("source_uri") != expected_uri:
                message = "day source URI does not match canonical page zero URI"
                raise JusticeBulkExecutionError(message)
            if day_text in all_dates:
                raise JusticeBulkExecutionError("duplicate day across bulk plan")
            if previous_day_text is not None and day_text <= previous_day_text:
                raise JusticeBulkExecutionError("bulk plan days must be in strict chronological order")
            previous_day_text = day_text
            all_dates.add(day_text)
            batch_declared += count
            clean_days.append(dict(day))
        if batch.get("source_declared_records") != batch_declared:
            raise JusticeBulkExecutionError("batch declared count does not match its days")
        if batch.get("start_date") != clean_days[0]["day"] or batch.get("end_date") != clean_days[-1]["day"]:
            raise JusticeBulkExecutionError("batch date range does not match its days")
        identity = {
            "source_id": source_id,
            "adapter_version": adapter_version,
            "target_records_per_batch": target,
            "days": clean_days,
        }
        batch_digest = _canonical_digest(identity)
        if batch.get("plan_sha256") != batch_digest or batch_id != f"justice-bulk-{batch_digest[:20]}":
            raise JusticeBulkExecutionError("batch identity digest does not match its contents")
        expected_oversized = len(clean_days) == 1 and batch_declared > target
        if batch_declared > target and not expected_oversized:
            raise JusticeBulkExecutionError("batch exceeds target without being one oversized day")
        if batch.get("oversized_single_day") is not expected_oversized:
            raise JusticeBulkExecutionError("batch oversized-day flag is inconsistent")
        total_declared += batch_declared
        normalized.append({"batch_id": batch_id, "days": clean_days})
    if type(plan.get("calendar_days")) is not int or plan["calendar_days"] != len(all_dates):
        raise JusticeBulkExecutionError("plan calendar_days does not match its batches")
    if type(plan.get("source_declared_records_total")) is not int or plan["source_declared_records_total"] != total_declared:
        raise JusticeBulkExecutionError("plan declared total does not match its batches")
    if (type(plan.get("imported_records")) is not int or plan["imported_records"] != 0
            or type(plan.get("verified_records")) is not int or plan["verified_records"] != 0):
        raise JusticeBulkExecutionError("plan must not claim imported or verified records")
    if plan.get("execution_status") != "plan_only":
        raise JusticeBulkExecutionError("plan is not in plan_only state")
    digest = _canonical_digest(plan)
    return digest, normalized


def _execute_bulk_plan_unlocked(
    plan: Mapping[str, Any],
    *,
    fetch_response: Callable[[str], JusticeHttpResponse],
    archive_root: Path,
    max_pages_per_day: int = 100_000,
    min_interval_seconds: float = 0.25,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Execute every planned day sequentially and persist state after each day.

    A batch is considered downloaded only when each day has a terminal empty
    page. Count mismatches remain visible reconciliation issues, not imports.
    """
    plan_digest, batches = _validate_plan(plan)
    batch_ids = [batch["batch_id"] for batch in batches]
    state_path = Path(archive_root) / "_control" / f"execution-{plan_digest}.json"
    expected_days_by_batch = {
        batch["batch_id"]: {
            day["day"]: day["declared_count"] for day in batch["days"]
        }
        for batch in batches
    }
    state = _load_state(
        state_path, plan_digest=plan_digest, batch_ids=batch_ids,
        expected_days_by_batch=expected_days_by_batch,
    )
    if not set(state["batches"]).issubset(set(batch_ids)):
        raise JusticeBulkExecutionError("execution state contains an unknown batch")
    
    for batch in batches:
        batch_id = batch["batch_id"]
        saved = state["batches"].setdefault(batch_id, {
            "status": "pending",
            "days": {},
        })
        if not isinstance(saved, dict) or not isinstance(saved.get("days"), dict):
            raise JusticeBulkExecutionError("batch execution state is malformed")
        expected_dates = {day["day"] for day in batch["days"]}
        if not set(saved["days"]).issubset(expected_dates):
            raise JusticeBulkExecutionError("batch state contains an unknown day")
        saved["status"] = "in_progress"
        _write_state(state_path, state)

        for day in batch["days"]:
            day_text = day["day"]
            prior = saved["days"].get(day_text)
            if isinstance(prior, dict) and prior.get("terminal_empty_page_seen") is True:
                # The downloader independently verifies the archived checkpoint
                # before this result is trusted.
                pass
            try:
                kwargs = {
                    "day": day,
                    "fetch_response": fetch_response,
                    "archive_root": Path(archive_root),
                    "batch_id": batch_id,
                    "max_pages": max_pages_per_day,
                    "min_interval_seconds": min_interval_seconds,
                }
                if sleep is not None:
                    kwargs["sleep"] = sleep
                result = download_day_pages(**kwargs)
                saved["days"][day_text] = result
                saved["days"][day_text]["execution_status"] = (
                    "downloaded" if result["count_matches_declared"]
                    else "downloaded_count_mismatch"
                )
                _write_state(state_path, state)
            except Exception as exc:
                saved["status"] = "interrupted_or_failed"
                saved["last_error_type"] = type(exc).__name__
                saved["last_error"] = str(exc)[:500]
                _write_state(state_path, state)
                raise JusticeBulkExecutionError(
                    f"batch {batch_id}, day {day_text} stopped: {type(exc).__name__}"
                ) from exc

        day_results = list(saved["days"].values())
        if len(day_results) != len(batch["days"]) or any(
            result.get("terminal_empty_page_seen") is not True for result in day_results
        ):
            saved["status"] = "incomplete"
        elif any(result.get("count_matches_declared") is not True for result in day_results):
            saved["status"] = "downloaded_with_reconciliation_mismatch"
        else:
            saved["status"] = "downloaded_raw_only"
        _write_state(state_path, state)

    statuses = [state["batches"][batch_id]["status"] for batch_id in batch_ids]
    if any(s not in {
        "downloaded_raw_only", "downloaded_with_reconciliation_mismatch"
    } for s in statuses):
        state["execution_status"] = "in_progress"
    elif any(s == "downloaded_with_reconciliation_mismatch" for s in statuses):
        state["execution_status"] = "completed_raw_download_with_reconciliation_issues"
    else:
        state["execution_status"] = "completed_raw_download_only"
    _write_state(state_path, state)
    return {
        "plan_sha256": plan_digest,
        "execution_state_file": str(state_path),
        "batch_count": len(batch_ids),
        "completed_batches": sum(s in {
            "downloaded_raw_only", "downloaded_with_reconciliation_mismatch"
        } for s in statuses),
        "batch_statuses": {
            batch_id: state["batches"][batch_id]["status"] for batch_id in batch_ids
        },
        "source_declared_records": plan.get("source_declared_records_total", 0),
        "raw_rows_downloaded": sum(
            result.get("retrieved_raw_rows", 0)
            for batch_state in state["batches"].values()
            for result in batch_state.get("days", {}).values()
        ),
        "canonical_decisions_imported": 0,
        "verified_decisions": 0,
        "legal_reuse_approved": False,
        "execution_status": state["execution_status"],
    }



def execute_bulk_plan(
    plan: Mapping[str, Any],
    *,
    fetch_response: Callable[[str], JusticeHttpResponse],
    archive_root: Path,
    max_pages_per_day: int = 100_000,
    min_interval_seconds: float = 0.25,
    sleep: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Run under an exclusive archive-wide lock to prevent concurrent writers."""
    digest, _ = _validate_plan(plan)
    control_dir = Path(archive_root) / "_control"
    with _exclusive_executor_lock(control_dir, digest):
        return _execute_bulk_plan_unlocked(
            plan, fetch_response=fetch_response, archive_root=archive_root,
            max_pages_per_day=max_pages_per_day,
            min_interval_seconds=min_interval_seconds, sleep=sleep,
        )
