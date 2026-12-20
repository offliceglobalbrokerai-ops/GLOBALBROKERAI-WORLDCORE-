"""Evidence-based timeline assembly for stored historical legal versions.

This module verifies archive bytes and orders recorded version metadata. It does not parse
source documents, reconstruct missing statutory text, or certify legal effect/completeness.
"""
from __future__ import annotations

import hashlib
from datetime import date
from typing import Any


class LegalHistoricalVersionReconstruction:
    """Build a sourced historical timeline from explicitly registered versions."""

    def __init__(self, temporal_engine: Any) -> None:
        self.engine = temporal_engine
        self.archive = temporal_engine.archive

    @staticmethod
    def _parse_date(value: str, field: str) -> date:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{field} must use canonical YYYY-MM-DD")
        return parsed

    def build_timeline(
        self, jurisdiction_id: str, act_id: str, scope_id: str = "ACT"
    ) -> dict[str, Any]:
        for value, field in ((jurisdiction_id, "jurisdiction_id"),
                             (act_id, "act_id"), (scope_id, "scope_id")):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} is required")

        versions = self.engine.list_versions(jurisdiction_id, act_id, scope_id)
        relations = [
            relation for relation in self.engine.list_amendments(jurisdiction_id, act_id)
            if relation["target_scope_id"] == scope_id
        ]
        timeline = []
        findings = []
        previous = None

        for version in versions:
            start = self._parse_date(version["effective_from"], "effective_from")
            end_value = version["effective_until"]
            end = self._parse_date(end_value, "effective_until") if end_value else None
            published = self._parse_date(version["published_on"], "published_on")
            archive_record = self.archive.get(version["archive_id"])
            if archive_record is None:
                findings.append({
                    "code": "ARCHIVE_RECORD_MISSING",
                    "version_id": version["version_id"],
                    "severity": "blocking",
                })
                continue
            if archive_record["jurisdiction_id"] != jurisdiction_id:
                findings.append({
                    "code": "ARCHIVE_JURISDICTION_MISMATCH",
                    "version_id": version["version_id"],
                    "severity": "blocking",
                })
                continue
            if archive_record["rights_status"] != "permitted":
                findings.append({
                    "code": "ARCHIVE_RIGHTS_NOT_PERMITTED",
                    "version_id": version["version_id"],
                    "severity": "blocking",
                })
                continue

            try:
                payload = self.archive.read_content(version["archive_id"])
            except (OSError, KeyError, ValueError) as exc:
                findings.append({
                    "code": "ARCHIVE_READ_OR_INTEGRITY_FAILURE",
                    "version_id": version["version_id"],
                    "error_type": type(exc).__name__,
                    "severity": "blocking",
                })
                continue
            digest = hashlib.sha256(payload).hexdigest()
            if digest != version["text_sha256"] or digest != archive_record["content_sha256"]:
                findings.append({
                    "code": "ARCHIVE_HASH_MISMATCH",
                    "version_id": version["version_id"],
                    "severity": "blocking",
                })
                continue

            if published > start:
                findings.append({
                    "code": "EFFECTIVE_BEFORE_PUBLICATION",
                    "version_id": version["version_id"],
                    "severity": "review",
                })
            if previous is not None:
                previous_end = previous["effective_until"]
                if previous_end is None:
                    findings.append({
                        "code": "OPEN_ENDED_VERSION_BEFORE_LATER_VERSION",
                        "version_id": previous["version_id"],
                        "next_version_id": version["version_id"],
                        "severity": "blocking",
                    })
                elif previous_end > start.isoformat():
                    findings.append({
                        "code": "OVERLAPPING_VERSION_INTERVALS",
                        "previous_version_id": previous["version_id"],
                        "version_id": version["version_id"],
                        "overlap_from": start.isoformat(),
                        "previous_effective_until": previous_end,
                        "severity": "blocking",
                    })
                elif previous_end < start.isoformat():
                    findings.append({
                        "code": "UNRECORDED_INTERVAL_GAP",
                        "from_date": previous_end,
                        "to_date": start.isoformat(),
                        "previous_version_id": previous["version_id"],
                        "next_version_id": version["version_id"],
                        "severity": "review",
                    })

            matching_relations = [
                relation for relation in relations
                if relation["target_version_id"] == version["version_id"]
                or (relation["effective_from"] == version["effective_from"]
                    and relation["amended_act_id"] == act_id)
            ]
            timeline.append({
                "version_id": version["version_id"],
                "scope_id": scope_id,
                "kind": version["kind"],
                "published_on": version["published_on"],
                "effective_from": version["effective_from"],
                "effective_until": version["effective_until"],
                "archive_id": version["archive_id"],
                "archive_sha256": digest,
                "archive_byte_length": len(payload),
                "amendment_act_id": version["amendment_act_id"],
                "matching_amendment_relation_ids": [
                    item["relation_id"] for item in matching_relations
                ],
                "source_integrity": "verified_against_archive_bytes",
            })
            previous = version

        for relation in relations:
            if relation["target_version_id"] and not any(
                item["version_id"] == relation["target_version_id"] for item in timeline
            ):
                findings.append({
                    "code": "AMENDMENT_TARGET_VERSION_NOT_IN_TIMELINE",
                    "relation_id": relation["relation_id"],
                    "target_version_id": relation["target_version_id"],
                    "severity": "review",
                })

        return {
            "jurisdiction_id": jurisdiction_id,
            "act_id": act_id,
            "scope_id": scope_id,
            "version_count": len(timeline),
            "amendment_relation_count": len(relations),
            "timeline": timeline,
            "finding_count": len(findings),
            "findings": findings,
            "timeline_status": "review_required" if findings else (
                "recorded_versions_consistent" if timeline else "no_versions_recorded"
            ),
            "source_bytes_integrity_verified": bool(timeline) and not any(
                item["code"] in {"ARCHIVE_RECORD_MISSING",
                                 "ARCHIVE_JURISDICTION_MISMATCH",
                                 "ARCHIVE_RIGHTS_NOT_PERMITTED",
                                 "ARCHIVE_HASH_MISMATCH",
                                 "ARCHIVE_READ_OR_INTEGRITY_FAILURE"}
                for item in findings
            ),
            "historical_text_reconstructed": False,
            "temporal_completeness_verified": False,
            "legal_effect_verified": False,
        }
