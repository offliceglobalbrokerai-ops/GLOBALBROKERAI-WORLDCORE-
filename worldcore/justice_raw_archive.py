"""Atomic local persistence for exact justice.cz HTTP response bodies."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Any

from worldcore.justice_http_transport import JusticeHttpResponse

_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")


class JusticeRawArchiveError(ValueError):
    """Raised when raw source bytes cannot be safely persisted."""


def _ensure_safe_archive_directory(path: Path) -> None:
    """Create one archive directory and reject a symlink or non-directory at that path."""
    try:
        path.mkdir(exist_ok=True)
        mode = path.lstat().st_mode
    except OSError as exc:
        raise JusticeRawArchiveError(f"cannot prepare archive directory: {path}") from exc
    if not stat.S_ISDIR(mode):
        raise JusticeRawArchiveError(f"archive path is not a real directory: {path}")


def _entry_exists(path: Path) -> bool:
    """Return true for any directory entry, including broken symbolic links."""
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _is_regular_file(path: Path) -> bool:
    """Return true only for a regular file, without following symbolic links."""
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except FileNotFoundError:
        return False


def _fsync_directory(path: Path) -> None:
    """Persist directory-entry changes where the platform supports directory fsync."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    descriptor = os.open(path, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_create(path: Path, content: bytes) -> None:
    """Create a file atomically without overwriting an existing archive item."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".partial-", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
            _fsync_directory(path.parent)
        except FileExistsError as exc:
            raise JusticeRawArchiveError(f"archive item already exists: {path.name}") from exc
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _existing_archive_matches(body_path: Path, manifest_path: Path, *,
                              digest: str, byte_count: int,
                              expected_manifest: dict[str, Any] | None = None) -> bool:
    """Verify an existing immutable archive pair before treating it as resumed."""
    if not _is_regular_file(body_path) or not _is_regular_file(manifest_path):
        return False
    body = body_path.read_bytes()
    if len(body) != byte_count or hashlib.sha256(body).hexdigest() != digest:
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(manifest, dict):
        return False
    if not (
        manifest.get("raw_response_sha256") == digest
        and manifest.get("raw_response_bytes") == byte_count
        and manifest.get("raw_response_file") == body_path.name
    ):
        return False
    if expected_manifest is not None:
        return all(manifest.get(key) == value for key, value in expected_manifest.items())
    return True


def persist_raw_response(
    response: JusticeHttpResponse,
    *,
    archive_root: Path,
    batch_id: str,
    item_id: str,
    record_kind: str,
) -> dict[str, Any]:
    """Persist exact response bytes and a sidecar manifest; never overwrite."""
    if not isinstance(response, JusticeHttpResponse):
        raise JusticeRawArchiveError("response must be a JusticeHttpResponse")
    for value, label in ((batch_id, "batch_id"), (item_id, "item_id"),
                         (record_kind, "record_kind")):
        if not isinstance(value, str) or not _SAFE_TOKEN.fullmatch(value):
            raise JusticeRawArchiveError(f"invalid {label}")
    if response.status_code != 200 or "json" not in response.content_type.lower():
        raise JusticeRawArchiveError("only successful JSON responses can be archived")
    if not isinstance(response.raw_body, bytes):
        raise JusticeRawArchiveError("raw response body must be bytes")

    digest = hashlib.sha256(response.raw_body).hexdigest()
    archive_root = Path(archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    batch_dir = archive_root / batch_id
    item_dir = batch_dir / record_kind
    _ensure_safe_archive_directory(batch_dir)
    _ensure_safe_archive_directory(item_dir)
    body_path = item_dir / f"{item_id}.{digest}.json"
    manifest_path = item_dir / f"{item_id}.{digest}.manifest.json"
    manifest = {
        "archive_version": "1.0",
        "batch_id": batch_id,
        "item_id": item_id,
        "record_kind": record_kind,
        "requested_uri": response.requested_uri,
        "final_uri": response.final_uri,
        "http_status": response.status_code,
        "content_type": response.content_type,
        "etag": response.etag,
        "last_modified": response.last_modified,
        "retrieved_at_utc": response.retrieved_at_utc,
        "response_headers": [list(pair) for pair in response.response_headers],
        "raw_response_bytes": len(response.raw_body),
        "raw_response_sha256": digest,
        "raw_response_file": body_path.name,
        "source_verified": False,
        "legal_reuse_approved": False,
        **source_binding,
    }
    manifest_bytes = (json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, indent=2
    ) + "\n").encode("utf-8")

    if _entry_exists(body_path) or _entry_exists(manifest_path):
        if _existing_archive_matches(
            body_path, manifest_path, digest=digest, byte_count=len(response.raw_body),
            expected_manifest=manifest,
        ):
            return {
                "raw_response_file": str(body_path),
                "manifest_file": str(manifest_path),
                "raw_response_sha256": digest,
                "raw_response_bytes": len(response.raw_body),
                "persisted": True,
                "resumed_existing": True,
            }
        raise JusticeRawArchiveError(
            f"existing archive item failed integrity verification: {item_id}"
        )

    _atomic_create(body_path, response.raw_body)
    _atomic_create(manifest_path, manifest_bytes)
    return {
        "raw_response_file": str(body_path),
        "manifest_file": str(manifest_path),
        "raw_response_sha256": digest,
        "raw_response_bytes": len(response.raw_body),
        "persisted": True,
        "resumed_existing": False,
    }


def persist_raw_detail_response(
    response: Any,
    *,
    archive_root: Path,
    batch_id: str,
    item_id: str,
    source_daily_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist raw finaldoc bytes and optionally bind them to a daily source row."""
    from worldcore.justice_detail_probe import JusticeRawDetailResponse

    if not isinstance(response, JusticeRawDetailResponse):
        raise JusticeRawArchiveError("response must be a JusticeRawDetailResponse")
    for value, label in ((batch_id, "batch_id"), (item_id, "item_id")):
        if not isinstance(value, str) or not _SAFE_TOKEN.fullmatch(value):
            raise JusticeRawArchiveError(f"invalid {label}")
    if not isinstance(response.raw_body, bytes):
        raise JusticeRawArchiveError("raw response body must be bytes")
    digest = hashlib.sha256(response.raw_body).hexdigest()
    if digest != response.raw_response_sha256:
        raise JusticeRawArchiveError("detail response digest does not match raw bytes")

    source_binding: dict[str, Any] = {
        "source_daily_record_fingerprint_sha256": None,
        "source_daily_detail_uri": None,
        "source_daily_detail_uuid": None,
        "source_daily_court_name": None,
        "source_daily_identifier_raw": None,
        "source_daily_decision_date": None,
        "source_daily_record_binding_status": "not_supplied",
    }
    if source_daily_record is not None:
        from worldcore.justice_daily_record import map_daily_record
        from worldcore.justice_ingest_batch import canonical_json_sha256
        from worldcore.justice_detail_probe import validate_finaldoc_candidate_uri
        try:
            daily = map_daily_record(source_daily_record)
            source_uri = daily.get("detail_endpoint_candidate")
            if not isinstance(source_uri, str):
                raise ValueError("daily record has no finaldoc candidate")
            validate_finaldoc_candidate_uri(source_uri)
            if response.requested_uri != source_uri or response.final_uri != source_uri:
                raise ValueError("detail response URI does not match daily source record")
            source_uuid = source_uri.rsplit("/", 1)[-1]
            if item_id != source_uuid:
                raise ValueError("detail archive item_id must equal source detail UUID")
            source_binding = {
                "source_daily_record_fingerprint_sha256": canonical_json_sha256(source_daily_record),
                "source_daily_detail_uri": source_uri,
                "source_daily_detail_uuid": source_uuid,
                "source_daily_court_name": daily.get("court_name_original"),
                "source_daily_identifier_raw": daily.get("source_identifier_raw"),
                "source_daily_decision_date": daily.get("decision_date"),
                "source_daily_record_binding_status": "uri_and_uuid_matched",
            }
        except Exception as exc:
            raise JusticeRawArchiveError("daily source record cannot be bound to detail response") from exc

    archive_root = Path(archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)
    batch_dir = archive_root / batch_id
    item_dir = batch_dir / "decision_detail"
    _ensure_safe_archive_directory(batch_dir)
    _ensure_safe_archive_directory(item_dir)
    body_path = item_dir / f"{item_id}.{digest}.body"
    manifest_path = item_dir / f"{item_id}.{digest}.manifest.json"
    manifest = {
        "archive_version": "1.0",
        "batch_id": batch_id,
        "item_id": item_id,
        "record_kind": "decision_detail",
        "requested_uri": response.requested_uri,
        "final_uri": response.final_uri,
        "http_status": response.status_code,
        "content_type": response.content_type,
        "etag": response.etag,
        "last_modified": response.last_modified,
        "retrieved_at_utc": response.retrieved_at_utc,
        "response_headers": [list(pair) for pair in response.response_headers],
        "raw_response_bytes": len(response.raw_body),
        "raw_response_sha256": digest,
        "raw_response_file": body_path.name,
        "detail_route_contract_verified": False,
        "detail_response_importable": False,
        "decision_record_promoted": False,
        "source_verified": False,
        "legal_reuse_approved": False,
    }
    manifest_bytes = (json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, indent=2
    ) + "\n").encode("utf-8")
    if _entry_exists(body_path) or _entry_exists(manifest_path):
        if _existing_archive_matches(
            body_path, manifest_path, digest=digest, byte_count=len(response.raw_body),
            expected_manifest=manifest,
        ):
            return {
                "raw_response_file": str(body_path),
                "manifest_file": str(manifest_path),
                "raw_response_sha256": digest,
                "raw_response_bytes": len(response.raw_body),
                "persisted": True,
                "resumed_existing": True,
            }
        raise JusticeRawArchiveError(
            f"existing detail archive item failed integrity verification: {item_id}"
        )
    _atomic_create(body_path, response.raw_body)
    _atomic_create(manifest_path, manifest_bytes)
    return {
        "raw_response_file": str(body_path),
        "manifest_file": str(manifest_path),
        "raw_response_sha256": digest,
        "raw_response_bytes": len(response.raw_body),
        "persisted": True,
        "resumed_existing": False,
    }
