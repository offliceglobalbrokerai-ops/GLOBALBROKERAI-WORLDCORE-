"""Evidence-based textual change detection between reviewed legal provision snapshots.

The detector reports textual differences only. It does not interpret legal meaning,
validity, applicability, or legal effect.
"""
from __future__ import annotations

import difflib
import hashlib
from typing import Any


_REQUIRED = {
    "snapshot_id", "jurisdiction_id", "act_id", "provision_id", "text",
    "text_sha256", "effective_from", "source_archive_id", "source_sha256",
    "reviewed_by", "reviewed_at",
}


class LegalProvisionChangeDetector:
    """Compare two persisted, reviewed snapshots of the same provision."""

    def __init__(self, consolidation_engine: Any) -> None:
        self.engine = consolidation_engine
        self.archive = consolidation_engine.archive

    @staticmethod
    def _normalized(text: str) -> str:
        return " ".join(text.split())

    @staticmethod
    def _verify_snapshot(item: dict[str, Any], label: str) -> None:
        if not isinstance(item, dict) or not _REQUIRED.issubset(item):
            raise ValueError(f"{label} snapshot is incomplete")
        for field in ("snapshot_id", "jurisdiction_id", "act_id", "provision_id",
                      "source_archive_id", "reviewed_by", "reviewed_at"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"{label} snapshot has invalid {field}")
        if not isinstance(item["text"], str) or not item["text"]:
            raise ValueError(f"{label} snapshot has empty text")
        digest = hashlib.sha256(item["text"].encode("utf-8")).hexdigest()
        if digest != item["text_sha256"]:
            raise ValueError(f"{label} snapshot text hash mismatch")
        if not item["effective_from"]:
            raise ValueError(f"{label} snapshot has no effective date")

    def _load_persisted(self, supplied: dict[str, Any], label: str) -> dict[str, Any]:
        self._verify_snapshot(supplied, label)
        rows = self.engine.list_snapshots(
            supplied["jurisdiction_id"], supplied["act_id"], supplied["provision_id"]
        )
        for row in rows:
            if row["snapshot_id"] == supplied["snapshot_id"]:
                # Use the database row, never caller-modified text or provenance.
                return row
        raise LookupError(f"{label} snapshot is not stored in this consolidation engine")

    def _verify_evidence(self, snapshot: dict[str, Any], label: str) -> dict[str, Any]:
        evidence = self.archive.get(snapshot["source_archive_id"])
        if evidence is None:
            raise LookupError(f"{label} source archive record does not exist")
        if evidence["jurisdiction_id"] != snapshot["jurisdiction_id"]:
            raise ValueError(f"{label} source jurisdiction mismatch")
        if evidence["rights_status"] != "permitted":
            raise PermissionError(f"{label} source rights are not permitted")
        if evidence["content_sha256"] != snapshot["source_sha256"]:
            raise ValueError(f"{label} source archive hash metadata mismatch")
        payload = self.archive.read_content(snapshot["source_archive_id"])
        actual = hashlib.sha256(payload).hexdigest()
        if actual != snapshot["source_sha256"]:
            raise ValueError(f"{label} source content hash mismatch")
        return evidence

    def compare(
        self, before_snapshot: dict[str, Any], after_snapshot: dict[str, Any]
    ) -> dict[str, Any]:
        """Return exact character offsets and changed spans for two stored snapshots."""
        self._verify_snapshot(before_snapshot, "before")
        self._verify_snapshot(after_snapshot, "after")
        identity_fields = ("jurisdiction_id", "act_id", "provision_id")
        if any(before_snapshot[key] != after_snapshot[key] for key in identity_fields):
            raise ValueError("snapshots must identify the same jurisdiction, act and provision")
        before = self._load_persisted(before_snapshot, "before")
        after = self._load_persisted(after_snapshot, "after")
        if before["snapshot_id"] == after["snapshot_id"]:
            raise ValueError("before and after snapshots must be different")
        if after["effective_from"] <= before["effective_from"]:
            raise ValueError("after snapshot must have a later effective_from date")
        if before["effective_until"] and after["effective_from"] < before["effective_until"]:
            raise ValueError("snapshot effective intervals overlap or are out of sequence")

        before_evidence = self._verify_evidence(before, "before")
        after_evidence = self._verify_evidence(after, "after")
        old_text, new_text = before["text"], after["text"]
        matcher = difflib.SequenceMatcher(a=old_text, b=new_text, autojunk=False)
        changes = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            changes.append({
                "change_type": {"insert": "added", "delete": "removed",
                                "replace": "changed"}[tag],
                "before_start": i1,
                "before_end": i2,
                "after_start": j1,
                "after_end": j2,
                "before_text": old_text[i1:i2],
                "after_text": new_text[j1:j2],
            })

        old_normalized = self._normalized(old_text)
        new_normalized = self._normalized(new_text)
        if old_text == new_text:
            status = "identical"
        elif old_normalized == new_normalized:
            status = "whitespace_only"
        else:
            status = "text_changed"

        return {
            "comparison_id": f"{before['snapshot_id']}:{after['snapshot_id']}",
            "jurisdiction_id": before["jurisdiction_id"],
            "act_id": before["act_id"],
            "provision_id": before["provision_id"],
            "before": {
                "snapshot_id": before["snapshot_id"],
                "effective_from": before["effective_from"],
                "text_sha256": before["text_sha256"],
                "source_archive_id": before["source_archive_id"],
                "source_sha256": before_evidence["content_sha256"],
            },
            "after": {
                "snapshot_id": after["snapshot_id"],
                "effective_from": after["effective_from"],
                "text_sha256": after["text_sha256"],
                "source_archive_id": after["source_archive_id"],
                "source_sha256": after_evidence["content_sha256"],
            },
            "comparison_status": status,
            "changed": old_text != new_text,
            "whitespace_normalized_equal": old_normalized == new_normalized,
            "change_count": len(changes),
            "changes": changes,
            "diff_method": "difflib.SequenceMatcher_exact_character_offsets",
            "semantic_legal_effect_verified": False,
            "legal_validity_verified": False,
            "full_provision_completeness_verified": False,
        }
