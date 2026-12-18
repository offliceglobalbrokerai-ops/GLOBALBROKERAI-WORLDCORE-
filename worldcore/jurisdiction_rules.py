"""Fail-safe, versioned jurisdiction rule registry; not a legal decision engine."""
from __future__ import annotations
import json, re, sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import uuid4

RuleStatus = Literal["unverified", "reviewed", "active", "retired"]
RuleDecision = Literal["allow", "deny", "manual_review_required"]
_RULE_TYPES = {"sales", "tax", "privacy", "data_residency", "payments", "consumer_protection",
               "identity_kyc", "sanctions", "employment", "sector_licensing", "custom"}
_STATUSES = {"unverified", "reviewed", "active", "retired"}
_DECISIONS = {"allow", "deny", "manual_review_required"}
_CODE = re.compile(r"^[A-Z]{2}$")
_JURISDICTION = re.compile(r"^(?:COUNTRY|[A-Z]{2}-[A-Z0-9]{1,6})$")


def _timestamp(value: str | None, field: str) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class JurisdictionRule:
    country_code: str
    jurisdiction_code: str
    rule_type: str
    rule_id: str
    version: int
    status: RuleStatus = "unverified"
    decision: RuleDecision = "manual_review_required"
    parameters: dict[str, Any] | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    source_reference: str | None = None
    source_publisher: str | None = None
    reviewed_at: str | None = None
    review_due_at: str | None = None
    reviewer: str | None = None
    owner: str | None = None
    notes: str | None = None


class JurisdictionRuleRegistry:
    """Immutable versioned rule store with fail-closed evaluation semantics."""
    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=10)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_rules (
                record_id TEXT PRIMARY KEY, country_code TEXT NOT NULL,
                jurisdiction_code TEXT NOT NULL, rule_type TEXT NOT NULL, rule_id TEXT NOT NULL,
                version INTEGER NOT NULL CHECK(version > 0), status TEXT NOT NULL,
                decision TEXT NOT NULL, parameters_json TEXT NOT NULL,
                effective_from TEXT, effective_until TEXT, source_reference TEXT,
                source_publisher TEXT, reviewed_at TEXT, review_due_at TEXT,
                reviewer TEXT, owner TEXT, notes TEXT,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                UNIQUE(country_code,jurisdiction_code,rule_type,rule_id,version))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_jurisdiction_rules_latest
                ON jurisdiction_rules(country_code,jurisdiction_code,rule_type,rule_id,version DESC)""")

    def _connect(self):
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate(rule: JurisdictionRule) -> JurisdictionRule:
        country = rule.country_code.strip().upper()
        jurisdiction = rule.jurisdiction_code.strip().upper()
        rule_id = rule.rule_id.strip()
        if not _CODE.fullmatch(country):
            raise ValueError("country_code must be a two-letter code")
        if not _JURISDICTION.fullmatch(jurisdiction):
            raise ValueError("invalid jurisdiction_code")
        if jurisdiction != "COUNTRY" and not jurisdiction.startswith(country + "-"):
            raise ValueError("jurisdiction country prefix mismatch")
        if not rule_id or len(rule_id) > 160:
            raise ValueError("rule_id must contain 1 to 160 characters")
        if rule.version < 1:
            raise ValueError("version must be positive")
        if rule.rule_type not in _RULE_TYPES:
            raise ValueError("unsupported rule_type")
        if rule.status not in _STATUSES or rule.decision not in _DECISIONS:
            raise ValueError("unsupported status or decision")
        start = _timestamp(rule.effective_from, "effective_from")
        end = _timestamp(rule.effective_until, "effective_until")
        reviewed = _timestamp(rule.reviewed_at, "reviewed_at")
        _timestamp(rule.review_due_at, "review_due_at")
        if start and end and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        if rule.status == "active":
            if not all((rule.source_reference, rule.source_publisher, reviewed, rule.reviewer, rule.owner)):
                raise ValueError("active rules require source, publisher, review timestamp, reviewer and owner")
            if rule.decision == "manual_review_required":
                raise ValueError("active rules must declare allow or deny")
        parameters = rule.parameters or {}
        try:
            encoded = json.dumps(parameters, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("parameters must be finite JSON data") from exc
        if len(encoded) > 20000:
            raise ValueError("parameters exceed 20000 characters")
        for field in ("source_reference", "source_publisher", "reviewer", "owner"):
            value = getattr(rule, field)
            if value is not None and len(value) > 1000:
                raise ValueError(f"{field} too long")
        if rule.notes is not None and len(rule.notes) > 4000:
            raise ValueError("notes too long")
        return JurisdictionRule(country, jurisdiction, rule.rule_type, rule_id, rule.version,
            rule.status, rule.decision, parameters, rule.effective_from, rule.effective_until,
            rule.source_reference, rule.source_publisher, rule.reviewed_at, rule.review_due_at,
            rule.reviewer, rule.owner, rule.notes)

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["parameters"] = json.loads(result.pop("parameters_json"))
        return result

    def register(self, rule: JurisdictionRule) -> dict[str, Any]:
        item = self._validate(rule)
        record_id = str(uuid4())
        with self._lock, self._connect() as db:
            latest = db.execute("""SELECT MAX(version) AS version FROM jurisdiction_rules
                WHERE country_code=? AND jurisdiction_code=? AND rule_type=? AND rule_id=?""",
                (item.country_code, item.jurisdiction_code, item.rule_type, item.rule_id)).fetchone()["version"]
            if latest is not None and item.version <= latest:
                raise ValueError("version must exceed latest version")
            db.execute("""INSERT INTO jurisdiction_rules (
                record_id,country_code,jurisdiction_code,rule_type,rule_id,version,status,decision,
                parameters_json,effective_from,effective_until,source_reference,source_publisher,
                reviewed_at,review_due_at,reviewer,owner,notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (record_id,item.country_code,item.jurisdiction_code,item.rule_type,item.rule_id,
                 item.version,item.status,item.decision,json.dumps(item.parameters,sort_keys=True,allow_nan=False),
                 item.effective_from,item.effective_until,item.source_reference,item.source_publisher,
                 item.reviewed_at,item.review_due_at,item.reviewer,item.owner,item.notes))
            return self._decode(db.execute(
                "SELECT * FROM jurisdiction_rules WHERE record_id=?", (record_id,)).fetchone()) or {}

    def get(self, country_code: str, jurisdiction_code: str, rule_type: str,
            rule_id: str, version: int | None = None) -> dict[str, Any] | None:
        where = "country_code=? AND jurisdiction_code=? AND rule_type=? AND rule_id=?"
        args: tuple[Any, ...] = (country_code.strip().upper(), jurisdiction_code.strip().upper(),
                                 rule_type, rule_id)
        if version is None:
            query = f"SELECT * FROM jurisdiction_rules WHERE {where} ORDER BY version DESC LIMIT 1"
        else:
            query = f"SELECT * FROM jurisdiction_rules WHERE {where} AND version=?"
            args += (version,)
        with self._lock, self._connect() as db:
            row = db.execute(query, args).fetchone()
        return self._decode(row)

    def evaluate(self, country_code: str, jurisdiction_code: str, rule_type: str,
                 rule_id: str, *, at: str | None = None) -> dict[str, Any]:
        rule = self.get(country_code, jurisdiction_code, rule_type, rule_id)
        if rule is None:
            return {"decision": "manual_review_required", "reason": "rule_missing", "rule": None}
        if rule["status"] != "active":
            return {"decision": "manual_review_required", "reason": "rule_not_active", "rule": rule}
        now = _timestamp(at, "at") if at else datetime.now(timezone.utc)
        start = _timestamp(rule["effective_from"], "effective_from")
        end = _timestamp(rule["effective_until"], "effective_until")
        reviewed = _timestamp(rule["reviewed_at"], "reviewed_at")
        due = _timestamp(rule["review_due_at"], "review_due_at")
        if start and now < start:
            reason = "not_yet_effective"
        elif end and now >= end:
            reason = "expired"
        elif reviewed is None or reviewed > now:
            reason = "review_not_valid"
        elif due and now >= due:
            reason = "review_overdue"
        else:
            return {"decision": rule["decision"], "reason": "active_reviewed_rule", "rule": rule}
        return {"decision": "manual_review_required", "reason": reason, "rule": rule}


    def review_schedule(self, *, at: str | None = None,
                        window_days: int = 30) -> dict[str, Any]:
        """Report latest rule versions with review and legal-validity deadlines.

        This is a read-only operational report. It does not send notifications or
        change rule status. Missing review deadlines are surfaced explicitly.
        """
        if not 0 <= window_days <= 365:
            raise ValueError("window_days must be between 0 and 365")
        now = _timestamp(at, "at") if at else datetime.now(timezone.utc)
        horizon = now + timedelta(days=window_days)
        with self._lock, self._connect() as db:
            rows = db.execute("""SELECT r.* FROM jurisdiction_rules r
                WHERE r.version = (
                    SELECT MAX(latest.version) FROM jurisdiction_rules latest
                    WHERE latest.country_code=r.country_code
                      AND latest.jurisdiction_code=r.jurisdiction_code
                      AND latest.rule_type=r.rule_type
                      AND latest.rule_id=r.rule_id)
                ORDER BY r.country_code,r.jurisdiction_code,r.rule_type,r.rule_id""").fetchall()
        items: list[dict[str, Any]] = []
        counts = {"overdue": 0, "due_soon": 0, "missing_due_date": 0,
                  "current": 0, "expired": 0, "expiring_soon": 0}
        for row in rows:
            item = self._decode(row)
            due = _timestamp(item["review_due_at"], "review_due_at")
            end = _timestamp(item["effective_until"], "effective_until")
            if due is None:
                review_state = "missing_due_date"
            elif due <= now:
                review_state = "overdue"
            elif due <= horizon:
                review_state = "due_soon"
            else:
                review_state = "current"
            if end is None:
                validity_state = "not_limited"
            elif end <= now:
                validity_state = "expired"
            elif end <= horizon:
                validity_state = "expiring_soon"
            else:
                validity_state = "current"
            if review_state in counts:
                counts[review_state] += 1
            if validity_state in counts:
                counts[validity_state] += 1
            item["review_state"] = review_state
            item["validity_state"] = validity_state
            items.append(item)
        return {"as_of": now.isoformat(), "window_days": window_days,
                "items": items, "counts": counts}

    def registry_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            count = db.execute("SELECT COUNT(*) AS n FROM jurisdiction_rules").fetchone()["n"]
            active = db.execute("SELECT COUNT(*) AS n FROM jurisdiction_rules WHERE status='active'").fetchone()["n"]
        return {"record_count": count, "active_record_count": active,
                "global_coverage_complete": False, "legal_compliance_certified": False}
