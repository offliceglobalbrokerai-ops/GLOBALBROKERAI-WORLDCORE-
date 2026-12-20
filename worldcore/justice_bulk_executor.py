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


def _load_state(path: Path, *, plan_digest: str, batch_ids: list[str]) -> dict[str, Any]:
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
    return state


def _validate_plan(plan: Mapping[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(plan, Mapping) or plan.get("plan_version") != "1.0.0":
        raise JusticeBulkExecutionError("unsupported bulk plan")
    batches = plan.get("batches")
    if not isinstance(batches, list):
        raise JusticeBulkExecutionError("plan batches must be a list")
    if not batches:
        raise JusticeBulkExecutionError("bulk plan must contain at least one batch")
    normalized: list[dict[str, Any]] = []
    batch_ids: set[str] = set()
    all_dates: set[str] = set()
    for batch in batches:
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
        clean_days = []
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
            all_dates.add(day_text)
            clean_days.append(dict(day))
        normalized.append({"batch_id": batch_id, "days": clean_days})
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
    state = _load_state(state_path, plan_digest=plan_digest, batch_ids=batch_ids)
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
