"""Append-only hash-chained JSONL audit log with tamper detection."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

_GENESIS = "0" * 64


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class AuditIntegrityError(RuntimeError):
    pass


class AuditLog:
    """Detects edits, deletion and reordering; anchor exported heads externally for stronger guarantees."""
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        records: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise AuditIntegrityError(f"invalid JSON at line {line_number}") from exc
                if not isinstance(item, dict):
                    raise AuditIntegrityError(f"invalid record at line {line_number}")
                records.append(item)
        return records

    def append(self, event_type: str, payload: dict[str, Any],
               timestamp: datetime | None = None) -> dict[str, Any]:
        if not event_type.strip():
            raise ValueError("event_type is required")
        instant = timestamp or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise ValueError("audit timestamp must be timezone-aware")
        with self._lock:
            records = self._records()
            previous = records[-1]["record_hash"] if records else _GENESIS
            body = {"sequence": len(records) + 1, "timestamp": instant.astimezone(timezone.utc).isoformat(),
                    "event_type": event_type, "payload": payload, "previous_hash": previous}
            record = {**body, "record_hash": hashlib.sha256(_canonical(body)).hexdigest()}
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(_canonical(record).decode("utf-8") + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            return record

    def verify(self, expected_head: str | None = None) -> str:
        with self._lock:
            previous = _GENESIS
            records = self._records()
            for index, record in enumerate(records, 1):
                claimed = record.get("record_hash")
                body = {key: value for key, value in record.items() if key != "record_hash"}
                actual = hashlib.sha256(_canonical(body)).hexdigest()
                if record.get("sequence") != index or record.get("previous_hash") != previous or claimed != actual:
                    raise AuditIntegrityError(f"audit chain verification failed at sequence {index}")
                previous = actual
            if expected_head is not None and previous != expected_head:
                raise AuditIntegrityError("audit head does not match external checkpoint")
            return previous

    def export_checkpoint(self) -> dict[str, Any]:
        with self._lock:
            records = self._records()
            head = records[-1]["record_hash"] if records else _GENESIS
            return {"sequence": len(records), "head_hash": head, "schema": "omega-audit-checkpoint-v1"}
