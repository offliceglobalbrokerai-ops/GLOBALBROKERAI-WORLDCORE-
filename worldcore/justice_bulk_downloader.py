"""Restartable, page-checkpointed local downloader for Justice Open Data.

Only exact JSON page responses are archived. This module does not parse or
promote individual decisions into canonical records.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import time
import stat
from datetime import date
from pathlib import Path
from typing import Any, Callable, Mapping

from worldcore.justice_http_transport import JusticeHttpResponse
from worldcore.justice_opendata_client import day_page_url, extract_records
from worldcore.justice_raw_archive import persist_raw_response


class JusticeBulkDownloadError(RuntimeError):
    """Raised when a page sequence or its local checkpoint is unsafe."""


def _ensure_checkpoint_directory(path: Path) -> None:
    """Create checkpoint directories while refusing symlinked path components."""
    path.mkdir(parents=True, exist_ok=True)
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise JusticeBulkDownloadError("checkpoint path is not a real directory")


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    _ensure_checkpoint_directory(path.parent.parent)
    _ensure_checkpoint_directory(path.parent)
    if path.exists() or path.is_symlink():
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            mode = 0
        if not stat.S_ISREG(mode):
            raise JusticeBulkDownloadError("checkpoint target is not a regular file")
    data = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd, temp_name = tempfile.mkstemp(prefix=".checkpoint-", dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temp.unlink(missing_ok=True)


def _read_checkpoint(path: Path, *, batch_id: str, day_text: str) -> dict[str, Any]:
    if path.exists() or path.is_symlink():
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise JusticeBulkDownloadError("checkpoint target is not a regular file")
        except FileNotFoundError:
            raise JusticeBulkDownloadError("checkpoint target disappeared during inspection")
    else:
        return {
            "checkpoint_version": "1.0.0",
            "batch_id": batch_id,
            "date": day_text,
            "pages": [],
            "terminal_empty_page_seen": False,
        }
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JusticeBulkDownloadError("checkpoint is unreadable; refusing unsafe resume") from exc
    if (not isinstance(value, dict)
            or value.get("checkpoint_version") != "1.0.0"
            or value.get("batch_id") != batch_id
            or value.get("date") != day_text
            or not isinstance(value.get("pages"), list)
            or type(value.get("terminal_empty_page_seen")) is not bool):
        raise JusticeBulkDownloadError("checkpoint identity or structure mismatch")
    return value


def _verify_archived_page(
    archive_root: Path, batch_id: str, day_text: str, entry: Mapping[str, Any],
) -> None:
    page = entry.get("page_number")
    if type(page) is not int or page < 0:
        raise JusticeBulkDownloadError("checkpoint contains invalid page number")
    item_id = f"{day_text}-page-{page:06d}"
    item_dir = archive_root / batch_id / "decision_page"
    body_matches = [p for p in item_dir.glob(f"{item_id}.*.json")
                    if not p.name.endswith(".manifest.json")]
    manifest_matches = list(item_dir.glob(f"{item_id}.*.manifest.json"))
    if len(body_matches) != 1 or len(manifest_matches) != 1:
        raise JusticeBulkDownloadError(f"archived page {page} is missing or ambiguous")
    try:
        manifest = json.loads(manifest_matches[0].read_text(encoding="utf-8"))
        body = body_matches[0].read_bytes()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JusticeBulkDownloadError(f"archived page {page} cannot be read") from exc
    digest = hashlib.sha256(body).hexdigest()
    try:
        payload = json.loads(body.decode("utf-8"))
        canonical_payload = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        message = f"archived page {page} is not valid canonicalizable JSON"
        raise JusticeBulkDownloadError(message) from exc
    payload_digest = hashlib.sha256(canonical_payload).hexdigest()
    try:
        archived_records = extract_records(payload)
        expected_uri = day_page_url(
            int(day_text[:4]), int(day_text[5:7]), int(day_text[8:10]), page
        )
    except (ValueError, TypeError) as exc:
        message = f"archived page {page} has invalid date or envelope"
        raise JusticeBulkDownloadError(message) from exc
    if (digest != entry.get("raw_response_sha256")
            or digest != manifest.get("raw_response_sha256")
            or payload_digest != entry.get("payload_sha256")
            or len(archived_records) != entry.get("record_count")
            or entry.get("requested_uri") != expected_uri
            or len(body) != manifest.get("raw_response_bytes")
            or len(body) != entry.get("raw_response_bytes")
            or manifest.get("requested_uri") != entry.get("requested_uri")
            or manifest.get("final_uri") != expected_uri
            or manifest.get("http_status") != 200
            or "json" not in str(manifest.get("content_type", "")).lower()
            or manifest.get("record_kind") != "decision_page"
            or manifest.get("raw_response_file") != body_matches[0].name
            or manifest.get("batch_id") != batch_id
            or manifest.get("item_id") != item_id):
        raise JusticeBulkDownloadError(f"archived page {page} failed integrity verification")


def download_day_pages(
    day: Mapping[str, Any],
    *,
    fetch_response: Callable[[str], JusticeHttpResponse],
    archive_root: Path,
    batch_id: str,
    max_pages: int = 100_000,
    min_interval_seconds: float = 0.25,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Download one complete day, checkpointing each archived page atomically.

    Requests are deliberately sequential (concurrency=1). Resume validates all
    prior page bodies and manifests before requesting the next page.
    """
    year, month, day_text, expected = (
        day.get("year"), day.get("month"), day.get("day"), day.get("declared_count")
    )
    if type(year) is not int or type(month) is not int or type(expected) is not int or expected < 0:
        raise JusticeBulkDownloadError("day has invalid year, month or declared count")
    try:
        parsed = date.fromisoformat(day_text)
    except (TypeError, ValueError) as exc:
        raise JusticeBulkDownloadError("day must be a valid ISO date") from exc
    if parsed.year != year or parsed.month != month:
        raise JusticeBulkDownloadError("day does not match year/month")
    safe_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
    if (not isinstance(batch_id, str) or not batch_id
            or batch_id[0] not in safe_chars[:62]
            or any(c not in safe_chars for c in batch_id) or len(batch_id) > 101):
        raise JusticeBulkDownloadError("batch_id contains unsafe characters")
    if type(max_pages) is not int or max_pages < 1:
        raise JusticeBulkDownloadError("max_pages must be positive")
    if (isinstance(min_interval_seconds, bool)
            or not isinstance(min_interval_seconds, (int, float))
            or min_interval_seconds < 0):
        raise JusticeBulkDownloadError("min_interval_seconds must be non-negative")

    checkpoint_path = archive_root / batch_id / "checkpoints" / f"{day_text}.json"
    checkpoint = _read_checkpoint(checkpoint_path, batch_id=batch_id, day_text=day_text)
    pages = checkpoint["pages"]
    seen_payloads: set[str] = set()
    for index, entry in enumerate(pages):
        if (not isinstance(entry, dict) or type(entry.get("page_number")) is not int
                or entry["page_number"] != index
                or type(entry.get("record_count")) is not int
                or entry["record_count"] < 0
                or type(entry.get("raw_response_bytes")) is not int
                or entry["raw_response_bytes"] < 0):
            raise JusticeBulkDownloadError("checkpoint page sequence or record count is invalid")
        payload_sha = entry.get("payload_sha256")
        raw_sha = entry.get("raw_response_sha256")
        if (not isinstance(payload_sha, str) or len(payload_sha) != 64
                or any(c not in "0123456789abcdef" for c in payload_sha)
                or not isinstance(raw_sha, str) or len(raw_sha) != 64
                or any(c not in "0123456789abcdef" for c in raw_sha)
                or payload_sha in seen_payloads):
            message = "checkpoint contains repeated or invalid page fingerprints"
            raise JusticeBulkDownloadError(message)
        if index < len(pages) - 1 and entry["record_count"] == 0:
            raise JusticeBulkDownloadError("empty page appears before the final checkpoint page")
        _verify_archived_page(archive_root, batch_id, day_text, entry)
        seen_payloads.add(payload_sha)

    if pages and pages[-1]["record_count"] == 0 and not checkpoint["terminal_empty_page_seen"]:
        raise JusticeBulkDownloadError(
            "checkpoint has an empty final page but does not mark it terminal"
        )

    if checkpoint["terminal_empty_page_seen"]:
        if not pages or pages[-1]["record_count"] != 0:
            raise JusticeBulkDownloadError("terminal checkpoint has no empty final page")
        return _summary(day_text, expected, pages, resumed=True)

    retrieved = sum(entry["record_count"] for entry in pages)

    for page_number in range(len(pages), max_pages):
        uri = day_page_url(year, month, parsed.day, page_number)
        response = fetch_response(uri)
        if not isinstance(response, JusticeHttpResponse):
            raise JusticeBulkDownloadError("fetcher must return JusticeHttpResponse")
        if response.requested_uri != uri or response.final_uri != uri:
            raise JusticeBulkDownloadError("response URI does not exactly match requested page")
        try:
            records = extract_records(response.payload)
        except ValueError as exc:
            raise JusticeBulkDownloadError("page response shape is unknown") from exc
        if not isinstance(response.raw_body, bytes):
            raise JusticeBulkDownloadError("raw response body must be bytes")
        try:
            raw_payload = json.loads(response.raw_body.decode("utf-8"))
            raw_canonical = json.dumps(
                raw_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            payload_canonical = json.dumps(
                response.payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise JusticeBulkDownloadError("response body is not canonicalizable JSON") from exc
        if raw_canonical != payload_canonical:
            raise JusticeBulkDownloadError("decoded payload does not match exact raw response body")
        payload_sha = hashlib.sha256(payload_canonical).hexdigest()
        if payload_sha in seen_payloads:
            raise JusticeBulkDownloadError(f"repeated page payload detected at page {page_number}")
        item_id = f"{day_text}-page-{page_number:06d}"
        archived = persist_raw_response(
            response, archive_root=archive_root, batch_id=batch_id,
            item_id=item_id, record_kind="decision_page",
        )
        entry = {
            "page_number": page_number,
            "requested_uri": uri,
            "record_count": len(records),
            "payload_sha256": payload_sha,
            "raw_response_sha256": archived["raw_response_sha256"],
            "raw_response_bytes": archived["raw_response_bytes"],
        }
        _verify_archived_page(archive_root, batch_id, day_text, entry)
        pages.append(entry)
        seen_payloads.add(payload_sha)
        retrieved += len(records)
        checkpoint["pages"] = pages
        checkpoint["terminal_empty_page_seen"] = len(records) == 0
        _atomic_json(checkpoint_path, checkpoint)
        if not records:
            return _summary(day_text, expected, pages, resumed=page_number > 0)
        if page_number + 1 < max_pages and min_interval_seconds:
            sleep(float(min_interval_seconds))

    raise JusticeBulkDownloadError(
        f"page limit reached for {day_text}; terminal empty page not observed"
    )


def _summary(
    day_text: str, expected: int, pages: list[dict[str, Any]], *, resumed: bool
) -> dict[str, Any]:
    retrieved = sum(entry["record_count"] for entry in pages)
    return {
        "date": day_text,
        "pages_including_terminal_empty_page": len(pages),
        "retrieved_raw_rows": retrieved,
        "declared_count": expected,
        "count_matches_declared": retrieved == expected,
        "terminal_empty_page_seen": pages[-1]["record_count"] == 0,
        "resumed_from_checkpoint": resumed,
        "raw_pages_archived": True,
        "canonical_decisions_imported": 0,
        "verified_decisions": 0,
        "legal_reuse_approved": False,
        "status": "raw_pages_downloaded_not_canonical_import",
    }
