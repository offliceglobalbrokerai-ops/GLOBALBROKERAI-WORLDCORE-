"""Independent, read-only verifier for exported WORLDCORE audit snapshots.

The verifier intentionally does not open or mutate the source database. It
checks the current kernel audit-chain encoding and event/audit pairing. A valid
result proves internal consistency only; it is not an external trust anchor.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any


_ZERO_HASH = "0" * 64


def verify_audit_snapshot(
    audit_rows: Iterable[Mapping[str, Any]],
    event_rows: Iterable[Mapping[str, Any]],
) -> dict[str, object]:
    """Verify ordered audit rows against their event-journal counterparts.

    Payload fields must be the exact JSON text stored in SQLite. Rows must be
    supplied in ascending audit_seq order; the verifier never sorts evidence
    on the caller's behalf, so reordered exports are detected.
    """
    audit = list(audit_rows)
    events = list(event_rows)
    event_by_id: dict[str, Mapping[str, Any]] = {}

    for event in events:
        event_id = event.get("event_id")
        if not isinstance(event_id, str) or not event_id or event_id in event_by_id:
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": None,
                "reason": "invalid_or_duplicate_event_id",
            }
        event_by_id[event_id] = event

    if len(audit) != len(events):
        return {
            "ok": False,
            "entries": len(audit),
            "invalid_sequence": None,
            "reason": "unpaired_event_or_audit_entry",
        }

    expected_previous = _ZERO_HASH
    previous_sequence: int | None = None
    seen_event_ids: set[str] = set()

    for row in audit:
        sequence = row.get("audit_seq")
        event_id = row.get("event_id")
        if type(sequence) is not int or (
            previous_sequence is not None and sequence <= previous_sequence
        ):
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "audit_sequence_invalid",
            }
        previous_sequence = sequence

        if not isinstance(event_id, str) or not event_id or event_id in seen_event_ids:
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "invalid_or_duplicate_audit_event_id",
            }
        seen_event_ids.add(event_id)

        event = event_by_id.get(event_id)
        if event is None:
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "event_audit_mismatch",
            }

        actor_id = row.get("actor_id")
        action = row.get("action")
        payload_text = row.get("payload")
        occurred_at = row.get("occurred_at")
        previous_hash = row.get("previous_hash")
        entry_hash = row.get("entry_hash")

        if (
            not isinstance(actor_id, str)
            or not isinstance(action, str)
            or not isinstance(payload_text, str)
            or not isinstance(occurred_at, str)
            or not isinstance(previous_hash, str)
            or not isinstance(entry_hash, str)
            or event.get("event_name") != action
            or event.get("payload") != payload_text
            or event.get("occurred_at") != occurred_at
        ):
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "event_audit_mismatch",
            }

        try:
            payload = json.loads(payload_text)
        except (TypeError, json.JSONDecodeError):
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "invalid_audit_payload",
            }

        body = {
            "event_id": event_id,
            "actor_id": actor_id,
            "action": action,
            "payload": payload,
            "occurred_at": occurred_at,
            "previous_hash": previous_hash,
        }
        canonical = json.dumps(
            body, sort_keys=True, separators=(",", ":"), default=str
        )
        calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

        if previous_hash != expected_previous or entry_hash != calculated:
            return {
                "ok": False,
                "entries": len(audit),
                "invalid_sequence": sequence,
                "reason": "hash_chain_invalid",
            }
        expected_previous = entry_hash

    if seen_event_ids != set(event_by_id):
        return {
            "ok": False,
            "entries": len(audit),
            "invalid_sequence": None,
            "reason": "unpaired_event_or_audit_entry",
        }

    return {
        "ok": True,
        "entries": len(audit),
        "invalid_sequence": None,
        "reason": None,
    }
