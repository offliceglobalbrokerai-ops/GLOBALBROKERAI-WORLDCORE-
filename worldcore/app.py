"""Local-first WORLDCORE HTTP API."""

import hmac
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit





def _market_signal_source_host(reference: str) -> str | None:
    """Extract a host from an absolute HTTP(S) reference without making a network request."""
    try:
        parsed = urlsplit(reference.strip())
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        _ = parsed.port
        return parsed.hostname.casefold().rstrip(".")
    except (ValueError, AttributeError):
        return None


def _market_signal_integrity_digest(subject: str, details: dict[str, object]) -> str:
    """Hash the submitted signal snapshot; this proves integrity, not truth."""
    snapshot = {key: value for key, value in details.items()
                if key not in {"integrity", "verification_status"}}
    canonical = json.dumps(
        {"subject": subject, "details": snapshot},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _market_signal_integrity_result(event: dict[str, object]) -> dict[str, object]:
    details = event.get("details")
    if not isinstance(details, dict):
        return {"integrity_status": "invalid_record", "algorithm": "sha256"}
    integrity = details.get("integrity")
    expected = integrity.get("sha256") if isinstance(integrity, dict) else None
    if not isinstance(expected, str):
        return {"integrity_status": "fingerprint_missing", "algorithm": "sha256"}
    actual = _market_signal_integrity_digest(str(event.get("subject", "")), details)
    return {
        "event_id": event.get("event_id"),
        "integrity_status": "intact" if hmac.compare_digest(expected, actual) else "mismatch",
        "algorithm": "sha256",
        "expected_sha256": expected,
        "calculated_sha256": actual,
        "verification_status": details.get("verification_status", "unverified"),
        "meaning": "Snapshot integrity only; this does not verify the source or truth of the signal.",
    }

def _market_signal_provenance_result(event: dict[str, object]) -> dict[str, object]:
    """Return a reproducible provenance snapshot without claiming source authenticity."""
    details = event.get("details")
    if not isinstance(details, dict):
        return {"provenance_status": "invalid_record", "verification_status": "unverified"}
    evidence = {
        "event_id": event.get("event_id"),
        "event_type": event.get("event_type"),
        "subject": event.get("subject"),
        "recorded_at": event.get("occurred_at"),
        "source_name": details.get("source_name"),
        "source_reference": details.get("source_reference"),
        "source_host": details.get("source_host"),
        "source_publisher_id": details.get("source_publisher_id"),
        "source_publisher_name": details.get("source_publisher_name"),
        "source_identity_method": details.get("source_identity_method"),
        "observed_at": details.get("observed_at"),
        "signal_type": details.get("signal_type"),
    }
    canonical = json.dumps(evidence, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    return {
        "event_id": event.get("event_id"),
        "provenance_status": "source_reference_present" if evidence["source_reference"] else "source_reference_missing",
        "evidence": evidence,
        "evidence_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "verification_status": details.get("verification_status", "unverified"),
        "meaning": "This records the submitted source trail and its fingerprint; it does not prove source authenticity, publisher ownership, publication contents, or truth.",
    }


def _analyze_market_signal_events(events: list[dict[str, object]]) -> dict[str, object]:
    """Group signals by normalized type and subject; never imply source verification."""
    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for event in events:
        details = event.get("details") or {}
        if not isinstance(details, dict) or not isinstance(details.get("signal_type"), str):
            continue
        signal_type = str(details["signal_type"]).strip().casefold()
        subject = str(event.get("subject", "")).casefold()
        normalized_subject = " ".join(
            "".join(char if char.isalnum() else " " for char in subject).split()
        )
        if not signal_type or not normalized_subject:
            continue
        groups.setdefault((signal_type, normalized_subject), []).append(event)

    analyses = []
    for (signal_type, normalized_subject), items in groups.items():
        source_names = sorted({
            str((item.get("details") or {}).get("source_name", "")).strip()
            for item in items
            if str((item.get("details") or {}).get("source_name", "")).strip()
        })
        source_hosts = sorted({
            str((item.get("details") or {}).get("source_host", "")).strip()
            for item in items
            if str((item.get("details") or {}).get("source_host", "")).strip()
        })
        source_identities = {
            ("publisher", str(details.get("source_publisher_id")).strip().casefold())
            if isinstance(details.get("source_publisher_id"), str) and details.get("source_publisher_id").strip()
            else ("host", str(details.get("source_host")).strip().casefold())
            for item in items
            for details in [item.get("details") or {}]
            if isinstance(details, dict)
            and (
                (isinstance(details.get("source_publisher_id"), str) and details.get("source_publisher_id").strip())
                or (isinstance(details.get("source_host"), str) and details.get("source_host").strip())
            )
        }
        confidence_values = []
        for item in items:
            value = (item.get("details") or {}).get("confidence")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                confidence_values.append(float(value))
        analyses.append({
            "signal_type": signal_type,
            "normalized_subject": normalized_subject,
            "event_ids": [item["event_id"] for item in items],
            "occurrences": len(items),
            "distinct_source_count": len(source_identities),
            "source_identity_count": len(source_identities),
            "source_hosts": source_hosts,
            "source_names": source_names,
            "mean_submitted_confidence": (
                round(sum(confidence_values) / len(confidence_values), 4)
                if confidence_values else None
            ),
            "triage": (
                "multi_source_candidate" if len(source_identities) > 1
                else "single_source" if len(source_identities) == 1
                else "source_identity_unresolved"
            ),
            "verification_status": "unverified",
        })
    analyses.sort(key=lambda item: (-int(item["distinct_source_count"]), -int(item["occurrences"]), str(item["normalized_subject"])))
    return {
        "groups": analyses,
        "group_count": len(analyses),
        "multi_source_candidate_count": sum(1 for item in analyses if item["triage"] == "multi_source_candidate"),
        "method": "normalized signal type and subject; explicit publisher ID takes precedence over exact HTTP(S) hostname",
        "limitations": [
            "Publisher IDs are caller-supplied labels, not externally verified identities; different hosts may share ownership.",
            "Submitted confidence values are not calibrated probabilities.",
            "All signals remain unverified until external evidence is reviewed."
        ],
    }


def _detect_market_signal_conflicts(events: list[dict[str, object]]) -> dict[str, object]:
    """Detect opposing lexical claims inside the same normalized signal group.

    This is a transparent keyword heuristic, not semantic verification.
    """
    positive = {
        "increase", "increased", "increasing", "rise", "rising", "growth",
        "higher", "up", "surge", "expand", "expanded", "positive",
        "nárůst", "zvýšení", "roste", "růst", "vyšší", "zlepšení",
    }
    negative = {
        "decrease", "decreased", "decreasing", "fall", "falling", "decline",
        "declined", "lower", "down", "drop", "dropped", "contraction", "negative",
        "pokles", "snížení", "klesá", "poklesl", "nižší", "zhoršení",
    }

    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    for event in events:
        details = event.get("details") or {}
        if not isinstance(details, dict) or details.get("signal_type") is None:
            continue
        signal_type = str(details.get("signal_type", "")).strip().casefold()
        normalized_subject = " ".join(
            "".join(ch if ch.isalnum() else " " for ch in str(event.get("subject", "")).casefold()).split()
        )
        if signal_type and normalized_subject:
            groups.setdefault((signal_type, normalized_subject), []).append(event)

    conflicts = []
    for (signal_type, normalized_subject), items in groups.items():
        claims = []
        for event in items:
            details = event.get("details") or {}
            summary = str(details.get("summary", "")) if isinstance(details, dict) else ""
            tokens = set("".join(ch if ch.isalnum() else " " for ch in summary.casefold()).split())
            pos = sorted(tokens & positive)
            neg = sorted(tokens & negative)
            polarity = "mixed" if pos and neg else "positive" if pos else "negative" if neg else "unknown"
            claims.append({
                "event_id": event.get("event_id"),
                "summary": summary,
                "polarity": polarity,
                "positive_terms": pos,
                "negative_terms": neg,
                "source_publisher_id": details.get("source_publisher_id") if isinstance(details, dict) else None,
                "source_host": details.get("source_host") if isinstance(details, dict) else None,
                "observed_at": details.get("observed_at") if isinstance(details, dict) else None,
                "verification_status": "unverified",
            })
        positive_claims = [claim for claim in claims if claim["polarity"] == "positive"]
        negative_claims = [claim for claim in claims if claim["polarity"] == "negative"]
        if positive_claims and negative_claims:
            conflicts.append({
                "signal_type": signal_type,
                "normalized_subject": normalized_subject,
                "conflict_type": "opposing_lexical_polarity",
                "conflict_score": round(min(len(positive_claims), len(negative_claims)) / max(len(positive_claims), len(negative_claims)), 4),
                "positive_claims": positive_claims,
                "negative_claims": negative_claims,
                "other_claims": [claim for claim in claims if claim["polarity"] in {"mixed", "unknown"}],
                "verification_status": "unverified",
                "explanation": "Opposing increase/decrease terms were found in summaries for the same normalized signal type and subject.",
            })
    conflicts.sort(key=lambda item: (-float(item["conflict_score"]), str(item["normalized_subject"])))
    return {
        "conflicts": conflicts,
        "conflict_count": len(conflicts),
        "method": "same normalized signal type and subject; explicit positive/negative summary keyword sets",
        "limitations": [
            "Lexical polarity is a heuristic and may miss negation, context, sarcasm, units, or domain-specific meaning.",
            "Different observation periods or geographies may explain apparently opposing reports; this version does not reconcile them.",
            "A detected conflict is a review candidate, not proof that either source is wrong; all claims remain unverified.",
        ],
    }


def _analyze_market_signal_timeline(events: list[dict[str, object]]) -> dict[str, object]:
    """Build timestamp-ordered histories without treating time change as contradiction."""
    from datetime import datetime, timezone

    groups: dict[tuple[str, str], list[dict[str, object]]] = {}
    invalid_timestamps = 0
    for event in events:
        details = event.get("details") or {}
        if not isinstance(details, dict):
            continue
        signal_type = str(details.get("signal_type", "")).strip().casefold()
        subject = " ".join(
            "".join(ch if ch.isalnum() else " " for ch in str(event.get("subject", "")).casefold()).split()
        )
        raw_time = details.get("observed_at") or event.get("occurred_at")
        if not signal_type or not subject or not isinstance(raw_time, str):
            invalid_timestamps += 1
            continue
        try:
            parsed = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
        except ValueError:
            invalid_timestamps += 1
            continue
        groups.setdefault((signal_type, subject), []).append({
            "event_id": event.get("event_id"),
            "summary": str(details.get("summary", "")),
            "observed_at": parsed.isoformat().replace("+00:00", "Z"),
            "source_host": details.get("source_host"),
            "source_publisher_id": details.get("source_publisher_id"),
            "verification_status": "unverified",
            "_sort": parsed,
        })

    timelines = []
    for (signal_type, subject), items in groups.items():
        items.sort(key=lambda item: (item["_sort"], str(item["event_id"])))
        entries = []
        previous = None
        for item in items:
            entry = {key: value for key, value in item.items() if key != "_sort"}
            if previous is None:
                entry["temporal_relation"] = "first_observation"
            elif item["_sort"] > previous:
                entry["temporal_relation"] = "later_observation"
            else:
                entry["temporal_relation"] = "same_observation_time"
            entries.append(entry)
            previous = item["_sort"]
        timelines.append({
            "signal_type": signal_type,
            "normalized_subject": subject,
            "observation_count": len(entries),
            "first_observed_at": entries[0]["observed_at"],
            "last_observed_at": entries[-1]["observed_at"],
            "history": entries,
            "interpretation": "Chronological observations only; a changed summary may reflect evolving conditions rather than a factual contradiction.",
        })
    timelines.sort(key=lambda item: (str(item["normalized_subject"]), str(item["signal_type"])))
    return {
        "timelines": timelines,
        "timeline_count": len(timelines),
        "invalid_or_missing_timestamp_count": invalid_timestamps,
        "method": "ISO-8601 observed_at, falling back to event recording time; normalized signal type and subject",
        "limitations": [
            "The engine orders observations but does not infer causality, trend direction, or whether measurements are comparable.",
            "Different units, geographies, populations, and reporting windows are not reconciled.",
            "All source claims remain unverified; temporal succession is not proof of truth or correction.",
        ],
    }


def _assess_market_signal_evidence(event: dict[str, object]) -> dict[str, object]:
    """Score evidence completeness, never factual truth."""
    from urllib.parse import urlsplit

    details = event.get("details") or {}
    if not isinstance(details, dict):
        details = {}
    reference = details.get("source_reference")
    parsed = None
    if isinstance(reference, str):
        try:
            candidate = urlsplit(reference.strip())
            if candidate.scheme.casefold() in {"http", "https"} and candidate.hostname and candidate.username is None and candidate.password is None:
                _ = candidate.port
                parsed = candidate
        except (ValueError, AttributeError):
            parsed = None

    checks = [
        {"criterion": "source_reference", "weight": 25, "passed": parsed is not None, "meaning": "Absolute HTTP(S) source reference is present."},
        {"criterion": "source_host", "weight": 15, "passed": bool(details.get("source_host")), "meaning": "A source hostname was parsed."},
        {"criterion": "publisher_identity", "weight": 15, "passed": details.get("source_identity_method") == "registered_exact_host" and bool(details.get("source_publisher_id")), "meaning": "Hostname matched an explicitly registered publisher."},
        {"criterion": "observation_time", "weight": 15, "passed": bool(details.get("observed_at")), "meaning": "An observation timestamp was supplied."},
        {"criterion": "summary_detail", "weight": 15, "passed": len(str(details.get("summary", "")).strip()) >= 80, "meaning": "Summary contains at least 80 characters of detail."},
        {"criterion": "snapshot_integrity", "weight": 15, "passed": _market_signal_integrity_result(event).get("integrity_status") == "intact", "meaning": "Stored snapshot matches its SHA-256 fingerprint."},
    ]
    score = sum(item["weight"] for item in checks if item["passed"])
    missing = [item["criterion"] for item in checks if not item["passed"]]
    return {
        "event_id": event.get("event_id"),
        "evidence_completeness_score": score,
        "score_scale": "0-100",
        "checks": checks,
        "missing_evidence": missing,
        "verification_status": "unverified",
        "assessment_type": "evidence_completeness_only",
        "explanation": "The score measures presence of selected evidence metadata and snapshot consistency. It is not a probability, source-authenticity check, or assessment of factual truth.",
    }


def _assess_market_signal_events(events: list[dict[str, object]]) -> dict[str, object]:
    assessments = [_assess_market_signal_evidence(event) for event in events]
    assessments.sort(key=lambda item: (-int(item["evidence_completeness_score"]), str(item["event_id"])))
    return {
        "assessments": assessments,
        "assessment_count": len(assessments),
        "mean_evidence_completeness_score": round(sum(int(item["evidence_completeness_score"]) for item in assessments) / len(assessments), 2) if assessments else None,
        "method": "weighted presence checks: source reference 25, parsed host 15, registry publisher 15, observation time 15, detailed summary 15, intact snapshot fingerprint 15",
        "limitations": [
            "Completeness does not establish that a source is authentic, independent, authoritative, or truthful.",
            "A registered publisher match is based on an operator-maintained exact-host registry.",
            "A SHA-256 match detects snapshot changes only when the stored reference fingerprint is trusted.",
        ],
    }


from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from worldcore.auth import AuthService
from worldcore.auth.rate_limit import AuthRateLimiter

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import OllamaProvider
from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore
from worldcore.entitlements import feature_catalogue, trusted_premium_grants
from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO
from worldcore.kernel import Kernel, ModuleState
from worldcore.pico import MetricSeries, analyze_series
from worldcore.pico.store import PicoStore
from worldcore.plugins import PluginEngine, PluginManifest
from worldcore.plugins.tenant_store import TenantPluginStore
from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.sandbox import PluginProcessSupervisor
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy
from worldcore.organizations import OrganizationStore
from worldcore.commerce_accounts import CommerceAccountStore
from worldcore.organization_access import OrganizationAccessService
from worldcore.tenant_access import TenantAccessService
from worldcore.jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry
from worldcore.jurisdiction_governance import JurisdictionRuleGovernance
from worldcore.jurisdiction_access import JurisdictionAccessControl


class TaskCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)


class AuthRegister(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=1024)


class AuthLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class AuthProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)


class CommerceAccountCreate(BaseModel):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    preferred_locale: str | None = Field(default=None, min_length=2, max_length=35)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    billing_email: str | None = Field(default=None, min_length=3, max_length=254)
    billing_name: str | None = Field(default=None, min_length=1, max_length=200)


class CommerceAccountUpdate(BaseModel):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    preferred_locale: str | None = Field(default=None, min_length=2, max_length=35)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    billing_email: str | None = Field(default=None, min_length=3, max_length=254)
    billing_name: str | None = Field(default=None, min_length=1, max_length=200)


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)

class OrganizationInvite(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")

class OrganizationRoleUpdate(BaseModel):
    role: str = Field(pattern="^(owner|admin|member|viewer)$")

class InvitationAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)

class PluginCreate(BaseModel):
    plugin_id: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(default_factory=list, max_length=50)


class PluginPermission(BaseModel):
    permission: str = Field(min_length=1, max_length=100)


class TenantPluginPackageInstall(BaseModel):
    package_base64: str = Field(min_length=1, max_length=7_000_000)
    expected_sha256: str = Field(min_length=64, max_length=64)


class PicoAnalyzeRequest(BaseModel):
    metric_id: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    values: list[float] = Field(min_length=1, max_length=10_000)


class IntelligenceCSVImport(BaseModel):
    source_id: str = Field(min_length=1, max_length=200)
    csv_text: str = Field(min_length=1, max_length=1_000_000)
    consent_confirmed: bool = False


class IntelligenceRecordCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10_000)
    attributes: dict[str, object] = Field(default_factory=dict)
    source: str = Field(default="manual", min_length=1, max_length=200)


class IntelligenceLinkCreate(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    target_id: str = Field(min_length=1, max_length=100)
    relation: str = Field(min_length=1, max_length=100)


class IntelligenceAgentCreate(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    purpose: str = Field(default="", max_length=2000)
    capabilities: list[str] = Field(default_factory=list, max_length=50)


class ApprovalCreate(BaseModel):
    action: str = Field(min_length=1, max_length=200)
    payload: dict[str, object] = Field(default_factory=dict)
    requested_by: str = Field(min_length=1, max_length=200)


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    decided_by: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=2000)


class IntelligenceEventCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=300)
    details: dict[str, object] = Field(default_factory=dict)


class PublisherRegistryCreate(BaseModel):
    publisher_id: str = Field(min_length=1, max_length=200)
    canonical_name: str = Field(min_length=1, max_length=200)
    hosts: list[str] = Field(min_length=1, max_length=50)
    evidence_note: str = Field(default="", max_length=2000)


class MarketSignalReviewCreate(BaseModel):
    decision: str = Field(pattern="^(under_review|supported|disputed|rejected)$")
    rationale: str = Field(min_length=1, max_length=5000)
    evidence_event_ids: list[str] = Field(default_factory=list, max_length=50)


class MarketSignalCreate(BaseModel):
    signal_type: str = Field(min_length=1, max_length=100)
    subject: str = Field(min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=5000)
    source_name: str = Field(min_length=1, max_length=200)
    source_publisher_id: str | None = Field(default=None, min_length=1, max_length=200)
    source_reference: str = Field(min_length=1, max_length=2000)
    observed_at: str | None = Field(default=None, max_length=80)
    geography: str | None = Field(default=None, max_length=120)
    confidence: float = Field(default=0.5, ge=0, le=1)
    entities: list[str] = Field(default_factory=list, max_length=100)
    details: dict[str, object] = Field(default_factory=dict)


class KernelModuleCreate(BaseModel):
    module_id: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=100)
    dependencies: list[str] = Field(default_factory=list, max_length=50)


class KernelCapabilityRequest(BaseModel):
    capability: str = Field(min_length=1, max_length=100)


class KernelConfigUpdate(BaseModel):
    value: object


class JurisdictionRulePayload(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    jurisdiction_code: str = Field(min_length=1, max_length=20)
    rule_type: str = Field(min_length=1, max_length=40)
    rule_id: str = Field(min_length=1, max_length=160)
    version: int = Field(ge=1)
    status: str = "unverified"
    decision: str = "manual_review_required"
    parameters: dict[str, object] = Field(default_factory=dict)
    effective_from: str | None = None
    effective_until: str | None = None
    source_reference: str | None = None
    source_publisher: str | None = None
    reviewed_at: str | None = None
    review_due_at: str | None = None
    reviewer: str | None = None
    owner: str | None = None
    notes: str | None = None


class JurisdictionReviewDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    comment: str | None = Field(default=None, max_length=2000)


class JurisdictionRoleGrant(BaseModel):
    user_id: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern="^(global_admin|reviewer|auditor)$")



def _forecast_market_signal_metrics(events: list[dict[str, object]], horizon_days: int = 7) -> dict[str, object]:
    """Forecast explicitly submitted numeric metrics with a deterministic linear baseline."""
    from datetime import datetime, timezone, timedelta
    from math import isfinite

    if not 1 <= horizon_days <= 90:
        raise ValueError("horizon_days must be between 1 and 90")
    groups: dict[tuple[str, str, str, str], list[tuple[datetime, float, str]]] = {}
    invalid = 0
    for event in events:
        details = event.get("details") or {}
        if not isinstance(details, dict):
            invalid += 1
            continue
        signal_type = str(details.get("signal_type", "")).strip().casefold()
        subject = " ".join("".join(ch if ch.isalnum() else " " for ch in str(event.get("subject", "")).casefold()).split())
        metric_details = details.get("details") if isinstance(details.get("details"), dict) else {}
        geography = str(details.get("geography") or metric_details.get("geography") or "unspecified").strip().casefold()
        unit = str(details.get("unit") or metric_details.get("unit") or "unspecified").strip()
        raw_value = details.get("metric_value", details.get("value"))
        if raw_value is None:
            raw_value = metric_details.get("metric_value", metric_details.get("value"))
        raw_time = details.get("observed_at") or event.get("occurred_at")
        if (not signal_type or not subject or isinstance(raw_value, bool)
                or not isinstance(raw_value, (int, float)) or not isfinite(float(raw_value))
                or not isinstance(raw_time, str)):
            invalid += 1
            continue
        try:
            observed = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            observed = observed.astimezone(timezone.utc)
        except ValueError:
            invalid += 1
            continue
        groups.setdefault((signal_type, subject, geography, unit), []).append((observed, float(raw_value), str(event.get("event_id", ""))))

    forecasts, insufficient = [], 0
    for (signal_type, subject, geography, unit), observations in groups.items():
        observations.sort(key=lambda item: (item[0], item[2]))
        by_time: dict[datetime, list[float]] = {}
        for observed, value, _event_id in observations:
            by_time.setdefault(observed, []).append(value)
        points = [(when, sum(values) / len(values)) for when, values in sorted(by_time.items())]
        if len(points) < 3:
            insufficient += 1
            forecasts.append({
                "signal_type": signal_type, "subject": subject, "geography": geography, "unit": unit,
                "observation_count": len(points), "forecast_status": "insufficient_data",
                "forecast_value": None, "trend": "undetermined", "required_distinct_observations": 3,
            })
            continue
        origin = points[0][0]
        xs = [(when - origin).total_seconds() / 86400.0 for when, _ in points]
        ys = [value for _, value in points]
        mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
        denominator = sum((x - mean_x) ** 2 for x in xs)
        if denominator <= 0:
            insufficient += 1
            continue
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denominator
        intercept = mean_y - slope * mean_x
        last_time = points[-1][0]
        target_x = (last_time + timedelta(days=horizon_days) - origin).total_seconds() / 86400.0
        forecast_value = intercept + slope * target_x
        mae = sum(abs(y - (intercept + slope * x)) for x, y in zip(xs, ys)) / len(xs)
        span_days = max(xs) - min(xs)
        reliability = "better_supported" if len(points) >= 10 and span_days >= 30 else "moderate" if len(points) >= 6 and span_days >= 14 else "low"
        forecasts.append({
            "signal_type": signal_type, "subject": subject, "geography": geography, "unit": unit,
            "observation_count": len(points),
            "first_observed_at": points[0][0].isoformat().replace("+00:00", "Z"),
            "last_observed_at": last_time.isoformat().replace("+00:00", "Z"),
            "horizon_days": horizon_days,
            "forecast_for": (last_time + timedelta(days=horizon_days)).isoformat().replace("+00:00", "Z"),
            "forecast_value": round(forecast_value, 6), "slope_per_day": round(slope, 6),
            "trend": "rising" if slope > 1e-9 else "falling" if slope < -1e-9 else "flat",
            "in_sample_mean_absolute_error": round(mae, 6),
            "forecast_reliability_label": reliability, "forecast_status": "baseline_estimate",
            "verification_status": "unverified", "method": "ordinary_least_squares_linear_trend",
        })
    forecasts.sort(key=lambda item: (str(item["subject"]), str(item["signal_type"]), str(item["geography"])))
    return {
        "forecasts": forecasts, "forecast_count": len(forecasts),
        "insufficient_data_count": insufficient, "invalid_observation_count": invalid,
        "horizon_days": horizon_days,
        "method": "Deterministic linear regression over explicitly submitted numeric metric_value/value observations.",
        "limitations": [
            "Forecasts estimate the submitted metric only; they do not predict truth, causality, business success, or an entire market.",
            "At least three distinct observation timestamps are required; sparse or irregular observations can make estimates unstable.",
            "Reliability labels describe sample size and time coverage, not calibrated probabilities or guaranteed accuracy.",
            "Metrics are never combined across different signal types, subjects, geographies, or units.",
            "No external data, paid API, machine-learning model, or automatic business action is used.",
        ],
    }



def _detect_market_signal_anomalies(
    events: list[dict[str, object]], minimum_history: int = 5, threshold: float = 3.5
) -> dict[str, object]:
    """Detect robust numeric outliers against prior observations in the same metric series."""
    from datetime import datetime, timezone
    from math import isfinite

    if not 3 <= minimum_history <= 50:
        raise ValueError("minimum_history must be between 3 and 50")
    if not 1.0 <= threshold <= 10.0:
        raise ValueError("threshold must be between 1 and 10")

    groups: dict[tuple[str, str, str, str], list[tuple[datetime, float, str]]] = {}
    invalid = 0
    for event in events:
        details = event.get("details") or {}
        if not isinstance(details, dict):
            invalid += 1
            continue
        nested = details.get("details") if isinstance(details.get("details"), dict) else {}
        signal_type = str(details.get("signal_type", "")).strip().casefold()
        subject = " ".join("".join(ch if ch.isalnum() else " " for ch in str(event.get("subject", "")).casefold()).split())
        geography = str(details.get("geography") or nested.get("geography") or "unspecified").strip().casefold()
        unit = str(details.get("unit") or nested.get("unit") or "unspecified").strip()
        raw_value = details.get("metric_value", details.get("value"))
        if raw_value is None:
            raw_value = nested.get("metric_value", nested.get("value"))
        raw_time = details.get("observed_at") or event.get("occurred_at")
        if (not signal_type or not subject or isinstance(raw_value, bool)
                or not isinstance(raw_value, (int, float)) or not isfinite(float(raw_value))
                or not isinstance(raw_time, str)):
            invalid += 1
            continue
        try:
            observed = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            observed = observed.astimezone(timezone.utc)
        except ValueError:
            invalid += 1
            continue
        groups.setdefault((signal_type, subject, geography, unit), []).append(
            (observed, float(raw_value), str(event.get("event_id", "")))
        )

    candidates = []
    insufficient_series = 0
    for (signal_type, subject, geography, unit), observations in groups.items():
        observations.sort(key=lambda item: (item[0], item[2]))
        by_time: dict[datetime, list[float]] = {}
        for observed, value, _event_id in observations:
            by_time.setdefault(observed, []).append(value)
        points = [(when, sum(values) / len(values)) for when, values in sorted(by_time.items())]
        if len(points) <= minimum_history:
            insufficient_series += 1
            continue
        for index in range(minimum_history, len(points)):
            history = [value for _, value in points[max(0, index - 20):index]]
            ordered = sorted(history)
            middle = len(ordered) // 2
            median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
            deviations = sorted(abs(value - median) for value in history)
            mad_middle = len(deviations) // 2
            mad = deviations[mad_middle] if len(deviations) % 2 else (deviations[mad_middle - 1] + deviations[mad_middle]) / 2
            value = points[index][1]
            deviation = value - median
            if mad > 0:
                robust_z = 0.67448975 * deviation / mad
                is_anomaly = abs(robust_z) >= threshold
                score = round(abs(robust_z), 4)
                method_note = "median_absolute_deviation"
            else:
                robust_z = None
                is_anomaly = deviation != 0
                score = None
                method_note = "zero_mad_deviation_check"
            if is_anomaly:
                candidates.append({
                    "event_id": next((event_id for when, _v, event_id in observations if when == points[index][0]), None),
                    "signal_type": signal_type, "subject": subject,
                    "geography": geography, "unit": unit,
                    "observed_at": points[index][0].isoformat().replace("+00:00", "Z"),
                    "observed_value": value, "historical_median": round(median, 6),
                    "historical_mad": round(mad, 6), "robust_z_score": score,
                    "direction": "above_baseline" if deviation > 0 else "below_baseline",
                    "baseline_observation_count": len(history),
                    "detection_method": method_note,
                    "anomaly_status": "review_candidate",
                    "verification_status": "unverified",
                })
    candidates.sort(key=lambda item: (str(item["observed_at"]), str(item["subject"]), str(item["signal_type"])))
    return {
        "anomalies": candidates,
        "anomaly_count": len(candidates),
        "insufficient_history_series_count": insufficient_series,
        "invalid_observation_count": invalid,
        "minimum_history": minimum_history,
        "robust_z_threshold": threshold,
        "method": "Rolling historical median and median absolute deviation; each observation is compared only with earlier observations in the same metric series.",
        "limitations": [
            "An anomaly is an unusual submitted value, not proof of an error, fraud, risk, or opportunity.",
            "At least the configured number of earlier distinct timestamps is required; repeated reports at one timestamp are averaged.",
            "When historical MAD is zero, any non-identical later value is flagged for review because a standardized score is undefined.",
            "The detector does not reconcile source reliability, seasonality, causal context, units, or changes in measurement methodology.",
            "All results remain unverified and require human review; no automatic business action is taken.",
        ],
    }




def _match_market_signals_to_records(
    events: list[dict[str, object]],
    records: list[dict[str, object]],
    per_signal_limit: int = 5,
) -> dict[str, object]:
    """Suggest explainable signal-to-record associations without creating graph edges."""
    import re

    if not 1 <= per_signal_limit <= 20:
        raise ValueError("per_signal_limit must be between 1 and 20")

    def tokens(value: object) -> set[str]:
        return {
            token for token in re.findall(r"[\w-]+", str(value).casefold(), flags=re.UNICODE)
            if len(token) > 1
        }

    def normalized(value: object) -> str:
        return " ".join(sorted(tokens(value)))

    associations: list[dict[str, object]] = []
    unmatched = 0
    for event in events:
        if event.get("event_type") != "market.signal":
            continue
        details = event.get("details")
        if not isinstance(details, dict):
            details = {}
        raw_entities = details.get("entities", [])
        entities = raw_entities if isinstance(raw_entities, list) else []
        entity_phrases = [
            str(item).strip() for item in entities
            if isinstance(item, str) and item.strip()
        ]
        subject = str(event.get("subject", "")).strip()
        query_phrases = [("subject", subject)] + [("entity", item) for item in entity_phrases]
        ranked: dict[str, dict[str, object]] = {}

        for record in records:
            attributes = record.get("attributes")
            if not isinstance(attributes, dict):
                attributes = {}
            tag_values = attributes.get("tags", [])
            if isinstance(tag_values, str):
                tag_values = [tag_values]
            if not isinstance(tag_values, list):
                tag_values = []
            record_fields = {
                "name": str(record.get("name", "")),
                "description": str(record.get("description", "")),
                "tags": " ".join(str(item) for item in tag_values),
                "kind": str(record.get("kind", "")),
            }
            field_tokens = {key: tokens(value) for key, value in record_fields.items()}
            all_record_tokens = set().union(*field_tokens.values())
            best_score = 0.0
            best_basis = ""
            matched_terms: set[str] = set()
            matched_fields: set[str] = set()

            for basis, phrase in query_phrases:
                phrase_tokens = tokens(phrase)
                if not phrase_tokens:
                    continue
                overlap = phrase_tokens & all_record_tokens
                if not overlap:
                    continue
                exact_name = normalized(phrase) == normalized(record_fields["name"])
                if len(phrase_tokens) == 1 and not exact_name:
                    continue
                coverage = len(overlap) / len(phrase_tokens)
                precision = len(overlap) / max(len(all_record_tokens), 1)
                score = 1.0 if exact_name else (0.8 * coverage + 0.2 * precision)
                if basis == "entity" and normalized(phrase) in normalized(record_fields["name"]):
                    score = max(score, 0.9)
                if score > best_score:
                    best_score = score
                    best_basis = basis
                    matched_terms = overlap
                    matched_fields = {
                        field for field, values in field_tokens.items() if values & overlap
                    }

            if best_score < 0.55:
                continue
            record_id = str(record.get("record_id", ""))
            if not record_id:
                continue
            ranked[record_id] = {
                "record_id": record_id,
                "record_name": str(record.get("name", "")),
                "record_kind": str(record.get("kind", "")),
                "score": round(best_score, 4),
                "matched_terms": sorted(matched_terms),
                "matched_fields": sorted(matched_fields),
                "match_basis": best_basis,
                "association_status": "candidate_only",
            }

        candidates = sorted(
            ranked.values(),
            key=lambda item: (
                -float(item["score"]),
                str(item["record_name"]).casefold(),
                str(item["record_id"]),
            ),
        )[:per_signal_limit]
        if not candidates:
            unmatched += 1
        associations.append({
            "event_id": event.get("event_id"),
            "subject": subject,
            "verification_status": details.get("verification_status", "unverified"),
            "record_candidates": candidates,
        })

    return {
        "association_count": sum(len(item["record_candidates"]) for item in associations),
        "signals_with_candidates": sum(1 for item in associations if item["record_candidates"]),
        "signals_without_candidates": unmatched,
        "associations": associations,
        "method": "Token overlap across signal subject/entities and local record name/description/tags; exact normalized name/entity matches receive a deterministic boost.",
        "limitations": [
            "These are discovery candidates, not verified relationships or knowledge-graph edges.",
            "A candidate must be reviewed before a durable relationship is created.",
            "No records are created, modified, linked, or contacted by this analysis.",
        ],
    }



def _build_opportunity_evidence_bundles(
    events: list[dict[str, object]],
    records: list[dict[str, object]],
    brief: dict[str, object],
    per_opportunity_limit: int = 20,
) -> dict[str, object]:
    """Assemble read-only, explainable market evidence candidates for opportunities."""
    if not 1 <= per_opportunity_limit <= 100:
        raise ValueError("per_opportunity_limit must be between 1 and 100")

    opportunities = [
        record for record in records
        if str(record.get("kind", "")).casefold() == "opportunity"
        and isinstance(record.get("record_id"), str)
    ]
    associations = _match_market_signals_to_records(events, records, per_signal_limit=20)
    signals_by_id = {
        str(event.get("event_id")): event
        for event in events
        if event.get("event_type") == "market.signal" and event.get("event_id")
    }
    components = brief.get("components", {})
    evidence_component = components.get("evidence_assessment", {}) if isinstance(components, dict) else {}
    assessments = {
        str(item.get("event_id")): item
        for item in evidence_component.get("assessments", [])
        if item.get("event_id")
    }
    anomaly_component = components.get("anomalies", {}) if isinstance(components, dict) else {}
    anomaly_ids = {
        str(item.get("event_id"))
        for item in anomaly_component.get("anomalies", [])
        if item.get("event_id")
    }
    conflict_component = components.get("conflicts", {}) if isinstance(components, dict) else {}
    conflict_ids = {
        str(claim.get("event_id"))
        for conflict in conflict_component.get("conflicts", [])
        for claim in conflict.get("positive_claims", []) + conflict.get("negative_claims", [])
        if claim.get("event_id")
    }

    signals_by_opportunity: dict[str, list[dict[str, object]]] = {}
    for association in associations["associations"]:
        event_id = str(association.get("event_id", ""))
        event = signals_by_id.get(event_id)
        if event is None:
            continue
        for candidate in association.get("record_candidates", []):
            if candidate.get("record_kind") != "opportunity":
                continue
            opportunity_id = str(candidate.get("record_id", ""))
            details = event.get("details")
            details = details if isinstance(details, dict) else {}
            assessment = assessments.get(event_id, {})
            flags = []
            if event_id in anomaly_ids:
                flags.append("numeric_anomaly")
            if event_id in conflict_ids:
                flags.append("opposing_claim")
            signals_by_opportunity.setdefault(opportunity_id, []).append({
                "event_id": event_id,
                "subject": event.get("subject"),
                "signal_type": details.get("signal_type"),
                "score": candidate.get("score"),
                "matched_terms": candidate.get("matched_terms", []),
                "matched_fields": candidate.get("matched_fields", []),
                "match_basis": candidate.get("match_basis"),
                "association_status": "candidate_only",
                "verification_status": details.get("verification_status", "unverified"),
                "source_provenance": _market_signal_provenance_result(event),
                "evidence_completeness_score": assessment.get("evidence_completeness_score"),
                "missing_evidence": assessment.get("missing_evidence", []),
                "review_flags": flags,
            })

    bundles = []
    for opportunity in opportunities:
        opportunity_id = str(opportunity["record_id"])
        related = sorted(
            signals_by_opportunity.get(opportunity_id, []),
            key=lambda item: (-float(item.get("score") or 0), str(item.get("event_id", ""))),
        )[:per_opportunity_limit]
        bundles.append({
            "opportunity": {
                "record_id": opportunity_id,
                "name": opportunity.get("name"),
                "kind": opportunity.get("kind"),
            },
            "signal_count": len(related),
            "signals": related,
            "evidence_status": "candidate_evidence" if related else "no_matching_signals",
            "verification_status": "unverified",
            "relationship_policy": "Discovery candidates only; no Knowledge Graph edges are created.",
        })
    bundles.sort(key=lambda item: (str(item["opportunity"].get("name", "")).casefold(),
                                  str(item["opportunity"]["record_id"])))
    return {
        "engine": "opportunity_evidence_bundle_v1",
        "scope": "provided_event_and_record_set",
        "opportunity_count": len(bundles),
        "opportunities_with_signals": sum(1 for item in bundles if item["signal_count"]),
        "bundles": bundles,
        "limitations": [
            "Signal-to-opportunity matches are deterministic text candidates, not verified relevance.",
            "Source provenance records submitted metadata and a fingerprint; it does not prove source authenticity or truth.",
            "Evidence completeness and review flags are triage aids, not certifications or financial forecasts.",
            "No graph links, outreach, offers, approvals, or transactions are created.",
        ],
    }

def _build_market_intelligence_brief(
    events: list[dict[str, object]],
    horizon_days: int = 7,
    minimum_history: int = 5,
    anomaly_threshold: float = 3.5,
    records: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Combine market-signal analyses and explainable record-discovery candidates."""
    signals = [event for event in events if event.get("event_type") == "market.signal"]
    analysis = _analyze_market_signal_events(signals)
    conflicts = _detect_market_signal_conflicts(signals)
    timelines = _analyze_market_signal_timeline(signals)
    forecasts = _forecast_market_signal_metrics(signals, horizon_days)
    anomalies = _detect_market_signal_anomalies(signals, minimum_history, anomaly_threshold)
    evidence = _assess_market_signal_events(signals)
    record_associations = _match_market_signals_to_records(signals, records or [])

    queue: list[dict[str, object]] = []
    for anomaly in anomalies["anomalies"]:
        queue.append({
            "review_type": "numeric_anomaly",
            "priority": "high",
            "event_ids": [anomaly.get("event_id")] if anomaly.get("event_id") else [],
            "subject": anomaly.get("subject"),
            "reason": "A numeric observation differs materially from its preceding local history.",
            "evidence": {
                "observed_value": anomaly.get("observed_value"),
                "historical_median": anomaly.get("historical_median"),
                "robust_z_score": anomaly.get("robust_z_score"),
                "direction": anomaly.get("direction"),
            },
            "status": "review_candidate",
            "verification_status": "unverified",
        })
    for conflict in conflicts["conflicts"]:
        ids = sorted({
            str(claim.get("event_id"))
            for claim in conflict.get("positive_claims", []) + conflict.get("negative_claims", [])
            if claim.get("event_id")
        })
        queue.append({
            "review_type": "opposing_claims",
            "priority": "high",
            "event_ids": ids,
            "subject": conflict.get("normalized_subject"),
            "reason": "Opposing lexical claims were found for the same normalized signal group.",
            "evidence": {
                "signal_type": conflict.get("signal_type"),
                "conflict_score": conflict.get("conflict_score"),
            },
            "status": "review_candidate",
            "verification_status": "unverified",
        })
    for item in evidence["assessments"]:
        if int(item["evidence_completeness_score"]) < 50:
            queue.append({
                "review_type": "incomplete_evidence",
                "priority": "normal",
                "event_ids": [item.get("event_id")] if item.get("event_id") else [],
                "subject": next((str(event.get("subject", "")) for event in signals if event.get("event_id") == item.get("event_id")), ""),
                "reason": "Fewer than half of the weighted evidence-completeness checks passed.",
                "evidence": {
                    "evidence_completeness_score": item["evidence_completeness_score"],
                    "missing_evidence": item["missing_evidence"],
                },
                "status": "metadata_follow_up",
                "verification_status": "unverified",
            })
    priority_order = {"high": 0, "normal": 1}
    queue.sort(key=lambda item: (
        priority_order.get(str(item["priority"]), 2),
        str(item["review_type"]),
        str(item["subject"]),
        ",".join(item["event_ids"]),
    ))
    return {
        "engine": "global_market_intelligence_brief_v1",
        "scope": "provided_event_set",
        "signal_count": len(signals),
        "summary": {
            "signal_group_count": analysis["group_count"],
            "timeline_count": timelines["timeline_count"],
            "forecast_count": forecasts["forecast_count"],
            "anomaly_count": anomalies["anomaly_count"],
            "conflict_count": conflicts["conflict_count"],
            "evidence_assessment_count": evidence["assessment_count"],
            "record_association_count": record_associations["association_count"],
            "signals_with_record_candidates": record_associations["signals_with_candidates"],
            "review_queue_count": len(queue),
            "high_priority_review_count": sum(1 for item in queue if item["priority"] == "high"),
        },
        "review_queue": queue,
        "components": {
            "source_analysis": analysis,
            "timelines": timelines,
            "forecasts": forecasts,
            "anomalies": anomalies,
            "conflicts": conflicts,
            "evidence_assessment": evidence,
            "record_associations": record_associations,
        },
        "interpretation": "This brief combines deterministic heuristics to help a human prioritize review. It does not certify truth, establish causality, or authorize a transaction.",
        "limitations": [
            "All market claims remain unverified unless independently reviewed and supported.",
            "Anomalies, lexical conflicts, forecasts, and evidence scores are triage signals, not factual conclusions.",
            "The review queue does not read or replace append-only human review decisions.",
            "No external source is fetched and no automated outreach, approval, or transaction is performed.",
        ],
    }


def create_app(
    database_path: str | Path = "data/worldcore.db",
    ai_orchestrator: AIOrchestrator | None = None,
) -> FastAPI:
    """Create an API instance with local SQLite and explicit AI provider routing."""
    application = FastAPI(
        title="GLOBALBROKERAI WORLDCORE",
        version="0.4.0",
        description="Local-first modular intelligence platform",
    )
    admin_token = os.environ.get("WORLDCORE_API_TOKEN", "").strip()
    read_token = os.environ.get("WORLDCORE_READ_TOKEN", "").strip()
    application.state.api_auth_enabled = bool(admin_token or read_token)

    @application.middleware("http")
    async def enforce_api_token(request: Request, call_next):
        if (admin_token or read_token) and request.url.path != "/health" and request.url.path != "/organizations" and not request.url.path.startswith(("/auth/", "/organizations/", "/commerce/", "/jurisdiction/")):
            supplied = request.headers.get("authorization", "")
            admin_match = bool(admin_token) and hmac.compare_digest(
                supplied, f"Bearer {admin_token}"
            )
            read_match = bool(read_token) and hmac.compare_digest(
                supplied, f"Bearer {read_token}"
            )
            if not admin_match and not read_match:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Valid bearer token required"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            if read_match and request.method not in {"GET", "HEAD", "OPTIONS"}:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Read-only token cannot modify resources"},
                )
        return await call_next(request)
    orchestrator = ai_orchestrator or AIOrchestrator()
    if ai_orchestrator is None:
        orchestrator.register_provider(OllamaProvider())
    application.state.auth_service = AuthService(str(database_path))
    application.state.jurisdiction_access = JurisdictionAccessControl(
        database_path, application.state.auth_service.store
    )
    application.state.jurisdiction_access.seed_from_environment(
        admins=os.environ.get("WORLDCORE_JURISDICTION_ADMINS", ""),
        reviewers=os.environ.get("WORLDCORE_JURISDICTION_REVIEWERS", ""),
    )
    application.state.organization_store = OrganizationStore(database_path)
    application.state.commerce_account_store = CommerceAccountStore(database_path)
    application.state.organization_access = OrganizationAccessService(database_path, application.state.organization_store)
    application.state.tenant_access = TenantAccessService(application.state.organization_access)
    application.state.auth_rate_limiter = AuthRateLimiter(limit=10, window_seconds=60)
    application.state.task_store = TaskStore(database_path)
    application.state.pico_store = PicoStore(database_path)
    application.state.intelligence_store = IntelligenceStore(database_path)
    application.state.intelligence_io = IntelligenceIO(database_path)
    application.state.ai_orchestrator = orchestrator
    kernel = Kernel(database_path)
    runtime_module_id = "worldcore.ai-runtime"
    runtime_capability = "ai.execute"
    if kernel.registry.get(runtime_module_id) is None:
        kernel.register_module(runtime_module_id, "1.0.0")
    runtime_entry = kernel.registry.get(runtime_module_id)
    if runtime_entry is not None and runtime_entry.state is not ModuleState.ENABLED:
        kernel.enable_module(runtime_module_id)
    if runtime_capability not in kernel.list_capabilities(runtime_module_id).get(runtime_module_id, []):
        kernel.grant_capability(runtime_module_id, runtime_capability)
    application.state.ai_runtime_module_id = runtime_module_id
    application.state.ai_runtime_capability = runtime_capability
    application.state.kernel = kernel
    application.state.jurisdiction_rule_registry = JurisdictionRuleRegistry(database_path)
    application.state.jurisdiction_rule_governance = JurisdictionRuleGovernance(database_path)
    application.state.module_registry = kernel.registry
    application.state.capability_policy = kernel.policy
    application.state.event_bus = kernel.events
    plugin_engine = PluginEngine(kernel.registry, kernel.policy)
    for saved_manifest in kernel.store.list_plugin_manifests():
        plugin_engine.restore_manifest(
            PluginManifest(
                plugin_id=str(saved_manifest["plugin_id"]),
                version=str(saved_manifest["version"]),
                description=str(saved_manifest["description"]),
                permissions=tuple(saved_manifest["permissions"]),
            )
        )
    application.state.plugin_engine = plugin_engine
    application.state.tenant_plugin_store = TenantPluginStore(database_path)
    application.state.tenant_plugin_packages = TenantPluginPackageManager(database_path, application.state.tenant_plugin_store)
    application.state.plugin_process_supervisor = PluginProcessSupervisor.from_environment()
    application.state.tenant_plugin_runtime_policy = TenantPluginRuntimePolicy(
        application.state.tenant_plugin_store,
        application.state.tenant_plugin_packages,
        application.state.plugin_process_supervisor,
    )

    @application.get("/entitlements", tags=["system"])
    def get_entitlements() -> dict[str, object]:
        """Expose the permanent Free Core and optional Premium feature catalogue."""
        return feature_catalogue(trusted_premium_grants())

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Return process health without contacting external services."""
        return {"status": "ok", "service": "worldcore"}

    @application.get("/kernel/health", tags=["kernel"])
    def kernel_health() -> dict[str, object]:
        return kernel.health.report()

    @application.get("/kernel/config", tags=["kernel"])
    def list_kernel_config() -> dict[str, object]:
        return {"settings": kernel.config.list()}

    @application.get("/kernel/config/{key}", tags=["kernel"])
    def get_kernel_config(key: str) -> dict[str, object]:
        try:
            setting = kernel.config.get(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if setting is None:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return setting

    @application.put("/kernel/config/{key}", tags=["kernel"])
    def set_kernel_config(key: str, payload: KernelConfigUpdate) -> dict[str, object]:
        try:
            return kernel.config.set(key, payload.value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/kernel/config/{key}", tags=["kernel"])
    def delete_kernel_config(key: str) -> dict[str, object]:
        try:
            deleted = kernel.config.delete(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return {"key": key, "deleted": True}

    @application.get("/kernel/status", tags=["kernel"])
    def kernel_status() -> dict[str, object]:
        modules = [
            item for item in kernel.list_modules()
            if item.module_id != application.state.ai_runtime_module_id
        ]
        return {
            "status": "ready",
            "modules_total": len(modules),
            "modules_enabled": sum(item.state is ModuleState.ENABLED for item in modules),
            "capability_grants": sum(
                len(values) for module_id, values in kernel.list_capabilities().items()
                if module_id != application.state.ai_runtime_module_id
            ),
            "event_subscribers": kernel.events.subscriber_count(),
            "persistence": "sqlite",
            "execution": "metadata-only",
        }

    @application.get("/kernel/modules", tags=["kernel"])
    def list_kernel_modules() -> dict[str, list[dict[str, object]]]:
        return {
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                }
                for item in kernel.list_modules()
                if item.module_id != application.state.ai_runtime_module_id
            ]
        }

    @application.post("/kernel/modules", status_code=201, tags=["kernel"])
    def register_kernel_module(payload: KernelModuleCreate) -> dict[str, object]:
        try:
            item = kernel.register_module(
                payload.module_id, payload.version, tuple(payload.dependencies)
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "module_id": item.module_id,
            "version": item.version,
            "state": item.state.value,
            "dependencies": list(item.dependencies),
        }

    @application.post("/kernel/modules/{module_id}/enable", tags=["kernel"])
    def enable_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.enable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.post("/kernel/modules/{module_id}/disable", tags=["kernel"])
    def disable_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.disable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.get("/kernel/audit", tags=["kernel"])
    def list_kernel_audit(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"entries": kernel.list_audit(limit)}

    @application.get("/kernel/audit/integrity", tags=["kernel"])
    def kernel_audit_integrity() -> dict[str, object]:
        return kernel.audit_integrity()

    @application.get("/kernel/events", tags=["kernel"])
    def list_kernel_events(
        limit: int = Query(default=100, ge=1, le=500)
    ) -> dict[str, object]:
        return {"events": kernel.list_events(limit)}

    @application.delete("/kernel/modules/{module_id}", tags=["kernel"])
    def unregister_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.unregister_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "unregistered": True}

    @application.get("/kernel/capabilities", tags=["kernel"])
    def list_kernel_capabilities(module_id: str | None = None) -> dict[str, object]:
        grants = kernel.list_capabilities(module_id)
        internal_id = application.state.ai_runtime_module_id
        if module_id == internal_id:
            return {"grants": {}}
        grants.pop(internal_id, None)
        return {"grants": grants}

    @application.post("/kernel/modules/{module_id}/capabilities/grant", tags=["kernel"])
    def grant_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest
    ) -> dict[str, object]:
        try:
            changed = kernel.grant_capability(module_id, payload.capability)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"module_id": module_id, "capability": payload.capability, "granted": True, "changed": changed}

    @application.post("/kernel/modules/{module_id}/capabilities/revoke", tags=["kernel"])
    def revoke_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest
    ) -> dict[str, object]:
        try:
            changed = kernel.revoke_capability(module_id, payload.capability)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"module_id": module_id, "capability": payload.capability, "revoked": changed}


    @application.get("/organizations/{organization_id}/plugins", tags=["tenant-plugins"])
    def list_tenant_plugins(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"plugins": application.state.tenant_plugin_store.list_plugins(ctx.organization_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins", status_code=201, tags=["tenant-plugins"])
    def register_tenant_plugin(organization_id: str, payload: PluginCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.register(ctx.organization_id, payload.plugin_id, payload.version, payload.description, payload.permissions, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/permissions/grant", tags=["tenant-plugins"])
    def grant_tenant_plugin_permission(organization_id: str, plugin_id: str, payload: PluginPermission, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.grant(ctx.organization_id, plugin_id, payload.permission, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/permissions/revoke", tags=["tenant-plugins"])
    def revoke_tenant_plugin_permission(organization_id: str, plugin_id: str, payload: PluginPermission, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.revoke(ctx.organization_id, plugin_id, payload.permission, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/plugins/{plugin_id}", tags=["tenant-plugins"])
    def delete_tenant_plugin(organization_id: str, plugin_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            deleted = application.state.tenant_plugin_store.delete(ctx.organization_id, plugin_id, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"plugin_id": plugin_id, "deleted": deleted}


    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/packages", status_code=201, tags=["tenant-plugins"])
    def install_tenant_plugin_package(organization_id: str, plugin_id: str, payload: TenantPluginPackageInstall, request: Request):
        import base64
        import binascii
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            package_bytes = base64.b64decode(payload.package_base64, validate=True)
            result = application.state.tenant_plugin_packages.install(ctx.organization_id, plugin_id, package_bytes, payload.expected_sha256, str(user["user_id"]))
            return result
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/{plugin_id}/packages", tags=["tenant-plugins"])
    def list_tenant_plugin_packages(organization_id: str, plugin_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"packages": application.state.tenant_plugin_packages.list_versions(ctx.organization_id, plugin_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/plugins/{plugin_id}/packages/{version}", tags=["tenant-plugins"])
    def uninstall_tenant_plugin_package(organization_id: str, plugin_id: str, version: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return {"plugin_id": plugin_id, "version": version, "uninstalled": application.state.tenant_plugin_packages.uninstall(ctx.organization_id, plugin_id, version, str(user["user_id"]))}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/{plugin_id}/packages/{version}/health", tags=["tenant-plugins"])
    def tenant_plugin_package_health(organization_id: str, plugin_id: str, version: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return application.state.tenant_plugin_packages.health(ctx.organization_id, plugin_id, version)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/audit", tags=["tenant-plugins"])
    def list_tenant_plugin_audit(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return {"events": application.state.tenant_plugin_store.list_audit(ctx.organization_id, limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/plugins", tags=["plugins"])
    def list_plugins() -> dict[str, list[dict[str, object]]]:
        return {"plugins": application.state.plugin_engine.list_plugins()}

    @application.post("/plugins", status_code=201, tags=["plugins"])
    def register_plugin(payload: PluginCreate) -> dict[str, object]:
        try:
            manifest = PluginManifest(
                plugin_id=payload.plugin_id,
                version=payload.version,
                description=payload.description,
                permissions=tuple(payload.permissions),
            )
            application.state.plugin_engine.register(manifest)
            kernel.store.save_plugin_manifest(
                manifest.plugin_id, manifest.version, manifest.description, manifest.permissions
            )
            registered = kernel.registry.get(manifest.plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return application.state.plugin_engine.get(payload.plugin_id)

    @application.delete("/plugins/{plugin_id}", tags=["plugins"])
    def unregister_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.unregister(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        kernel.store.delete_plugin_manifest(plugin_id)
        kernel.store.delete_module(plugin_id)
        kernel.record_event("kernel.plugin.unregistered", {"plugin_id": plugin_id})
        return {"plugin_id": plugin_id, "unregistered": True}

    @application.post("/plugins/{plugin_id}/enable", tags=["plugins"])
    def enable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.enable(plugin_id)
            registered = kernel.registry.get(plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/disable", tags=["plugins"])
    def disable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.disable(plugin_id)
            registered = kernel.registry.get(plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/grant", tags=["plugins"])
    def grant_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.grant_permission(plugin_id, payload.permission)
            kernel.store.save_grant(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/revoke", tags=["plugins"])
    def revoke_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.revoke_permission(plugin_id, payload.permission)
            kernel.store.delete_grant(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/pico/analyze", tags=["pico"])
    def analyze_metric(payload: PicoAnalyzeRequest) -> dict[str, object]:
        try:
            result = analyze_series(
                MetricSeries(
                    metric_id=payload.metric_id,
                    source=payload.source,
                    values=tuple(payload.values),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stored = application.state.pico_store.record_series(
            MetricSeries(
                metric_id=payload.metric_id,
                source=payload.source,
                values=tuple(payload.values),
            )
        )
        return {**result.to_dict(), "persisted_observations": stored}

    @application.get("/pico/metrics", tags=["pico"])
    def list_pico_metrics() -> dict[str, object]:
        return {"metrics": application.state.pico_store.list_metrics()}

    @application.get("/pico/metrics/{metric_id}", tags=["pico"])
    def list_metric_observations(
        metric_id: str, limit: int = Query(default=100, ge=1, le=10_000)
    ) -> dict[str, object]:
        observations = application.state.pico_store.list_observations(metric_id, limit)
        return {"metric_id": metric_id, "observations": observations}

    @application.get("/pico/metrics/{metric_id}/summary", tags=["pico"])
    def summarize_stored_metric(metric_id: str) -> dict[str, object]:
        observations = application.state.pico_store.list_observations(metric_id, 10_000)
        if not observations:
            raise HTTPException(status_code=404, detail="Metric has no stored observations")
        try:
            result = analyze_series(
                MetricSeries(
                    metric_id=metric_id,
                    source=str(observations[-1]["source"]),
                    values=tuple(float(item["value"]) for item in observations),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {**result.to_dict(), "observation_count": len(observations)}

    @application.delete("/pico/metrics/{metric_id}", tags=["pico"])
    def delete_metric_observations(metric_id: str) -> dict[str, object]:
        try:
            deleted = application.state.pico_store.delete_metric(metric_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "deleted_observations": deleted}

    @application.post("/organizations/{organization_id}/pico/analyze", tags=["tenant-pico"])
    def analyze_tenant_metric(organization_id: str, payload: PicoAnalyzeRequest, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            series = MetricSeries(metric_id=payload.metric_id, source=payload.source, values=tuple(payload.values))
            result = analyze_series(series)
            stored = application.state.pico_store.record_series(series, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {**result.to_dict(), "persisted_observations": stored, "organization_id": organization_id}

    @application.get("/organizations/{organization_id}/pico/metrics", tags=["tenant-pico"])
    def list_tenant_pico_metrics(organization_id: str, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"metrics": application.state.pico_store.list_metrics(tenant_id=context.organization_id)}

    @application.get("/organizations/{organization_id}/pico/metrics/{metric_id}", tags=["tenant-pico"])
    def list_tenant_pico_observations(organization_id: str, metric_id: str, request: Request, limit: int = Query(default=100, ge=1, le=10000)) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            observations = application.state.pico_store.list_observations(metric_id, limit, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "observations": observations}

    @application.delete("/organizations/{organization_id}/pico/metrics/{metric_id}", tags=["tenant-pico"])
    def delete_tenant_pico_metric(organization_id: str, metric_id: str, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            deleted = application.state.pico_store.delete_metric(metric_id, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "deleted_observations": deleted}

    @application.get("/ai/providers", tags=["ai"])
    def list_ai_providers() -> dict[str, list[str]]:
        return {"providers": list(application.state.ai_orchestrator.available_providers())}

    @application.post("/tasks", status_code=201, tags=["tasks"])
    def create_task(payload: TaskCreate) -> dict[str, object]:
        """Persist a queued task; execution is a separate explicit operation."""
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model
        )

    @application.post("/tasks/{task_id}/run", tags=["tasks"])
    def run_task(task_id: str) -> dict[str, object]:
        """Run one queued task through the shared worker implementation."""
        store = application.state.task_store
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "queued":
            raise HTTPException(status_code=409, detail="Task is not queued")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        kernel.record_event("ai.task.execution_requested", {"task_id": task_id, "provider": task["provider"], "model": task["model"]})
        worker = TaskWorker(store, application.state.ai_orchestrator)
        completed = worker.run_task(task_id)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(
                status_code=502, detail=f"AI task failed: {completed['error']}"
            )
        return completed

    @application.get("/tasks", tags=["tasks"])
    def list_tasks(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        return {"tasks": application.state.task_store.list_tasks(limit=limit)}

    @application.get("/tasks/{task_id}", tags=["tasks"])
    def get_task(task_id: str) -> dict[str, object]:
        task = application.state.task_store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task


    @application.post("/organizations/{organization_id}/tasks", status_code=201, tags=["tenant-tasks"])
    def create_tenant_task(organization_id: str, payload: TaskCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model,
            tenant_id=context.organization_id,
        )

    @application.get("/organizations/{organization_id}/tasks", tags=["tenant-tasks"])
    def list_tenant_tasks(organization_id: str, request: Request, limit: int = Query(default=50, ge=1, le=200)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"tasks": application.state.task_store.list_tasks(limit=limit, tenant_id=context.organization_id)}

    @application.get("/organizations/{organization_id}/tasks/{task_id}", tags=["tenant-tasks"])
    def get_tenant_task(organization_id: str, task_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        task = application.state.task_store.get_task(task_id, tenant_id=context.organization_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task

    @application.post("/organizations/{organization_id}/tasks/{task_id}/run", tags=["tenant-tasks"])
    def run_tenant_task(organization_id: str, task_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        store = application.state.task_store
        task = store.get_task(task_id, tenant_id=context.organization_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "queued":
            raise HTTPException(status_code=409, detail="Task is not queued")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        kernel.record_event("ai.tenant_task.execution_requested", {"task_id": task_id, "organization_id": organization_id})
        completed = TaskWorker(store, application.state.ai_orchestrator).run_task(task_id)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(status_code=502, detail=f"AI task failed: {completed['error']}")
        return completed

    @application.post("/organizations/{organization_id}/intelligence/records", status_code=201, tags=["tenant-intelligence"])
    def create_tenant_intelligence_record(organization_id: str, payload: IntelligenceRecordCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.create_tenant_record(tenant_id=context.organization_id, **payload.model_dump())
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/records", tags=["tenant-intelligence"])
    def list_tenant_intelligence_records(organization_id: str, request: Request, kind: str | None = None, q: str = "", limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"records": application.state.intelligence_store.list_tenant_records(context.organization_id, kind=kind, query=q, limit=limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/records/{record_id}", tags=["tenant-intelligence"])
    def get_tenant_intelligence_record(organization_id: str, record_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        record = application.state.intelligence_store.get_tenant_record(context.organization_id, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Record not found")
        return record

    @application.post("/organizations/{organization_id}/intelligence/graph/links", status_code=201, tags=["tenant-intelligence"])
    def create_tenant_intelligence_link(organization_id: str, payload: IntelligenceLinkCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.link_tenant_records(context.organization_id, **payload.model_dump())
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/graph/links", tags=["tenant-intelligence"])
    def list_tenant_intelligence_links(organization_id: str, request: Request, record_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"links": application.state.intelligence_store.list_tenant_links(context.organization_id, record_id, limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


    # Organization-scoped Intelligence endpoints. All access resolves the account
    # session and organization role before reading or mutating tenant-owned data.
    @application.get("/organizations/{organization_id}/intelligence/discover", tags=["tenant-intelligence"])
    def discover_tenant_intelligence(organization_id: str, request: Request, q: str = Query(min_length=1, max_length=300), kind: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"results": application.state.intelligence_store.discover_tenant(ctx.organization_id, q, kind, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/match/{record_id}", tags=["tenant-intelligence"])
    def match_tenant_intelligence(organization_id: str, record_id: str, request: Request, limit: int = Query(default=20, ge=1, le=100)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"matches": application.state.intelligence_store.match_tenant(ctx.organization_id, record_id, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/opportunities/{record_id}/recommendations", tags=["tenant-intelligence"])
    def recommend_tenant_opportunity_parties(organization_id: str, record_id: str, request: Request, limit: int = Query(default=20, ge=1, le=100)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return application.state.intelligence_store.recommend_tenant_opportunity_parties(ctx.organization_id, record_id, limit)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents", status_code=201, tags=["tenant-intelligence"])
    def register_tenant_intelligence_agent(organization_id: str, payload: IntelligenceAgentCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.register_tenant_agent(ctx.organization_id, **payload.model_dump())
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/agents", tags=["tenant-intelligence"])
    def list_tenant_intelligence_agents(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"agents": application.state.intelligence_store.list_tenant_agents(ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents/{agent_id}/enable", tags=["tenant-intelligence"])
    def enable_tenant_intelligence_agent(organization_id: str, agent_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.set_tenant_agent_enabled(ctx.organization_id, agent_id, True)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents/{agent_id}/disable", tags=["tenant-intelligence"])
    def disable_tenant_intelligence_agent(organization_id: str, agent_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.set_tenant_agent_enabled(ctx.organization_id, agent_id, False)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/approvals", status_code=201, tags=["tenant-intelligence"])
    def request_tenant_intelligence_approval(organization_id: str, payload: ApprovalCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.request_tenant_approval(ctx.organization_id, payload.action, payload.payload, str(user["user_id"]))
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/approvals", tags=["tenant-intelligence"])
    def list_tenant_intelligence_approvals(organization_id: str, request: Request, status: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        if status not in {None, "pending", "approved", "rejected"}: raise HTTPException(status_code=422, detail="Invalid approval status")
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"approvals": application.state.intelligence_store.list_tenant_approvals(ctx.organization_id, status, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/approvals/{approval_id}/decision", tags=["tenant-intelligence"])
    def decide_tenant_intelligence_approval(organization_id: str, approval_id: str, payload: ApprovalDecision, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.decide_tenant_approval(ctx.organization_id, approval_id, payload.decision, str(user["user_id"]), payload.note)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/signals", status_code=201, tags=["tenant-intelligence"])
    def record_tenant_market_signal(organization_id: str, payload: MarketSignalCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            details = {
                "signal_type": payload.signal_type,
                "summary": payload.summary,
                "source_name": payload.source_name,
                "source_publisher_id": (
                    payload.source_publisher_id.strip().casefold()
                    if payload.source_publisher_id and payload.source_publisher_id.strip()
                    else None
                ),
                "source_reference": payload.source_reference,
                "observed_at": payload.observed_at,
                "geography": payload.geography,
                "confidence": payload.confidence,
                "entities": payload.entities,
                "details": payload.details,
                "verification_status": "unverified",
            }
            details["source_host"] = _market_signal_source_host(payload.source_reference)
            registered_publisher = application.state.intelligence_store.resolve_publisher_host(details["source_host"])
            if registered_publisher:
                details["source_publisher_id"] = registered_publisher["publisher_id"]
                details["source_publisher_name"] = registered_publisher["canonical_name"]
                details["source_identity_method"] = "registered_exact_host"
            else:
                details["source_identity_method"] = "caller_supplied_id" if details["source_publisher_id"] else "exact_host_fallback"
            details["integrity"] = {"algorithm": "sha256", "sha256": _market_signal_integrity_digest(payload.subject, details)}
            return application.state.intelligence_store.record_tenant_event(
                ctx.organization_id, "market.signal", payload.subject, details
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/brief", tags=["tenant-intelligence"])
    def build_tenant_market_intelligence_brief(
        organization_id: str, request: Request,
        limit: int = Query(default=500, ge=1, le=500),
        horizon_days: int = Query(default=7, ge=1, le=90),
        minimum_history: int = Query(default=5, ge=3, le=50),
        anomaly_threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            events = application.state.intelligence_store.list_tenant_events(
                ctx.organization_id, limit
            )
            records = application.state.intelligence_store.list_tenant_records(ctx.organization_id, limit=500)
            return _build_market_intelligence_brief(
                events, horizon_days, minimum_history, anomaly_threshold, records
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/opportunities/evidence-bundles", tags=["tenant-intelligence"])
    def build_tenant_opportunity_evidence_bundles(
        organization_id: str, request: Request,
        limit: int = Query(default=500, ge=1, le=500),
        per_opportunity_limit: int = Query(default=20, ge=1, le=100),
        horizon_days: int = Query(default=7, ge=1, le=90),
        minimum_history: int = Query(default=5, ge=3, le=50),
        anomaly_threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            events = application.state.intelligence_store.list_tenant_events(
                ctx.organization_id, limit
            )
            records = application.state.intelligence_store.list_tenant_records(
                ctx.organization_id, limit=500
            )
            brief = _build_market_intelligence_brief(
                events, horizon_days, minimum_history, anomaly_threshold, records
            )
            return _build_opportunity_evidence_bundles(
                events, records, brief, per_opportunity_limit
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/analysis", tags=["tenant-intelligence"])
    def analyze_tenant_market_signals(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _analyze_market_signal_events(signals)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/signals/{event_id}/reviews", status_code=201, tags=["tenant-intelligence"])
    def create_tenant_market_signal_review(organization_id: str, event_id: str, payload: MarketSignalReviewCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.record_signal_review(
                event_id, payload.decision, payload.rationale,
                payload.evidence_event_ids, str(user["user_id"]), ctx.organization_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/{event_id}/reviews", tags=["tenant-intelligence"])
    def list_tenant_market_signal_reviews(organization_id: str, event_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            event = application.state.intelligence_store.get_tenant_event(ctx.organization_id, event_id)
            if event is None or event["event_type"] != "market.signal":
                raise HTTPException(status_code=404, detail="Market signal not found")
            return {"reviews": application.state.intelligence_store.list_signal_reviews(event_id, ctx.organization_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/verification-assessment", tags=["tenant-intelligence"])
    def assess_tenant_market_signal_evidence(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _assess_market_signal_events(signals)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/timeline", tags=["tenant-intelligence"])
    def analyze_tenant_market_signal_timeline(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _analyze_market_signal_timeline(signals)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/anomalies", tags=["tenant-intelligence"])
    def detect_tenant_market_signal_anomalies(
        organization_id: str, request: Request,
        limit: int = Query(default=500, ge=1, le=500),
        minimum_history: int = Query(default=5, ge=3, le=50),
        threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _detect_market_signal_anomalies(signals, minimum_history, threshold)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/forecast", tags=["tenant-intelligence"])
    def forecast_tenant_market_signals(
        organization_id: str, request: Request,
        limit: int = Query(default=500, ge=1, le=500),
        horizon_days: int = Query(default=7, ge=1, le=90),
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _forecast_market_signal_metrics(signals, horizon_days)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/conflicts", tags=["tenant-intelligence"])
    def detect_tenant_market_signal_conflicts(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            signals = [event for event in events if event["event_type"] == "market.signal"]
            return _detect_market_signal_conflicts(signals)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/{event_id}/integrity", tags=["tenant-intelligence"])
    def inspect_tenant_market_signal_integrity(organization_id: str, event_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            event = application.state.intelligence_store.get_tenant_event(ctx.organization_id, event_id)
            if event is None or event["event_type"] != "market.signal":
                raise HTTPException(status_code=404, detail="Market signal not found")
            return _market_signal_integrity_result(event)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals/{event_id}/provenance", tags=["tenant-intelligence"])
    def inspect_tenant_market_signal_provenance(organization_id: str, event_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            event = application.state.intelligence_store.get_tenant_event(ctx.organization_id, event_id)
            if event is None or event["event_type"] != "market.signal":
                raise HTTPException(status_code=404, detail="Market signal not found")
            return _market_signal_provenance_result(event)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/signals", tags=["tenant-intelligence"])
    def list_tenant_market_signals(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            events = application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)
            return {"signals": [event for event in events if event["event_type"] == "market.signal"]}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/events", status_code=201, tags=["tenant-intelligence"])
    def record_tenant_intelligence_event(organization_id: str, payload: IntelligenceEventCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.record_tenant_event(ctx.organization_id, payload.event_type, payload.subject, payload.details)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/events", tags=["tenant-intelligence"])
    def list_tenant_intelligence_events(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"events": application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/import/csv", status_code=201, tags=["tenant-intelligence"])
    def import_tenant_intelligence_csv(organization_id: str, payload: IntelligenceCSVImport, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_io.import_csv(application.state.intelligence_store, **payload.model_dump(), tenant_id=ctx.organization_id)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/sources", tags=["tenant-intelligence"])
    def list_tenant_intelligence_sources(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"sources": application.state.intelligence_io.list_sources(ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/imports", tags=["tenant-intelligence"])
    def list_tenant_intelligence_imports(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"imports": application.state.intelligence_io.list_imports(limit, ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/export.csv", tags=["tenant-intelligence"])
    def export_tenant_intelligence_csv(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            records = application.state.intelligence_store.list_tenant_records(ctx.organization_id, limit=limit)
            content = application.state.intelligence_io.export_csv(records)
            return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=worldcore-intelligence.csv"})
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/intelligence/records", status_code=201, tags=["intelligence-data"])
    def create_intelligence_record(payload: IntelligenceRecordCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.create_record(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/records", tags=["intelligence-data"])
    def list_intelligence_records(kind: str | None = None, q: str = "", limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        try:
            return {"records": application.state.intelligence_store.list_records(kind=kind, query=q, limit=limit)}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/records/{record_id}", tags=["intelligence-data"])
    def get_intelligence_record(record_id: str) -> dict[str, object]:
        item = application.state.intelligence_store.get_record(record_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Record not found")
        return item

    @application.post("/intelligence/graph/links", status_code=201, tags=["knowledge-graph"])
    def create_intelligence_link(payload: IntelligenceLinkCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.link_records(**payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/graph/links", tags=["knowledge-graph"])
    def list_intelligence_links(record_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"links": application.state.intelligence_store.list_links(record_id, limit)}

    @application.get("/intelligence/discover", tags=["discovery"])
    def discover_intelligence(q: str = Query(min_length=1, max_length=300), kind: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"results": application.state.intelligence_store.discover(q, kind, limit)}

    @application.get("/intelligence/match/{record_id}", tags=["matching"])
    def match_intelligence_record(record_id: str, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, object]:
        try:
            return {"matches": application.state.intelligence_store.match(record_id, limit)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/intelligence/opportunities/{record_id}/recommendations", tags=["opportunity-intelligence"])
    def recommend_opportunity_parties(record_id: str, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, object]:
        try:
            return application.state.intelligence_store.recommend_opportunity_parties(record_id, limit)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/opportunities/{record_id}/network", tags=["opportunity-intelligence"])
    def analyze_opportunity_network(record_id: str, limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        try:
            return application.state.intelligence_store.analyze_opportunity_network(record_id, limit)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/opportunities/scores", tags=["opportunity-intelligence"])
    def score_opportunities(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        try:
            return {"opportunities": application.state.intelligence_store.score_opportunities(limit)}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/intelligence/agents", status_code=201, tags=["agents"])
    def register_intelligence_agent(payload: IntelligenceAgentCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.register_agent(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/agents", tags=["agents"])
    def list_intelligence_agents() -> dict[str, object]:
        return {"agents": application.state.intelligence_store.list_agents()}

    @application.post("/intelligence/agents/{agent_id}/enable", tags=["agents"])
    def enable_intelligence_agent(agent_id: str) -> dict[str, object]:
        try:
            return application.state.intelligence_store.set_agent_enabled(agent_id, True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/intelligence/agents/{agent_id}/disable", tags=["agents"])
    def disable_intelligence_agent(agent_id: str) -> dict[str, object]:
        try:
            return application.state.intelligence_store.set_agent_enabled(agent_id, False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/intelligence/approvals", status_code=201, tags=["approvals"])
    def request_intelligence_approval(payload: ApprovalCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.request_approval(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/approvals", tags=["approvals"])
    def list_intelligence_approvals(status: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        if status not in {None, "pending", "approved", "rejected"}:
            raise HTTPException(status_code=422, detail="Invalid approval status")
        return {"approvals": application.state.intelligence_store.list_approvals(status, limit)}

    @application.post("/intelligence/approvals/{approval_id}/decision", tags=["approvals"])
    def decide_intelligence_approval(approval_id: str, payload: ApprovalDecision) -> dict[str, object]:
        try:
            return application.state.intelligence_store.decide_approval(approval_id, **payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/intelligence/publishers", status_code=201, tags=["market-intelligence"])
    def register_market_publisher(payload: PublisherRegistryCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.register_publisher(
                payload.publisher_id, payload.canonical_name, payload.hosts, payload.evidence_note
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/intelligence/publishers", tags=["market-intelligence"])
    def list_market_publishers(limit: int = Query(default=200, ge=1, le=500)) -> dict[str, object]:
        return {"publishers": application.state.intelligence_store.list_publishers(limit)}

    @application.post("/intelligence/signals", status_code=201, tags=["market-intelligence"])
    def record_market_signal(payload: MarketSignalCreate) -> dict[str, object]:
        details = {
            "signal_type": payload.signal_type,
            "summary": payload.summary,
            "source_name": payload.source_name,
            "source_publisher_id": (
                payload.source_publisher_id.strip().casefold()
                if payload.source_publisher_id and payload.source_publisher_id.strip()
                else None
            ),
            "source_reference": payload.source_reference,
            "observed_at": payload.observed_at,
            "geography": payload.geography,
            "confidence": payload.confidence,
            "entities": payload.entities,
            "details": payload.details,
            "verification_status": "unverified",
        }
        details["source_host"] = _market_signal_source_host(payload.source_reference)
        registered_publisher = application.state.intelligence_store.resolve_publisher_host(details["source_host"])
        if registered_publisher:
            details["source_publisher_id"] = registered_publisher["publisher_id"]
            details["source_publisher_name"] = registered_publisher["canonical_name"]
            details["source_identity_method"] = "registered_exact_host"
        else:
            details["source_identity_method"] = "caller_supplied_id" if details["source_publisher_id"] else "exact_host_fallback"
        details["integrity"] = {"algorithm": "sha256", "sha256": _market_signal_integrity_digest(payload.subject, details)}
        try:
            return application.state.intelligence_store.record_event(
                "market.signal", payload.subject, details
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/signals/brief", tags=["market-intelligence"])
    def build_global_market_intelligence_brief(
        limit: int = Query(default=500, ge=1, le=500),
        horizon_days: int = Query(default=7, ge=1, le=90),
        minimum_history: int = Query(default=5, ge=3, le=50),
        anomaly_threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        records = application.state.intelligence_store.list_records(limit=500)
        return _build_market_intelligence_brief(
            events, horizon_days, minimum_history, anomaly_threshold, records
        )

    @application.get("/intelligence/opportunities/evidence-bundles", tags=["opportunity-intelligence"])
    def build_opportunity_evidence_bundles(
        limit: int = Query(default=500, ge=1, le=500),
        per_opportunity_limit: int = Query(default=20, ge=1, le=100),
        horizon_days: int = Query(default=7, ge=1, le=90),
        minimum_history: int = Query(default=5, ge=3, le=50),
        anomaly_threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        records = application.state.intelligence_store.list_records(limit=500)
        brief = _build_market_intelligence_brief(
            events, horizon_days, minimum_history, anomaly_threshold, records
        )
        return _build_opportunity_evidence_bundles(
            events, records, brief, per_opportunity_limit
        )

    @application.get("/intelligence/signals/analysis", tags=["market-intelligence"])
    def analyze_market_signals(limit: int = Query(default=500, ge=1, le=500)) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _analyze_market_signal_events(signals)

    @application.post("/intelligence/signals/{event_id}/reviews", status_code=201, tags=["market-intelligence"])
    def create_market_signal_review(event_id: str, payload: MarketSignalReviewCreate, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            return application.state.intelligence_store.record_signal_review(
                event_id, payload.decision, payload.rationale,
                payload.evidence_event_ids, str(user["user_id"]),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/intelligence/signals/{event_id}/reviews", tags=["market-intelligence"])
    def list_market_signal_reviews(event_id: str, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        event = application.state.intelligence_store.get_event(event_id)
        if event is None or event["event_type"] != "market.signal":
            raise HTTPException(status_code=404, detail="Market signal not found")
        return {"reviews": application.state.intelligence_store.list_signal_reviews(event_id)}

    @application.get("/intelligence/signals/verification-assessment", tags=["market-intelligence"])
    def assess_market_signal_evidence(limit: int = Query(default=500, ge=1, le=500)) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _assess_market_signal_events(signals)

    @application.get("/intelligence/signals/timeline", tags=["market-intelligence"])
    def analyze_market_signal_timeline(limit: int = Query(default=500, ge=1, le=500)) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _analyze_market_signal_timeline(signals)

    @application.get("/intelligence/signals/anomalies", tags=["market-intelligence"])
    def detect_market_signal_anomalies(
        limit: int = Query(default=500, ge=1, le=500),
        minimum_history: int = Query(default=5, ge=3, le=50),
        threshold: float = Query(default=3.5, ge=1.0, le=10.0),
    ) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _detect_market_signal_anomalies(signals, minimum_history, threshold)

    @application.get("/intelligence/signals/forecast", tags=["market-intelligence"])
    def forecast_market_signals(
        limit: int = Query(default=500, ge=1, le=500),
        horizon_days: int = Query(default=7, ge=1, le=90),
    ) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _forecast_market_signal_metrics(signals, horizon_days)

    @application.get("/intelligence/signals/conflicts", tags=["market-intelligence"])
    def detect_market_signal_conflicts(limit: int = Query(default=500, ge=1, le=500)) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        signals = [event for event in events if event["event_type"] == "market.signal"]
        return _detect_market_signal_conflicts(signals)

    @application.get("/intelligence/signals/{event_id}/integrity", tags=["market-intelligence"])
    def inspect_market_signal_integrity(event_id: str) -> dict[str, object]:
        event = application.state.intelligence_store.get_event(event_id)
        if event is None or event["event_type"] != "market.signal":
            raise HTTPException(status_code=404, detail="Market signal not found")
        return _market_signal_integrity_result(event)

    @application.get("/intelligence/signals/{event_id}/provenance", tags=["market-intelligence"])
    def inspect_market_signal_provenance(event_id: str) -> dict[str, object]:
        event = application.state.intelligence_store.get_event(event_id)
        if event is None or event["event_type"] != "market.signal":
            raise HTTPException(status_code=404, detail="Market signal not found")
        return _market_signal_provenance_result(event)

    @application.get("/intelligence/signals", tags=["market-intelligence"])
    def list_market_signals(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        events = application.state.intelligence_store.list_events(limit)
        return {"signals": [event for event in events if event["event_type"] == "market.signal"]}

    @application.post("/intelligence/events", status_code=201, tags=["monitoring"])
    def record_intelligence_event(payload: IntelligenceEventCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.record_event(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/events", tags=["monitoring"])
    def list_intelligence_events(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"events": application.state.intelligence_store.list_events(limit)}

    @application.post("/intelligence/import/csv", status_code=201, tags=["data-sources"])
    def import_intelligence_csv(payload: IntelligenceCSVImport) -> dict[str, object]:
        try:
            return application.state.intelligence_io.import_csv(
                application.state.intelligence_store, **payload.model_dump()
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/sources", tags=["data-sources"])
    def list_intelligence_sources() -> dict[str, object]:
        return {"sources": application.state.intelligence_io.list_sources()}

    @application.get("/intelligence/imports", tags=["data-sources"])
    def list_intelligence_imports(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"imports": application.state.intelligence_io.list_imports(limit)}

    @application.get("/intelligence/export.csv", tags=["data-sources"])
    def export_intelligence_csv(limit: int = Query(default=500, ge=1, le=500)) -> Response:
        records = application.state.intelligence_store.list_records(limit=limit)
        content = application.state.intelligence_io.export_csv(records)
        return Response(
            content=content, media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=worldcore-intelligence.csv"},
        )

    def require_account(request: Request) -> tuple[dict[str, object], str]:
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(status_code=401, detail="Account bearer session required",
                                headers={"WWW-Authenticate": "Bearer"})
        user = application.state.auth_service.authenticate(token.strip())
        if user is None:
            raise HTTPException(status_code=401, detail="Account session is invalid or expired",
                                headers={"WWW-Authenticate": "Bearer"})
        return user, token.strip()


    def require_jurisdiction_role(user_id: str, *roles: str) -> str:
        try:
            return application.state.jurisdiction_access.require(user_id, *roles)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Active account required") from exc

    def dispatch_jurisdiction_access_audit() -> dict[str, int]:
        access = application.state.jurisdiction_access
        return access.dispatch_audit_events(
            lambda name, payload: kernel.record_event(
                name, payload, actor_id=str(payload["actor_id"]),
                event_id=str(payload["audit_event_id"]),
            )
        )

    def dispatch_jurisdiction_audit() -> dict[str, object]:
        governance = application.state.jurisdiction_rule_governance
        try:
            return governance.dispatch_audit_events(
                lambda name, payload: kernel.record_event(
                    name, payload, actor_id=str(payload["actor_id"]),
                    event_id=str(payload["audit_event_id"]),
                )
            )
        except Exception:
            return {
                "delivered": 0,
                "remaining": len(governance.pending_audit_events()),
                "delivery_pending": True,
            }

    @application.post("/jurisdiction/governance/proposals", status_code=201, tags=["jurisdiction-governance"])
    def propose_jurisdiction_rule(payload: JurisdictionRulePayload, request: Request):
        user, _ = require_account(request)
        rule = JurisdictionRule(**payload.model_dump())
        try:
            proposal = application.state.jurisdiction_rule_governance.propose(
                rule, proposer=str(user["user_id"])
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Proposal conflicts with an existing submission") from exc
        return {
            "proposal": proposal,
            "audit_dispatch": dispatch_jurisdiction_audit(),
        }

    @application.get("/jurisdiction/governance/proposals/{proposal_id}", tags=["jurisdiction-governance"])
    def get_jurisdiction_proposal(proposal_id: str, request: Request):
        user, _ = require_account(request)
        proposal = application.state.jurisdiction_rule_governance.get(proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="Proposal not found")
        role = application.state.jurisdiction_access.role(str(user["user_id"]))
        if str(user["user_id"]) != proposal["proposer"] and role not in {"global_admin", "reviewer", "auditor"}:
            raise HTTPException(status_code=404, detail="Proposal not found")
        return proposal

    @application.post("/jurisdiction/governance/proposals/{proposal_id}/decision", tags=["jurisdiction-governance"])
    def decide_jurisdiction_proposal(
        proposal_id: str, payload: JurisdictionReviewDecision, request: Request
    ):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        try:
            result = application.state.jurisdiction_rule_governance.approve(
                proposal_id, approver=str(user["user_id"]),
                decision=payload.decision, comment=payload.comment,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Proposal not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "proposal": result,
            "audit_dispatch": dispatch_jurisdiction_audit(),
        }


    @application.get("/jurisdiction/governance/roles", tags=["jurisdiction-governance"])
    def list_jurisdiction_roles(request: Request):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin")
        return {"roles": application.state.jurisdiction_access.list_roles()}

    @application.post("/jurisdiction/governance/roles", status_code=201, tags=["jurisdiction-governance"])
    def grant_jurisdiction_role(payload: JurisdictionRoleGrant, request: Request):
        user, _ = require_account(request)
        actor_id = str(user["user_id"])
        require_jurisdiction_role(actor_id, "global_admin")
        try:
            result = application.state.jurisdiction_access.grant(
                actor_id=actor_id, subject_user_id=payload.user_id, role=payload.role
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            audit = dispatch_jurisdiction_access_audit()
        except Exception:
            audit = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"role": result, "audit_dispatch": audit}

    @application.delete("/jurisdiction/governance/roles/{subject_user_id}", tags=["jurisdiction-governance"])
    def revoke_jurisdiction_role(subject_user_id: str, request: Request):
        user, _ = require_account(request)
        actor_id = str(user["user_id"])
        require_jurisdiction_role(actor_id, "global_admin")
        try:
            previous = application.state.jurisdiction_access.role(subject_user_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Global role not found")
        if previous is None:
            raise HTTPException(status_code=404, detail="Global role not found")
        try:
            removed = application.state.jurisdiction_access.revoke(
                actor_id=actor_id, subject_user_id=subject_user_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            audit = dispatch_jurisdiction_access_audit()
        except Exception:
            audit = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"revoked": removed, "audit_dispatch": audit}

    @application.get("/jurisdiction/governance/review-schedule", tags=["jurisdiction-governance"])
    def jurisdiction_review_schedule(request: Request, window_days: int = Query(default=30, ge=0, le=365)):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        return application.state.jurisdiction_rule_registry.review_schedule(window_days=window_days)

    @application.post("/jurisdiction/governance/audit/dispatch", tags=["jurisdiction-governance"])
    def dispatch_pending_jurisdiction_audit(request: Request):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        governance_result = dispatch_jurisdiction_audit()
        try:
            role_result = dispatch_jurisdiction_access_audit()
        except Exception:
            role_result = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"governance": governance_result, "global_roles": role_result}

    def check_auth_rate(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        if not application.state.auth_rate_limiter.allow(client_host):
            raise HTTPException(status_code=429, detail="Too many authentication attempts; try again later")

    @application.post("/auth/register", status_code=201, tags=["account"])
    def register_account(payload: AuthRegister, request: Request) -> dict[str, object]:
        check_auth_rate(request)
        try:
            return application.state.auth_service.register(**payload.model_dump())
        except ValueError as exc:
            status_code = 409 if "already exists" in str(exc) else 422
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc

    @application.post("/auth/login", tags=["account"])
    def login_account(payload: AuthLogin, request: Request) -> dict[str, object]:
        check_auth_rate(request)
        logged_in = application.state.auth_service.login(**payload.model_dump())
        if logged_in is None:
            raise HTTPException(status_code=401, detail="Invalid email or password")
        user, token = logged_in
        return {
            "user": user,
            "access_token": token,
            "token_type": "bearer",
            "expires_in": application.state.auth_service.sessions.lifetime_seconds,
        }

    @application.get("/auth/me", tags=["account"])
    def get_current_account(request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        return user

    @application.post("/auth/logout", tags=["account"])
    def logout_account(request: Request) -> dict[str, bool]:
        _, token = require_account(request)
        return {"logged_out": application.state.auth_service.logout(token)}

    @application.patch("/auth/profile", tags=["account"])
    def update_account_profile(payload: AuthProfileUpdate, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        updated = application.state.auth_service.update_display_name(
            str(user["user_id"]), payload.display_name
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="Account not found")
        return updated



    @application.post("/commerce/account", status_code=201, tags=["commerce"])
    def create_person_commerce_account(payload: CommerceAccountCreate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.commerce_account_store.create_account(
                principal_type="person", principal_id=str(user["user_id"]),
                **payload.model_dump(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=409 if "already exists" in str(exc) else 422,
                                detail=str(exc)) from exc

    @application.get("/commerce/account", tags=["commerce"])
    def get_person_commerce_account(request: Request):
        user, _ = require_account(request)
        account = application.state.commerce_account_store.get_by_principal(
            "person", str(user["user_id"])
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        return account

    @application.patch("/commerce/account", tags=["commerce"])
    def update_person_commerce_account(payload: CommerceAccountUpdate, request: Request):
        user, _ = require_account(request)
        account = application.state.commerce_account_store.get_by_principal(
            "person", str(user["user_id"])
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        try:
            return application.state.commerce_account_store.update_preferences(
                account["customer_id"], **payload.model_dump(exclude_unset=True)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/commerce-account",
                      status_code=201, tags=["commerce"])
    def create_business_commerce_account(organization_id: str, payload: CommerceAccountCreate,
                                         request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "admin"
            )
            return application.state.commerce_account_store.create_account(
                principal_type="business", principal_id=organization_id,
                **payload.model_dump(),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409 if "already exists" in str(exc) else 422,
                                detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/commerce-account", tags=["commerce"])
    def get_business_commerce_account(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "viewer"
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        account = application.state.commerce_account_store.get_by_principal(
            "business", organization_id
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        return account

    @application.patch("/organizations/{organization_id}/commerce-account", tags=["commerce"])
    def update_business_commerce_account(organization_id: str, payload: CommerceAccountUpdate,
                                         request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "admin"
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        account = application.state.commerce_account_store.get_by_principal(
            "business", organization_id
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        try:
            return application.state.commerce_account_store.update_preferences(
                account["customer_id"], **payload.model_dump(exclude_unset=True)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations", status_code=201, tags=["organizations"])
    def create_organization(payload: OrganizationCreate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.create(payload.name, str(user["user_id"]))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations", tags=["organizations"])
    def list_my_organizations(request: Request):
        user, _ = require_account(request)
        return {"organizations": application.state.organization_store.list_organizations(str(user["user_id"]))}

    @application.get("/organizations/{organization_id}/members", tags=["organizations"])
    def list_organization_members(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"members": application.state.organization_store.list_members(organization_id)}

    @application.post("/organizations/{organization_id}/invitations", status_code=201, tags=["organizations"])
    def invite_organization_member(organization_id: str, payload: OrganizationInvite, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.invite(organization_id, str(user["user_id"]), payload.email, payload.role)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/invitations/accept", tags=["organizations"])
    def accept_organization_invitation(payload: InvitationAccept, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.accept(payload.token, str(user["user_id"]), str(user["email"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.patch("/organizations/{organization_id}/members/{target_user_id}", tags=["organizations"])
    def change_organization_member_role(organization_id: str, target_user_id: str, payload: OrganizationRoleUpdate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.change_role(organization_id, str(user["user_id"]), target_user_id, payload.role)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/members/{target_user_id}", tags=["organizations"])
    def remove_organization_member(organization_id: str, target_user_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return {"removed": application.state.organization_access.remove(organization_id, str(user["user_id"]), target_user_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/audit", tags=["organizations"])
    def organization_audit(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(organization_id, str(user["user_id"]), "admin")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"events": application.state.organization_access.history(organization_id, limit)}

    return application


app = create_app()
