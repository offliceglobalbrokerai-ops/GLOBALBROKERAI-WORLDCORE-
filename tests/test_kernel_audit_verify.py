import hashlib
import json

import pytest

from worldcore.kernel.audit_verify import verify_audit_snapshot


def snapshot():
    audit = []
    events = []
    previous_hash = "0" * 64
    for sequence, event_id in enumerate(("evt-1", "evt-2"), start=1):
        action = "kernel.module.registered"
        payload = {"module_id": f"module-{sequence}"}
        payload_text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        occurred_at = f"2026-12-23T00:00:0{sequence}.000Z"
        body = {
            "event_id": event_id,
            "actor_id": "coordinator",
            "action": action,
            "payload": payload,
            "occurred_at": occurred_at,
            "previous_hash": previous_hash,
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
        entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        audit.append({
            "audit_seq": sequence,
            "event_id": event_id,
            "actor_id": "coordinator",
            "action": action,
            "payload": payload_text,
            "occurred_at": occurred_at,
            "previous_hash": previous_hash,
            "entry_hash": entry_hash,
        })
        events.append({
            "event_id": event_id,
            "event_name": action,
            "payload": payload_text,
            "occurred_at": occurred_at,
        })
        previous_hash = entry_hash
    return audit, events


def test_independent_verifier_accepts_valid_snapshot():
    audit, events = snapshot()
    assert verify_audit_snapshot(audit, events) == {
        "ok": True, "entries": 2, "invalid_sequence": None, "reason": None
    }


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("payload", "hash_chain_invalid"),
        ("previous_hash", "hash_chain_invalid"),
        ("entry_hash", "hash_chain_invalid"),
        ("event_payload", "event_audit_mismatch"),
        ("missing_event", "unpaired_event_or_audit_entry"),
        ("extra_event", "unpaired_event_or_audit_entry"),
        ("reorder", "audit_sequence_invalid"),
        ("truncate", "unpaired_event_or_audit_entry"),
        ("invalid_json", "invalid_audit_payload"),
    ],
)
def test_independent_verifier_rejects_tampered_or_incomplete_snapshot(mutation, reason):
    audit, events = snapshot()
    if mutation == "payload":
        audit[0]["payload"] = '{"module_id":"forged"}'
        events[0]["payload"] = '{"module_id":"forged"}'
    elif mutation == "previous_hash":
        audit[1]["previous_hash"] = "f" * 64
    elif mutation == "entry_hash":
        audit[0]["entry_hash"] = "f" * 64
    elif mutation == "event_payload":
        events[0]["payload"] = '{"module_id":"forged"}'
    elif mutation == "missing_event":
        events.pop()
    elif mutation == "extra_event":
        events.append({
            "event_id": "extra", "event_name": "extra",
            "payload": "{}", "occurred_at": "2026-12-23T00:00:03.000Z",
        })
    elif mutation == "reorder":
        audit.reverse()
    elif mutation == "truncate":
        audit.pop()
    elif mutation == "invalid_json":
        audit[0]["payload"] = "{not-json"
        events[0]["payload"] = "{not-json"

    result = verify_audit_snapshot(audit, events)
    assert result["ok"] is False
    assert result["reason"] == reason
