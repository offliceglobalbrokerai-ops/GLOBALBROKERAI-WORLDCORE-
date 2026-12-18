"""Local-first data, graph, discovery, matching, agent, approval and monitoring services.

This module stores metadata and records only. It never executes agent or plugin code.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar
from uuid import uuid4


class IntelligenceStore:
    """SQLite-backed primitives for the seven WORLDCORE intelligence domains."""

    KINDS: ClassVar[set[str]] = {"company", "supplier", "investor", "customer", "product", "tender", "patent", "opportunity", "person"}

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS intelligence_records (
                    record_id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
                    description TEXT NOT NULL, attributes TEXT NOT NULL, source TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_intel_kind ON intelligence_records(kind, name);
                CREATE TABLE IF NOT EXISTS intelligence_links (
                    source_id TEXT NOT NULL, target_id TEXT NOT NULL, relation TEXT NOT NULL,
                    created_at TEXT NOT NULL, PRIMARY KEY(source_id, target_id, relation)
                );
                CREATE TABLE IF NOT EXISTS intelligence_agents (
                    agent_id TEXT PRIMARY KEY, name TEXT NOT NULL, purpose TEXT NOT NULL,
                    capabilities TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS intelligence_approvals (
                    approval_id TEXT PRIMARY KEY, action TEXT NOT NULL, payload TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
                    requested_by TEXT NOT NULL, decided_by TEXT, decision_note TEXT,
                    created_at TEXT NOT NULL, decided_at TEXT
                );
                CREATE TABLE IF NOT EXISTS intelligence_events (
                    event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, subject TEXT NOT NULL,
                    details TEXT NOT NULL, occurred_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS intelligence_publishers (
                    publisher_id TEXT PRIMARY KEY, canonical_name TEXT NOT NULL,
                    evidence_note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS intelligence_signal_reviews (
                    review_id TEXT PRIMARY KEY, event_id TEXT NOT NULL, tenant_id TEXT,
                    decision TEXT NOT NULL CHECK(decision IN ('under_review','supported','disputed','rejected')),
                    rationale TEXT NOT NULL, evidence_event_ids TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_signal_reviews_scope
                    ON intelligence_signal_reviews(tenant_id, event_id, created_at);
                CREATE TRIGGER IF NOT EXISTS trg_signal_reviews_no_update
                BEFORE UPDATE ON intelligence_signal_reviews
                BEGIN SELECT RAISE(ABORT, 'signal review history is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS trg_signal_reviews_no_delete
                BEFORE DELETE ON intelligence_signal_reviews
                BEGIN SELECT RAISE(ABORT, 'signal review history is append-only'); END;
                CREATE TABLE IF NOT EXISTS intelligence_publisher_hosts (
                    host TEXT PRIMARY KEY, publisher_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(publisher_id) REFERENCES intelligence_publishers(publisher_id)
                );
                CREATE INDEX IF NOT EXISTS idx_publisher_hosts_publisher
                    ON intelligence_publisher_hosts(publisher_id);
            """)
            record_columns = {row["name"] for row in db.execute("PRAGMA table_info(intelligence_records)")}
            if "tenant_id" not in record_columns:
                db.execute("ALTER TABLE intelligence_records ADD COLUMN tenant_id TEXT")
            link_columns = {row["name"] for row in db.execute("PRAGMA table_info(intelligence_links)")}
            if "tenant_id" not in link_columns:
                db.execute("ALTER TABLE intelligence_links ADD COLUMN tenant_id TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS idx_intel_tenant_kind ON intelligence_records(tenant_id, kind, name)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_intel_links_tenant ON intelligence_links(tenant_id, source_id, target_id)")
            for table in ("intelligence_agents", "intelligence_approvals", "intelligence_events"):
                columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                if "tenant_id" not in columns:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN tenant_id TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS idx_intel_agents_tenant ON intelligence_agents(tenant_id, agent_id)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_intel_approvals_tenant ON intelligence_approvals(tenant_id, status, created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_intel_events_tenant ON intelligence_events(tenant_id, occurred_at)")


    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _normalize_publisher_host(host: str) -> str:
        value = host.strip().casefold().rstrip(".")
        if not value or "://" in value or "/" in value or ":" in value or "@" in value or any(ch.isspace() for ch in value):
            raise ValueError("hosts must be bare hostnames without scheme, path, port or credentials")
        if len(value) > 253 or any(not label or len(label) > 63 for label in value.split(".")):
            raise ValueError("invalid publisher hostname")
        return value

    def register_publisher(self, publisher_id: str, canonical_name: str,
                           hosts: list[str], evidence_note: str = "") -> dict[str, Any]:
        publisher_id = publisher_id.strip().casefold()
        canonical_name = canonical_name.strip()
        normalized_hosts = sorted({self._normalize_publisher_host(host) for host in hosts})
        if not publisher_id or len(publisher_id) > 200 or not canonical_name or not normalized_hosts:
            raise ValueError("publisher_id, canonical_name and at least one host are required")
        now = self._now()
        try:
            with self._connect() as db:
                db.execute(
                    "INSERT INTO intelligence_publishers(publisher_id,canonical_name,evidence_note,status,created_at,updated_at) VALUES (?,?,?,'active',?,?)",
                    (publisher_id, canonical_name, evidence_note.strip(), now, now),
                )
                db.executemany(
                    "INSERT INTO intelligence_publisher_hosts(host,publisher_id,created_at) VALUES (?,?,?)",
                    [(host, publisher_id, now) for host in normalized_hosts],
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("publisher ID or hostname is already registered") from exc
        return self.get_publisher(publisher_id)  # type: ignore[return-value]

    def get_publisher(self, publisher_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM intelligence_publishers WHERE publisher_id=?", (publisher_id.strip().casefold(),)).fetchone()
            if row is None:
                return None
            hosts = [item["host"] for item in db.execute(
                "SELECT host FROM intelligence_publisher_hosts WHERE publisher_id=? ORDER BY host",
                (row["publisher_id"],),
            ).fetchall()]
        return {"publisher_id": row["publisher_id"], "canonical_name": row["canonical_name"],
                "hosts": hosts, "evidence_note": row["evidence_note"], "status": row["status"],
                "created_at": row["created_at"], "updated_at": row["updated_at"]}

    def list_publishers(self, limit: int = 200) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            ids = [row["publisher_id"] for row in db.execute(
                "SELECT publisher_id FROM intelligence_publishers ORDER BY canonical_name LIMIT ?", (limit,)
            ).fetchall()]
        return [publisher for publisher_id in ids if (publisher := self.get_publisher(publisher_id)) is not None]

    def resolve_publisher_host(self, host: str | None) -> dict[str, Any] | None:
        if not host:
            return None
        normalized = self._normalize_publisher_host(host)
        with self._connect() as db:
            row = db.execute(
                """SELECT p.publisher_id, p.canonical_name, p.status
                   FROM intelligence_publisher_hosts h
                   JOIN intelligence_publishers p ON p.publisher_id=h.publisher_id
                   WHERE h.host=? AND p.status='active'""", (normalized,)
            ).fetchone()
        return dict(row) if row else None

    def create_record(self, *, kind: str, name: str, description: str = "",
                      attributes: dict[str, Any] | None = None, source: str = "manual") -> dict[str, Any]:
        if kind not in self.KINDS:
            raise ValueError(f"kind must be one of: {', '.join(sorted(self.KINDS))}")
        if not name.strip() or not source.strip():
            raise ValueError("name and source must not be empty")
        record_id, now = str(uuid4()), self._now()
        with self._connect() as db:
            db.execute("""INSERT INTO intelligence_records
                (record_id,kind,name,description,attributes,source,created_at)
                VALUES (?,?,?,?,?,?,?)""",
                (record_id, kind, name.strip(), description, json.dumps(attributes or {}, sort_keys=True), source.strip(), now))
        return self.get_record(record_id)  # type: ignore[return-value]

    def get_record(self, record_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM intelligence_records WHERE record_id=? AND tenant_id IS NULL", (record_id,)).fetchone()
        return self._record(row) if row else None

    @staticmethod
    def _record(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["attributes"] = json.loads(item["attributes"])
        return item

    def list_records(self, *, kind: str | None = None, query: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        sql = "SELECT * FROM intelligence_records WHERE tenant_id IS NULL"
        args: list[Any] = []
        if kind:
            sql += " AND kind=?"; args.append(kind)
        if query.strip():
            sql += " AND (name LIKE ? OR description LIKE ? OR attributes LIKE ?)"
            term = f"%{query.strip()}%"; args.extend([term, term, term])
        sql += " ORDER BY created_at DESC LIMIT ?"; args.append(limit)
        with self._connect() as db:
            return [self._record(row) for row in db.execute(sql, args).fetchall()]

    def link_records(self, source_id: str, target_id: str, relation: str) -> dict[str, Any]:
        if source_id == target_id or not relation.strip():
            raise ValueError("distinct records and a relation are required")
        now = self._now()
        with self._connect() as db:
            ids = {row["record_id"] for row in db.execute(
                "SELECT record_id FROM intelligence_records WHERE tenant_id IS NULL AND record_id IN (?,?)", (source_id,target_id))}
            if ids != {source_id, target_id}:
                raise KeyError("Both records must exist")
            db.execute("INSERT OR IGNORE INTO intelligence_links(source_id,target_id,relation,created_at,tenant_id) VALUES (?,?,?,?,NULL)",
                       (source_id,target_id,relation.strip(),now))
        return {"source_id":source_id,"target_id":target_id,"relation":relation.strip()}

    def list_links(self, record_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        with self._connect() as db:
            if record_id:
                rows = db.execute("""SELECT * FROM intelligence_links WHERE tenant_id IS NULL AND (source_id=? OR target_id=?)
                    ORDER BY created_at DESC LIMIT ?""",(record_id,record_id,limit)).fetchall()
            else:
                rows = db.execute("SELECT * FROM intelligence_links WHERE tenant_id IS NULL ORDER BY created_at DESC LIMIT ?",(limit,)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _rank_discovery_records(
        query: str, records: list[dict[str, Any]], limit: int
    ) -> list[dict[str, Any]]:
        """Rank local records deterministically and explain which fields matched."""
        import re

        if not query or not query.strip():
            raise ValueError("discovery query must not be empty")
        if len(query) > 500:
            raise ValueError("discovery query must be at most 500 characters")
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")

        query_terms = list(dict.fromkeys(re.findall(r"[\w-]+", query.casefold(), flags=re.UNICODE)))
        if not query_terms:
            raise ValueError("discovery query must contain searchable characters")

        field_weights = {
            "name": 1.0,
            "tags": 0.9,
            "description": 0.65,
            "kind": 0.45,
            "source": 0.25,
        }
        ranked: list[dict[str, Any]] = []
        for record in records:
            attributes = record.get("attributes") or {}
            tags = attributes.get("tags", []) if isinstance(attributes, dict) else []
            fields = {
                "name": str(record.get("name", "")).casefold(),
                "tags": " ".join(str(tag).casefold() for tag in tags) if isinstance(tags, list) else "",
                "description": str(record.get("description", "")).casefold(),
                "kind": str(record.get("kind", "")).casefold(),
                "source": str(record.get("source", "")).casefold(),
            }
            matched_terms: list[str] = []
            matched_fields: set[str] = set()
            term_scores: list[float] = []
            for term in query_terms:
                matches = [field for field, value in fields.items() if term in value]
                if not matches:
                    break
                matched_terms.append(term)
                matched_fields.update(matches)
                term_scores.append(max(field_weights[field] for field in matches))
            if len(matched_terms) != len(query_terms):
                continue

            score = sum(term_scores) / len(query_terms)
            normalized_query = " ".join(query_terms)
            normalized_name = " ".join(re.findall(r"[\w-]+", fields["name"], flags=re.UNICODE))
            if normalized_name == normalized_query:
                score += 0.2
            elif normalized_query in fields["name"]:
                score += 0.1
            ranked.append({
                "record": record,
                "score": round(min(score, 1.0), 4),
                "matched_terms": matched_terms,
                "matched_fields": sorted(matched_fields),
            })

        ranked.sort(key=lambda item: (
            -item["score"],
            str(item["record"].get("name", "")).casefold(),
            str(item["record"].get("record_id", "")),
        ))
        return ranked[:limit]

    def discover_ranked(
        self, query: str, kind: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not query or not query.strip():
            raise ValueError("discovery query must not be empty")
        return self._rank_discovery_records(
            query, self.list_records(kind=kind, limit=500), limit
        )

    def discover(self, query: str, kind: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return [item["record"] for item in self.discover_ranked(query, kind, limit)]

    @staticmethod
    def _rank_matches(source: dict[str, Any], candidates: list[dict[str, Any]],
                      limit: int) -> list[dict[str, Any]]:
        """Return explainable, deterministic similarity matches for local records."""
        import re

        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")

        def values(attributes: dict[str, Any], key: str) -> set[str]:
            raw = attributes.get(key, [])
            if isinstance(raw, str):
                raw = [raw]
            if not isinstance(raw, (list, tuple, set)):
                return set()
            return {str(value).strip().casefold() for value in raw if str(value).strip()}

        def tokens(value: Any) -> set[str]:
            return set(re.findall(r"[\w-]+", str(value).casefold(), flags=re.UNICODE))

        source_attrs = source.get("attributes") or {}
        source_features = {
            "tags": values(source_attrs, "tags"),
            "categories": values(source_attrs, "categories"),
            "industry": values(source_attrs, "industries") | values(source_attrs, "industry"),
            "capabilities": values(source_attrs, "capabilities"),
            "region": values(source_attrs, "regions") | values(source_attrs, "region"),
            "keywords": values(source_attrs, "keywords"),
        }
        source_features["keywords"] |= tokens(source.get("description", ""))
        weights = {"tags": 0.30, "categories": 0.20, "industry": 0.18,
                   "capabilities": 0.14, "region": 0.08, "keywords": 0.10}
        ranked: list[dict[str, Any]] = []

        for candidate in candidates:
            if candidate.get("record_id") == source.get("record_id"):
                continue
            attrs = candidate.get("attributes") or {}
            candidate_features = {
                "tags": values(attrs, "tags"),
                "categories": values(attrs, "categories"),
                "industry": values(attrs, "industries") | values(attrs, "industry"),
                "capabilities": values(attrs, "capabilities"),
                "region": values(attrs, "regions") | values(attrs, "region"),
                "keywords": values(attrs, "keywords") | tokens(candidate.get("description", "")),
            }
            matched_fields: list[str] = []
            matched_terms: set[str] = set()
            weighted_overlap = 0.0
            available_weight = 0.0
            for field, weight in weights.items():
                left, right = source_features[field], candidate_features[field]
                if not left or not right:
                    continue
                available_weight += weight
                intersection = left & right
                union = left | right
                if intersection:
                    matched_fields.append(field)
                    matched_terms.update(intersection)
                    weighted_overlap += weight * (len(intersection) / max(len(union), 1))
            same_kind = bool(source.get("kind") and source.get("kind") == candidate.get("kind"))
            # A shared record type alone is too weak to recommend a match.
            if not matched_terms:
                continue
            score = weighted_overlap / available_weight if available_weight else 0.0
            if same_kind:
                score = min(1.0, score + 0.05)
                matched_fields.append("kind")
            ranked.append({
                "record": candidate,
                "score": round(score, 4),
                "matched_terms": sorted(matched_terms),
                "matched_fields": sorted(matched_fields),
                "same_kind": same_kind,
            })

        ranked.sort(key=lambda item: (
            -item["score"],
            str(item["record"].get("name", "")).casefold(),
            str(item["record"].get("record_id", "")),
        ))
        return ranked[:limit]

    def match(self, record_id: str, limit: int = 20) -> list[dict[str, Any]]:
        source = self.get_record(record_id)
        if source is None:
            raise KeyError("Record not found")
        return self._rank_matches(source, self.list_records(limit=500), limit)

    @staticmethod
    def _analyze_graph_node(record_id: str, records: list[dict[str, Any]],
                            links: list[dict[str, Any]], limit: int) -> dict[str, Any]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        by_id = {record["record_id"]: record for record in records}
        source = by_id.get(record_id)
        if source is None:
            raise KeyError("Record not found")
        adjacency: dict[str, list[tuple[str, str]]] = {}
        for link in links:
            left, right = link["source_id"], link["target_id"]
            if left in by_id and right in by_id:
                relation = str(link.get("relation", "related"))
                adjacency.setdefault(left, []).append((right, relation))
                adjacency.setdefault(right, []).append((left, relation))
        direct = adjacency.get(record_id, [])
        direct_ids = {neighbor_id for neighbor_id, _ in direct}
        neighbors = []
        for neighbor_id, relation in direct:
            outgoing = any(link["source_id"] == record_id and
                           link["target_id"] == neighbor_id and
                           link.get("relation") == relation for link in links)
            neighbors.append({"record": by_id[neighbor_id], "relation": relation,
                              "direction": "outgoing" if outgoing else "incoming"})
        neighbors.sort(key=lambda item: (item["record"]["name"].casefold(),
                                         item["relation"], item["record"]["record_id"]))
        second: dict[str, dict[str, Any]] = {}
        for neighbor_id, _ in direct:
            for candidate_id, relation in adjacency.get(neighbor_id, []):
                if candidate_id == record_id or candidate_id in direct_ids:
                    continue
                entry = second.setdefault(candidate_id, {
                    "record": by_id[candidate_id], "via": [], "relations": set()
                })
                entry["via"].append(by_id[neighbor_id]["name"])
                entry["relations"].add(relation)
        indirect = [{"record": item["record"],
                     "via": sorted(set(item["via"]), key=str.casefold),
                     "relations": sorted(item["relations"])} for item in second.values()]
        indirect.sort(key=lambda item: (-len(item["via"]),
                                        item["record"]["name"].casefold(),
                                        item["record"]["record_id"]))
        counts: dict[str, int] = {}
        for _, relation in direct:
            counts[relation] = counts.get(relation, 0) + 1
        return {
            "record": source, "degree": len(direct),
            "relation_counts": dict(sorted(counts.items())),
            "neighbors": neighbors[:limit],
            "second_degree_candidates": indirect[:limit],
            "explanation": "Second-degree candidates are connected through a direct neighbor; they are not asserted to have a direct relationship.",
        }

    def analyze_graph(self, record_id: str, limit: int = 50) -> dict[str, Any]:
        return self._analyze_graph_node(record_id, self.list_records(limit=500),
                                        self.list_links(limit=500), limit)

    @staticmethod
    def _score_opportunity_record(record: dict[str, Any]) -> dict[str, Any]:
        """Score an opportunity from explicit 0..100 attributes; missing evidence stays visible."""
        import math

        attributes = record.get("attributes") or {}
        if not isinstance(attributes, dict):
            attributes = {}
        aliases = {
            "potential": ("potential", "potential_score"),
            "value": ("value", "value_score"),
            "urgency": ("urgency", "urgency_score"),
            "risk": ("risk", "risk_score"),
        }
        signals: dict[str, float] = {}
        for signal, keys in aliases.items():
            raw = next((attributes[key] for key in keys if key in attributes), None)
            if isinstance(raw, bool):
                continue
            try:
                number = float(raw)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number) and 0 <= number <= 100:
                signals[signal] = number

        weights = {"potential": 0.35, "value": 0.30, "urgency": 0.15, "risk": 0.20}
        available_weight = sum(weights[key] for key in signals)
        if available_weight:
            weighted_total = sum(
                (100.0 - value if key == "risk" else value) * weights[key]
                for key, value in signals.items()
            )
            score: float | None = round(weighted_total / available_weight, 2)
        else:
            score = None
        missing = [key for key in aliases if key not in signals]
        confidence = round(len(signals) / len(aliases) * 100, 1)
        return {
            "record": record,
            "score": score,
            "confidence": confidence,
            "signals": signals,
            "missing_signals": missing,
            "score_version": "opportunity-v1",
            "explanation": (
                "Score is a weighted local heuristic, not a financial forecast. "
                "Risk reduces the score; confidence reports signal completeness, not probability."
            ),
        }

    @staticmethod
    def _rank_opportunity_records(
        records: list[dict[str, Any]], limit: int
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        ranked = [
            IntelligenceStore._score_opportunity_record(record)
            for record in records
            if record.get("kind") == "opportunity"
        ]
        ranked.sort(key=lambda item: (
            item["score"] is None,
            -(item["score"] if item["score"] is not None else 0.0),
            str(item["record"].get("name", "")).casefold(),
            str(item["record"].get("record_id", "")),
        ))
        return ranked[:limit]

    def score_opportunities(self, limit: int = 50) -> list[dict[str, Any]]:
        """Rank global opportunities using only locally stored, explicit attributes."""
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        return self._rank_opportunity_records(
            self.list_records(kind="opportunity", limit=500), limit
        )

    def score_tenant_opportunities(
        self, tenant_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Rank opportunities belonging only to the requested tenant."""
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        return self._rank_opportunity_records(
            self.list_tenant_records(tenant_id, kind="opportunity", limit=500),
            limit,
        )

    @staticmethod
    def _build_opportunity_network(
        record_id: str, records: list[dict[str, Any]],
        links: list[dict[str, Any]], limit: int,
    ) -> dict[str, Any]:
        """Describe evidence-backed direct and indirect parties around one opportunity."""
        graph = IntelligenceStore._analyze_graph_node(record_id, records, links, limit)
        opportunity = graph["record"]
        if opportunity.get("kind") != "opportunity":
            raise ValueError("record must be an opportunity")
        scored = IntelligenceStore._score_opportunity_record(opportunity)

        def party(item: dict[str, Any], *, direct: bool) -> dict[str, Any]:
            record = item["record"]
            return {
                "record": record,
                "kind": record.get("kind"),
                "relationship": item.get("relation") if direct else None,
                "direction": item.get("direction") if direct else None,
                "direct": direct,
                "via": [] if direct else item.get("via", []),
                "path_relations": [] if direct else item.get("relations", []),
            }

        direct = [party(item, direct=True) for item in graph["neighbors"]]
        indirect = [
            party(item, direct=False)
            for item in graph["second_degree_candidates"]
        ]
        role_order = {
            "company": 0, "supplier": 1, "investor": 2, "customer": 3,
            "person": 4, "product": 5, "tender": 6, "patent": 7,
        }
        sort_key = lambda item: (
            role_order.get(str(item["kind"]), 99),
            str(item["record"].get("name", "")).casefold(),
            str(item["record"].get("record_id", "")),
        )
        direct.sort(key=sort_key)
        indirect.sort(key=sort_key)
        return {
            "opportunity": opportunity,
            "opportunity_score": scored,
            "direct_parties": direct,
            "indirect_candidates": indirect,
            "direct_party_count": len(direct),
            "indirect_candidate_count": len(indirect),
            "relationship_counts": graph["relation_counts"],
            "explanation": (
                "Direct parties have an explicit stored link to the opportunity. "
                "Indirect candidates are reachable through another record and are not "
                "confirmed counterparties. No contact, offer or transaction is initiated."
            ),
        }

    def analyze_opportunity_network(
        self, record_id: str, limit: int = 50
    ) -> dict[str, Any]:
        """Analyze explicitly linked companies and counterparties for a global opportunity."""
        return self._build_opportunity_network(
            record_id, self.list_records(limit=500), self.list_links(limit=500), limit
        )

    def analyze_tenant_opportunity_network(
        self, tenant_id: str, record_id: str, limit: int = 50
    ) -> dict[str, Any]:
        """Analyze an opportunity using only records and links from its tenant."""
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        return self._build_opportunity_network(
            record_id,
            self.list_tenant_records(tenant_id, limit=500),
            self.list_tenant_links(tenant_id, limit=500),
            limit,
        )

    @staticmethod
    def _recommend_opportunity_parties(
        record_id: str, records: list[dict[str, Any]],
        links: list[dict[str, Any]], limit: int,
    ) -> dict[str, Any]:
        """Recommend evidence-matched counterparties without treating similarity as fact."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        by_id = {record["record_id"]: record for record in records}
        opportunity = by_id.get(record_id)
        if opportunity is None:
            raise KeyError("Record not found")
        if opportunity.get("kind") != "opportunity":
            raise ValueError("record must be an opportunity")

        eligible_kinds = {"company", "supplier", "investor", "customer", "person", "product", "tender", "patent"}
        candidates = [
            record for record in records
            if record.get("kind") in eligible_kinds
        ]
        ranked = IntelligenceStore._rank_matches(opportunity, candidates, 100)
        direct_relations: dict[str, list[str]] = {}
        for link in links:
            if link.get("source_id") == record_id:
                direct_relations.setdefault(link["target_id"], []).append(
                    str(link.get("relation", "related"))
                )
            elif link.get("target_id") == record_id:
                direct_relations.setdefault(link["source_id"], []).append(
                    str(link.get("relation", "related"))
                )

        recommendations = []
        for item in ranked:
            candidate = item["record"]
            candidate_id = candidate["record_id"]
            relations = sorted(set(direct_relations.get(candidate_id, [])))
            recommendations.append({
                "record": candidate,
                "kind": candidate.get("kind"),
                "match_score": round(item["score"] * 100, 2),
                "matched_fields": item["matched_fields"],
                "matched_terms": item["matched_terms"],
                "same_kind": item["same_kind"],
                "relationship_status": "already_linked" if relations else "suggested_match",
                "existing_relations": relations,
                "explanation": (
                    "Similarity is based on shared explicit record attributes; "
                    "it is a candidate for review, not a confirmed business relationship."
                ),
            })
        recommendations.sort(key=lambda item: (
            -item["match_score"],
            item["kind"],
            str(item["record"].get("name", "")).casefold(),
            str(item["record"].get("record_id", "")),
        ))
        return {
            "opportunity": opportunity,
            "recommendations": recommendations[:limit],
            "recommendation_count": min(len(recommendations), limit),
            "candidate_count": len(candidates),
            "eligible_kinds": sorted(eligible_kinds),
            "explanation": (
                "Only candidates with at least one shared matching signal are returned. "
                "Scores express attribute similarity, not probability, suitability certification "
                "or a verified willingness to transact. Human review is required."
            ),
        }

    def recommend_opportunity_parties(
        self, record_id: str, limit: int = 20
    ) -> dict[str, Any]:
        """Recommend globally stored counterparties using explicit similarity evidence."""
        return self._recommend_opportunity_parties(
            record_id, self.list_records(limit=500), self.list_links(limit=500), limit
        )

    def recommend_tenant_opportunity_parties(
        self, tenant_id: str, record_id: str, limit: int = 20
    ) -> dict[str, Any]:
        """Recommend counterparties using only the requested tenant's records and links."""
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        return self._recommend_opportunity_parties(
            record_id,
            self.list_tenant_records(tenant_id, limit=500),
            self.list_tenant_links(tenant_id, limit=500),
            limit,
        )

    def register_agent(self, *, agent_id: str, name: str, purpose: str,
                       capabilities: list[str]) -> dict[str, Any]:
        if not agent_id.strip() or not name.strip():
            raise ValueError("agent_id and name must not be empty")
        with self._connect() as db:
            db.execute("""INSERT INTO intelligence_agents
                (agent_id,name,purpose,capabilities,enabled,created_at) VALUES (?,?,?,?,0,?)
                ON CONFLICT(agent_id) DO UPDATE SET name=excluded.name,purpose=excluded.purpose,
                capabilities=excluded.capabilities""",
                (agent_id,name,purpose,json.dumps(sorted(set(capabilities))),self._now()))
        return next(a for a in self.list_agents() if a["agent_id"] == agent_id)

    def list_agents(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM intelligence_agents WHERE tenant_id IS NULL ORDER BY name").fetchall()
        result=[]
        for row in rows:
            item=dict(row); item["capabilities"]=json.loads(item["capabilities"]); item["enabled"]=bool(item["enabled"]); result.append(item)
        return result

    def set_agent_enabled(self, agent_id: str, enabled: bool) -> dict[str, Any]:
        with self._connect() as db:
            cur=db.execute("UPDATE intelligence_agents SET enabled=? WHERE agent_id=? AND tenant_id IS NULL",(int(enabled),agent_id))
            if cur.rowcount != 1: raise KeyError("Agent not found")
        return next(a for a in self.list_agents() if a["agent_id"] == agent_id)

    def request_approval(self, action: str, payload: dict[str, Any], requested_by: str) -> dict[str, Any]:
        if not action.strip() or not requested_by.strip():
            raise ValueError("action and requested_by must not be empty")
        approval_id, now = str(uuid4()), self._now()
        with self._connect() as db:
            db.execute("""INSERT INTO intelligence_approvals
                (approval_id,action,payload,status,requested_by,created_at)
                VALUES (?,?,?,'pending',?,?)""",
                (approval_id,action,json.dumps(payload,sort_keys=True),requested_by,now))
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row=db.execute("SELECT * FROM intelligence_approvals WHERE approval_id=? AND tenant_id IS NULL",(approval_id,)).fetchone()
        if not row: return None
        item=dict(row); item["payload"]=json.loads(item["payload"]); return item

    def list_approvals(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows=db.execute("SELECT approval_id FROM intelligence_approvals WHERE tenant_id IS NULL AND (? IS NULL OR status=?) ORDER BY created_at DESC LIMIT ?",(status,status,limit)).fetchall()
        return [self.get_approval(row["approval_id"]) for row in rows]  # type: ignore[misc]

    def decide_approval(self, approval_id: str, decision: str, decided_by: str, note: str = "") -> dict[str, Any]:
        if decision not in {"approved","rejected"} or not decided_by.strip():
            raise ValueError("decision must be approved/rejected and decided_by is required")
        with self._connect() as db:
            cur=db.execute("""UPDATE intelligence_approvals SET status=?,decided_by=?,decision_note=?,decided_at=?
                WHERE approval_id=? AND tenant_id IS NULL AND status='pending'""",(decision,decided_by,note,self._now(),approval_id))
            if cur.rowcount != 1:
                if db.execute("SELECT 1 FROM intelligence_approvals WHERE approval_id=? AND tenant_id IS NULL",(approval_id,)).fetchone() is None:
                    raise KeyError("Approval not found")
                raise ValueError("Approval is no longer pending")
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def record_event(self, event_type: str, subject: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        if not event_type.strip() or not subject.strip():
            raise ValueError("event_type and subject must not be empty")
        event={"event_id":str(uuid4()),"event_type":event_type,"subject":subject,
               "details":details or {},"occurred_at":self._now()}
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_events(event_id,event_type,subject,details,occurred_at,tenant_id) VALUES (?,?,?,?,?,NULL)",
                (event["event_id"],event_type,subject,json.dumps(details or {},sort_keys=True),event["occurred_at"]))
        return event

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM intelligence_events WHERE event_id=? AND tenant_id IS NULL", (event_id,)).fetchone()
        if row is None:
            return None
        return {"event_id": row["event_id"], "event_type": row["event_type"], "subject": row["subject"],
                "details": json.loads(row["details"]), "occurred_at": row["occurred_at"]}

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500: raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows=db.execute("SELECT * FROM intelligence_events WHERE tenant_id IS NULL ORDER BY occurred_at DESC LIMIT ?",(limit,)).fetchall()
        return [{"event_id":r["event_id"],"event_type":r["event_type"],"subject":r["subject"],
                 "details":json.loads(r["details"]),"occurred_at":r["occurred_at"]} for r in rows]


    def record_signal_review(self, event_id: str, decision: str, rationale: str,
                             evidence_event_ids: list[str], reviewer_id: str,
                             tenant_id: str | None = None) -> dict[str, Any]:
        """Append a human review decision; never overwrite prior decisions or source events."""
        allowed = {"under_review", "supported", "disputed", "rejected"}
        if decision not in allowed:
            raise ValueError("decision must be under_review, supported, disputed or rejected")
        if not rationale.strip() or len(rationale) > 5000 or not reviewer_id.strip():
            raise ValueError("a reviewer identity and rationale (up to 5000 characters) are required")
        if len(evidence_event_ids) > 50 or len(set(evidence_event_ids)) != len(evidence_event_ids):
            raise ValueError("evidence_event_ids must contain at most 50 unique IDs")
        if event_id in evidence_event_ids:
            raise ValueError("a signal cannot be used as evidence for itself")
        scope = tenant_id.strip() if tenant_id is not None else None
        now, review_id = self._now(), str(uuid4())
        with self._connect() as db:
            scope_clause = "tenant_id IS NULL" if scope is None else "tenant_id=?"
            scope_args: tuple[Any, ...] = () if scope is None else (scope,)
            target = db.execute(
                f"SELECT event_id,event_type FROM intelligence_events WHERE event_id=? AND {scope_clause}",
                (event_id, *scope_args),
            ).fetchone()
            if target is None or target["event_type"] != "market.signal":
                raise KeyError("Market signal not found in this scope")
            current = db.execute(
                f"SELECT decision FROM intelligence_signal_reviews WHERE event_id=? AND {scope_clause} ORDER BY created_at DESC, review_id DESC LIMIT 1",
                (event_id, *scope_args),
            ).fetchone()
            previous = current["decision"] if current else "unverified"
            transitions = {
                "unverified": {"under_review"},
                "under_review": {"under_review", "supported", "disputed", "rejected"},
                "supported": {"under_review"},
                "disputed": {"under_review"},
                "rejected": {"under_review"},
            }
            if decision not in transitions[previous]:
                raise ValueError(f"invalid review transition: {previous} -> {decision}")
            if evidence_event_ids:
                placeholders = ",".join("?" for _ in evidence_event_ids)
                evidence_rows = db.execute(
                    f"SELECT event_id FROM intelligence_events WHERE event_type='market.signal' AND {scope_clause} AND event_id IN ({placeholders})",
                    (*scope_args, *evidence_event_ids),
                ).fetchall()
                if {row["event_id"] for row in evidence_rows} != set(evidence_event_ids):
                    raise KeyError("One or more evidence signals are unavailable in this scope")
            db.execute(
                "INSERT INTO intelligence_signal_reviews(review_id,event_id,tenant_id,decision,rationale,evidence_event_ids,reviewer_id,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (review_id, event_id, scope, decision, rationale.strip(),
                 json.dumps(evidence_event_ids, separators=(",", ":")), reviewer_id.strip(), now),
            )
        return {
            "review_id": review_id, "event_id": event_id, "tenant_id": scope,
            "decision": decision, "rationale": rationale.strip(),
            "evidence_event_ids": evidence_event_ids, "reviewer_id": reviewer_id.strip(),
            "created_at": now, "history_is_append_only": True,
        }

    def list_signal_reviews(self, event_id: str, tenant_id: str | None = None) -> list[dict[str, Any]]:
        scope = tenant_id.strip() if tenant_id is not None else None
        with self._connect() as db:
            scope_clause = "tenant_id IS NULL" if scope is None else "tenant_id=?"
            args: tuple[Any, ...] = (event_id,) if scope is None else (event_id, scope)
            rows = db.execute(
                f"SELECT * FROM intelligence_signal_reviews WHERE event_id=? AND {scope_clause} ORDER BY created_at, review_id",
                args,
            ).fetchall()
        return [{
            "review_id": row["review_id"], "event_id": row["event_id"],
            "tenant_id": row["tenant_id"], "decision": row["decision"],
            "rationale": row["rationale"],
            "evidence_event_ids": json.loads(row["evidence_event_ids"]),
            "reviewer_id": row["reviewer_id"], "created_at": row["created_at"],
        } for row in rows]

    # Tenant-scoped methods: legacy records with tenant_id=NULL stay invisible here.
    def create_tenant_record(self, *, tenant_id: str, kind: str, name: str,
                             description: str = "", attributes: dict[str, Any] | None = None,
                             source: str = "manual") -> dict[str, Any]:
        if not tenant_id.strip() or kind not in self.KINDS or not name.strip() or not source.strip():
            raise ValueError("valid tenant_id, kind, name and source are required")
        record_id, now = str(uuid4()), self._now()
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_records(record_id,kind,name,description,attributes,source,created_at,tenant_id) VALUES (?,?,?,?,?,?,?,?)",
                (record_id,kind,name.strip(),description,json.dumps(attributes or {},sort_keys=True),source.strip(),now,tenant_id))
        return self.get_tenant_record(tenant_id, record_id)  # type: ignore[return-value]

    def get_tenant_record(self, tenant_id: str, record_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row=db.execute("SELECT * FROM intelligence_records WHERE record_id=? AND tenant_id=?",(record_id,tenant_id)).fetchone()
        return self._record(row) if row else None

    def list_tenant_records(self, tenant_id: str, *, kind: str | None = None, query: str = "", limit: int = 100) -> list[dict[str, Any]]:
        if not tenant_id.strip() or not 1 <= limit <= 500:
            raise ValueError("tenant_id and valid limit are required")
        sql="SELECT * FROM intelligence_records WHERE tenant_id=?"
        args: list[Any]=[tenant_id]
        if kind:
            sql+=" AND kind=?"; args.append(kind)
        if query.strip():
            sql+=" AND (name LIKE ? OR description LIKE ? OR attributes LIKE ?)"
            term=f"%{query.strip()}%"; args.extend([term,term,term])
        sql+=" ORDER BY created_at DESC LIMIT ?"; args.append(limit)
        with self._connect() as db:
            return [self._record(row) for row in db.execute(sql,args).fetchall()]

    def link_tenant_records(self, tenant_id: str, source_id: str, target_id: str, relation: str) -> dict[str, Any]:
        if not tenant_id.strip() or source_id==target_id or not relation.strip():
            raise ValueError("tenant, distinct records and relation are required")
        with self._connect() as db:
            ids={row["record_id"] for row in db.execute(
                "SELECT record_id FROM intelligence_records WHERE tenant_id=? AND record_id IN (?,?)",
                (tenant_id,source_id,target_id))}
            if ids!={source_id,target_id}:
                raise KeyError("Both records must belong to this organization")
            db.execute("INSERT OR IGNORE INTO intelligence_links(source_id,target_id,relation,created_at,tenant_id) VALUES (?,?,?,?,?)",
                (source_id,target_id,relation.strip(),self._now(),tenant_id))
        return {"source_id":source_id,"target_id":target_id,"relation":relation.strip(),"tenant_id":tenant_id}

    def list_tenant_links(self, tenant_id: str, record_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        if not tenant_id.strip() or not 1 <= limit <= 500:
            raise ValueError("tenant_id and valid limit are required")
        with self._connect() as db:
            if record_id:
                rows=db.execute("SELECT * FROM intelligence_links WHERE tenant_id=? AND (source_id=? OR target_id=?) ORDER BY created_at DESC LIMIT ?",
                    (tenant_id,record_id,record_id,limit)).fetchall()
            else:
                rows=db.execute("SELECT * FROM intelligence_links WHERE tenant_id=? ORDER BY created_at DESC LIMIT ?",
                    (tenant_id,limit)).fetchall()
        return [dict(row) for row in rows]


    def discover_tenant_ranked(
        self, tenant_id: str, query: str, kind: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        if not query or not query.strip():
            raise ValueError("discovery query must not be empty")
        return self._rank_discovery_records(
            query, self.list_tenant_records(tenant_id, kind=kind, limit=500), limit
        )

    def discover_tenant(
        self, tenant_id: str, query: str, kind: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        return [
            item["record"]
            for item in self.discover_tenant_ranked(tenant_id, query, kind, limit)
        ]

    def match_tenant(self, tenant_id: str, record_id: str, limit: int = 20) -> list[dict[str, Any]]:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        source = self.get_tenant_record(tenant_id, record_id)
        if source is None:
            raise KeyError("Record not found")
        return self._rank_matches(source, self.list_tenant_records(tenant_id, limit=500), limit)

    def analyze_tenant_graph(self, tenant_id: str, record_id: str,
                             limit: int = 50) -> dict[str, Any]:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        return self._analyze_graph_node(
            record_id, self.list_tenant_records(tenant_id, limit=500),
            self.list_tenant_links(tenant_id, limit=500), limit
        )

    def register_tenant_agent(self, tenant_id: str, *, agent_id: str, name: str, purpose: str, capabilities: list[str]) -> dict[str, Any]:
        if not tenant_id.strip() or not agent_id.strip() or not name.strip(): raise ValueError("tenant, agent_id and name are required")
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_agents(agent_id,name,purpose,capabilities,enabled,created_at,tenant_id) VALUES (?,?,?,?,0,?,?) ON CONFLICT(agent_id) DO UPDATE SET name=excluded.name,purpose=excluded.purpose,capabilities=excluded.capabilities WHERE intelligence_agents.tenant_id=excluded.tenant_id",
                (tenant_id + "::" + agent_id,name,purpose,json.dumps(sorted(set(capabilities))),self._now(),tenant_id))
        return self.get_tenant_agent(tenant_id,agent_id)  # type: ignore[return-value]

    def get_tenant_agent(self, tenant_id: str, agent_id: str) -> dict[str, Any] | None:
        with self._connect() as db: row=db.execute("SELECT * FROM intelligence_agents WHERE tenant_id=? AND agent_id=?",(tenant_id,tenant_id + "::" + agent_id)).fetchone()
        if row is None:return None
        item=dict(row);item["agent_id"]=item["agent_id"].split("::",1)[-1];item["capabilities"]=json.loads(item["capabilities"]);item["enabled"]=bool(item["enabled"]);return item

    def list_tenant_agents(self, tenant_id: str) -> list[dict[str, Any]]:
        with self._connect() as db: rows=db.execute("SELECT * FROM intelligence_agents WHERE tenant_id=? ORDER BY name",(tenant_id,)).fetchall()
        return [{**self._agent_row(row), "agent_id": row["agent_id"].split("::",1)[-1]} for row in rows]

    @staticmethod
    def _agent_row(row: sqlite3.Row) -> dict[str, Any]:
        item=dict(row);item["capabilities"]=json.loads(item["capabilities"]);item["enabled"]=bool(item["enabled"]);return item

    def set_tenant_agent_enabled(self, tenant_id: str, agent_id: str, enabled: bool) -> dict[str, Any]:
        with self._connect() as db:
            cur=db.execute("UPDATE intelligence_agents SET enabled=? WHERE tenant_id=? AND agent_id=?",(int(enabled),tenant_id,tenant_id + "::" + agent_id))
            if cur.rowcount!=1: raise KeyError("Agent not found")
        return self.get_tenant_agent(tenant_id,agent_id)  # type: ignore[return-value]

    def request_tenant_approval(self, tenant_id: str, action: str, payload: dict[str, Any], requested_by: str) -> dict[str, Any]:
        if not tenant_id.strip() or not action.strip() or not requested_by.strip(): raise ValueError("tenant, action and requester are required")
        approval_id,now=str(uuid4()),self._now()
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_approvals(approval_id,action,payload,status,requested_by,created_at,tenant_id) VALUES (?,?,?,'pending',?,?,?)",
                (approval_id,action,json.dumps(payload,sort_keys=True),requested_by,now,tenant_id))
        return self.get_tenant_approval(tenant_id,approval_id)  # type: ignore[return-value]

    def get_tenant_approval(self, tenant_id: str, approval_id: str) -> dict[str, Any] | None:
        with self._connect() as db: row=db.execute("SELECT * FROM intelligence_approvals WHERE tenant_id=? AND approval_id=?",(tenant_id,approval_id)).fetchone()
        if not row:return None
        item=dict(row);item["payload"]=json.loads(item["payload"]);return item

    def list_tenant_approvals(self, tenant_id: str, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not 1<=limit<=500: raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows=db.execute("SELECT * FROM intelligence_approvals WHERE tenant_id=? AND (? IS NULL OR status=?) ORDER BY created_at DESC LIMIT ?",(tenant_id,status,status,limit)).fetchall()
        return [{**dict(r),"payload":json.loads(r["payload"])} for r in rows]

    def decide_tenant_approval(self, tenant_id: str, approval_id: str, decision: str, decided_by: str, note: str = "") -> dict[str, Any]:
        if decision not in {"approved","rejected"} or not decided_by.strip(): raise ValueError("invalid decision or actor")
        with self._connect() as db:
            cur=db.execute("UPDATE intelligence_approvals SET status=?,decided_by=?,decision_note=?,decided_at=? WHERE tenant_id=? AND approval_id=? AND status='pending'",
                (decision,decided_by,note,self._now(),tenant_id,approval_id))
            if cur.rowcount!=1:
                if db.execute("SELECT 1 FROM intelligence_approvals WHERE tenant_id=? AND approval_id=?",(tenant_id,approval_id)).fetchone() is None: raise KeyError("Approval not found")
                raise ValueError("Approval is no longer pending")
        return self.get_tenant_approval(tenant_id,approval_id)  # type: ignore[return-value]

    def record_tenant_event(self, tenant_id: str, event_type: str, subject: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        if not tenant_id.strip() or not event_type.strip() or not subject.strip(): raise ValueError("tenant, event type and subject are required")
        event={"event_id":str(uuid4()),"event_type":event_type,"subject":subject,"details":details or {},"occurred_at":self._now()}
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_events(event_id,event_type,subject,details,occurred_at,tenant_id) VALUES (?,?,?,?,?,?)",
                (event["event_id"],event_type,subject,json.dumps(details or {},sort_keys=True),event["occurred_at"],tenant_id))
        return event

    def get_tenant_event(self, tenant_id: str, event_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM intelligence_events WHERE event_id=? AND tenant_id=?", (event_id, tenant_id)).fetchone()
        if row is None:
            return None
        return {"event_id": row["event_id"], "event_type": row["event_type"], "subject": row["subject"],
                "details": json.loads(row["details"]), "occurred_at": row["occurred_at"]}

    def list_tenant_events(self, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not 1<=limit<=500: raise ValueError("limit must be between 1 and 500")
        with self._connect() as db: rows=db.execute("SELECT * FROM intelligence_events WHERE tenant_id=? ORDER BY occurred_at DESC LIMIT ?",(tenant_id,limit)).fetchall()
        return [{"event_id":r["event_id"],"event_type":r["event_type"],"subject":r["subject"],"details":json.loads(r["details"]),"occurred_at":r["occurred_at"]} for r in rows]

