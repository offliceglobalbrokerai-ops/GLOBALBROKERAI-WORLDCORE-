"""Tenant-scoped, preflight-only runtime for AI Orchestrator functions 005–008."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from worldcore.ai_orchestrator_batch_registry import AIOrchestratorBatchRegistry

_MAX_PAYLOAD_BYTES = 1_000_000
_MAX_FIELDS = 64

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

class AIOrchestratorBatchRuntime:
    """Executes bounded local operations; external plugin/tool dispatch is disabled."""
    def __init__(
        self, database_path: str,
        registry: AIOrchestratorBatchRegistry | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.registry = registry or AIOrchestratorBatchRegistry()
        self._lock = RLock()
        self._memory: sqlite3.Connection | None = None
        self._handlers = {}
        parent_ids = (
            "ai_orchestrator.005", "ai_orchestrator.006",
            "ai_orchestrator.007", "ai_orchestrator.008",
        )
        for parent_id in parent_ids:
            self._handlers[parent_id] = {
                group: self._make_domain_handler(parent_id, group)
                for group in range(1, 26)
            }
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ai_orchestrator_batch_records (
                tenant_id TEXT NOT NULL, parent_id TEXT NOT NULL, record_id TEXT NOT NULL,
                record_type TEXT NOT NULL, payload_json TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, parent_id, record_id))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_orch_batch_status
                ON ai_orchestrator_batch_records(tenant_id, parent_id, status)""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_orchestrator_batch_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                parent_id TEXT NOT NULL, function_id TEXT NOT NULL, record_id TEXT,
                operation TEXT NOT NULL, actor TEXT NOT NULL, details_json TEXT NOT NULL,
                created_at TEXT NOT NULL)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_orch_batch_events
                ON ai_orchestrator_batch_events(tenant_id, parent_id, event_id)""")
            db.execute("""CREATE TABLE IF NOT EXISTS ai_orchestrator_memory_terms (
                tenant_id TEXT NOT NULL, record_id TEXT NOT NULL, term TEXT NOT NULL,
                frequency INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, record_id, term))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_ai_orch_memory_terms
                ON ai_orchestrator_memory_terms(tenant_id, term, record_id)""")

    def _connect(self):
        if self.database_path == ":memory:":
            if self._memory is None:
                self._memory = sqlite3.connect(":memory:", timeout=10, check_same_thread=False)
                self._memory.row_factory = sqlite3.Row
            return _Connection(self._memory, close=False, lock=self._lock)
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return _Connection(db, close=True, lock=self._lock)

    def close(self) -> None:
        with self._lock:
            if self._memory is not None:
                self._memory.close()
                self._memory = None

    @staticmethod
    def _validate_tenant(tenant_id: str) -> str:
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("tenant_id must be non-empty text of at most 128 characters")
        return tenant_id.strip()

    @staticmethod
    def _encode(payload: dict[str, Any]) -> str:
        if not isinstance(payload, dict) or len(payload) > _MAX_FIELDS:
            raise ValueError("payload must be an object with at most 64 fields")
        try:
            encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain JSON-compatible values") from exc
        if len(encoded.encode("utf-8")) > _MAX_PAYLOAD_BYTES:
            raise ValueError("payload exceeds 1 MB")
        return encoded

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def _record_event(
        self, db, tenant_id, parent_id, function_id, record_id,
        operation, actor, details,
    ):
        db.execute("""INSERT INTO ai_orchestrator_batch_events
            (tenant_id,parent_id,function_id,record_id,operation,actor,details_json,created_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (tenant_id,parent_id,function_id,record_id,operation,actor,
             self._encode(details),_now()))

    def execute(self, function_id: str, payload: dict[str, Any] | None,
                tenant_id: str) -> dict[str, Any]:
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown AI Orchestrator subfunction")
        tenant = self._validate_tenant(tenant_id)
        data = {} if payload is None else payload
        encoded = self._encode(data)
        if "actor" in data:
            raise ValueError("actor identity is assigned by the trusted OMEGA runtime")
        actor = "omega"
        parent_id = item["parent_function_id"]
        result = self._handlers[parent_id][item["group_number"]](item, data, tenant, actor.strip())
        with self._connect() as db:
            self._record_event(db, tenant, parent_id, function_id,
                result.get("record_id"), item["name"], actor.strip(),
                {"action_index": item["action_index"], "status": result["status"],
                 "external_dispatch": False})
        return {
            "function_id": function_id, "parent_function_id": parent_id,
            "tenant_id": tenant, "domain": item["group"],
            "handler_key": item["handler_key"], "status": result["status"],
            "executed": result["status"] not in {
                "needs_input", "approval_required", "simulated",
                "tool_execution_simulated", "route_recommendation",
                "installation_preflight", "execution_preflight",
                "resource_assignment_prepared", "access_check",
                "context_recommendation",
            },
            "execution_mode": "local_pretest",
            "external_dispatch": False, "result": result,
        }

    def _make_domain_handler(self, parent_id: str, group_number: int):
        """Bind one explicit parent/domain pair; closures retain immutable routing keys."""
        def handler(item, payload, tenant, actor):
            if item["parent_function_id"] != parent_id:
                raise ValueError("Domain handler parent mismatch")
            if item["group_number"] != group_number:
                raise ValueError("Domain handler group mismatch")
            return self._execute_parent_domain(
                parent_id, group_number, item, payload, tenant, actor
            )
        handler.__name__ = f"handle_{parent_id.rsplit('.', 1)[-1]}_domain_{group_number:02d}"
        return handler

    @staticmethod
    def _require_text(payload: dict[str, Any], key: str, maximum: int = 512) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(f"{key} must be non-empty text of at most {maximum} characters")
        return value.strip()

    @staticmethod
    def _require_list(payload: dict[str, Any], key: str, maximum: int = 100) -> list:
        value = payload.get(key)
        if not isinstance(value, list) or len(value) > maximum:
            raise ValueError(f"{key} must be a list with at most {maximum} items")
        return value

    def _parse_datetime(self, payload: dict[str, Any], key: str) -> datetime:
        value = self._require_text(payload, key)
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{key} must be a valid ISO-8601 datetime") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{key} must include an explicit timezone offset")
        return parsed

    def _execute_parent_domain(self, parent_id, group_number, item, payload, tenant, actor):
        """Route each catalog entry through its own main-function domain contract."""
        if parent_id == "ai_orchestrator.005":
            return self._execute_scheduler_domain(group_number, item, payload, tenant, actor)
        if parent_id == "ai_orchestrator.006":
            return self._execute_plugin_router_domain(group_number, item, payload, tenant, actor)
        if parent_id == "ai_orchestrator.007":
            return self._execute_memory_domain(group_number, item, payload, tenant, actor)
        if parent_id == "ai_orchestrator.008":
            return self._execute_tool_execution_domain(group_number, item, payload, tenant, actor)
        raise ValueError("No parent domain contract is registered")

    def _execute_scheduler_domain(self, group, item, payload, tenant, actor):
        action = item["action_index"]
        if action == 1:
            if group == 4:
                start = self._parse_datetime(payload, "start_at")
                end = self._parse_datetime(payload, "end_at")
                if end <= start:
                    raise ValueError("end_at must be later than start_at")
            elif group == 5:
                self._require_list(payload, "dependencies")
            elif group in (6, 7, 13):
                self._require_text(payload, "resource_id")
            elif group in (8, 16):
                self._require_text(payload, "schedule")
            elif group in (9, 19):
                self._require_text(payload, "due_at")
            else:
                self._require_text(payload, "title")
            return {"status": "validated", "domain": item["group"], "valid": True}
        if action == 6:
            scheduled_at = self._require_text(payload, "scheduled_at")
            parsed_schedule = datetime.fromisoformat(scheduled_at)
            if parsed_schedule.tzinfo is None or parsed_schedule.utcoffset() is None:
                raise ValueError("scheduled_at must include an explicit timezone offset")
            record_id = self._require_text(payload, "record_id", 128)
            with self._connect() as db:
                row = db.execute(
                    "SELECT payload_json FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                    (tenant, "ai_orchestrator.005", item["group"], record_id),
                ).fetchone()
                if row is None:
                    raise KeyError("Scheduled task not found in this tenant and domain")
                body = json.loads(row["payload_json"])
                body["scheduled_at"] = scheduled_at
                db.execute(
                    "UPDATE ai_orchestrator_batch_records SET payload_json=?,updated_at=? "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                    (self._encode(body), _now(), tenant, "ai_orchestrator.005",
                     item["group"], record_id),
                )
            return self._execute_common_record_operation(item, payload, tenant, actor)
        if action == 10:
            due = self._parse_datetime(payload, "due_at")
            return {"status": "deadline_checked", "is_overdue": due < datetime.now(due.tzinfo),
                    "due_at": due.isoformat()}
        if action == 11:
            resource = self._require_text(payload, "resource_id")
            return {"status": "resource_assignment_prepared", "resource_id": resource,
                    "committed": False}
        if action == 12:
            dependencies = self._require_list(payload, "dependencies")
            if any(not isinstance(value, str) or not value.strip() for value in dependencies):
                raise ValueError("dependencies must contain non-empty record IDs")
            missing = []
            if dependencies:
                placeholders = ",".join("?" for _ in dependencies)
                with self._connect() as db:
                    rows = db.execute(
                        "SELECT record_id FROM ai_orchestrator_batch_records "
                        f"WHERE tenant_id=? AND parent_id=? AND record_id IN ({placeholders})",
                        (tenant, "ai_orchestrator.005", *dependencies),
                    ).fetchall()
                found = {row["record_id"] for row in rows}
                missing = sorted(set(dependencies) - found)
            return {"status": "dependencies_validated" if not missing else "dependencies_missing",
                    "count": len(dependencies), "missing": missing}
        if action == 13:
            start = self._parse_datetime(payload, "start_at")
            end = self._parse_datetime(payload, "end_at")
            if end <= start:
                raise ValueError("end_at must be later than start_at")
            resource_id = self._require_text(payload, "resource_id")
            with self._connect() as db:
                rows = db.execute(
                    "SELECT record_id,payload_json FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=?",
                    (tenant, "ai_orchestrator.005", "Rezervace prostředků"),
                ).fetchall()
            conflicts = []
            for row in rows:
                existing = json.loads(row["payload_json"])
                if existing.get("resource_id") != resource_id:
                    continue
                try:
                    existing_start = datetime.fromisoformat(existing["start_at"])
                    existing_end = datetime.fromisoformat(existing["end_at"])
                    if (
                        existing_start.tzinfo is None or existing_start.utcoffset() is None
                        or existing_end.tzinfo is None or existing_end.utcoffset() is None
                    ):
                        continue
                except (KeyError, TypeError, ValueError):
                    continue
                if start < existing_end and existing_start < end:
                    conflicts.append(row["record_id"])
            return {"status": "schedule_simulated", "conflict_detected": bool(conflicts),
                    "conflicting_record_ids": conflicts, "external_dispatch": False}
        if action == 17:
            duration = payload.get("duration_minutes", 30)
            if not isinstance(duration, int) or not 1 <= duration <= 1440:
                raise ValueError("duration_minutes must be between 1 and 1440")
            return {"status": "time_window_recommended",
                    "start_at": _now(), "duration_minutes": duration, "committed": False}
        return self._execute_common_record_operation(item, payload, tenant, actor)

    def _execute_plugin_router_domain(self, group, item, payload, tenant, actor):
        action = item["action_index"]
        if action == 1:
            self._require_text(payload, "plugin_id", 128)
            self._require_text(payload, "version", 64)
            capabilities = self._require_list(payload, "capabilities")
            if any(not isinstance(value, str) or not value.strip() for value in capabilities):
                raise ValueError("capabilities must contain non-empty strings")
            return {"status": "manifest_validated", "capability_count": len(capabilities)}
        if action == 2:
            plugin_id = self._require_text(payload, "plugin_id", 128)
            version = self._require_text(payload, "version", 64)
            body = dict(payload.get("data", {}))
            if not isinstance(payload.get("data", {}), dict):
                raise ValueError("data must be an object")
            body.update({"plugin_id": plugin_id, "version": version, "lifecycle": "registered"})
            return self._execute_common_record_operation(
                item, {**payload, "data": body}, tenant, actor
            )
        if action == 6:
            plugin_id = self._require_text(payload, "plugin_id", 128)
            return {"status": "installation_preflight", "plugin_id": plugin_id,
                    "installation_performed": False}
        if action == 10:
            required = payload.get("required_capabilities", [])
            available = payload.get("available_capabilities", [])
            if (
                not isinstance(required, list) or not isinstance(available, list)
                or any(not isinstance(value, str) for value in required + available)
            ):
                raise ValueError("capability declarations must be lists of strings")
            missing = sorted(set(required) - set(available))
            return {"status": "compatible" if not missing else "incompatible",
                    "missing_capabilities": missing}
        if action == 11:
            provider = self._require_text(payload, "provider_id", 128)
            return {"status": "provider_assignment_prepared", "provider_id": provider,
                    "committed": False}
        if action == 13:
            candidates = self._require_list(payload, "candidates", 50)
            required = payload.get("required_capabilities", [])
            if not isinstance(required, list):
                raise ValueError("required_capabilities must be a list")
            if any(not isinstance(value, str) for value in required):
                raise ValueError("required_capabilities must contain strings")
            valid = []
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    raise ValueError("each provider candidate must be an object")
                provider_id = candidate.get("provider_id")
                capabilities = candidate.get("capabilities", [])
                priority = candidate.get("priority", 0)
                if (
                    not isinstance(provider_id, str) or not provider_id.strip()
                    or not isinstance(capabilities, list)
                    or any(not isinstance(value, str) for value in capabilities)
                    or not isinstance(priority, int) or isinstance(priority, bool)
                ):
                    raise ValueError(
                        "provider candidate has invalid identity, capabilities or priority"
                    )
                if (
                    candidate.get("health", "unknown") == "healthy"
                    and set(required).issubset(set(capabilities))
                ):
                    valid.append(candidate)
            valid.sort(
                key=lambda candidate: (
                    -candidate.get("priority", 0), candidate["provider_id"],
                )
            )
            selected = valid[0]["provider_id"] if valid else None
            return {"status": "route_simulated", "candidate_count": len(valid),
                    "recommended_provider": selected, "selected_provider": None,
                    "external_dispatch": False}
        if action == 16:
            return {"status": "approval_required", "authorized": False,
                    "permission_granted": False, "external_dispatch": False}
        if action == 17:
            candidates = self._require_list(payload, "candidates", 50)
            return {"status": "route_recommendation", "candidate_count": len(candidates),
                    "selected": False, "external_dispatch": False}
        return self._execute_common_record_operation(item, payload, tenant, actor)

    @staticmethod
    def _memory_terms(content: str, tags: list[str]) -> dict[str, int]:
        text = content + " " + " ".join(tags)
        terms = re.findall(r"[\w-]{2,}", text.casefold(), flags=re.UNICODE)
        frequencies: dict[str, int] = {}
        for term in terms:
            frequencies[term] = frequencies.get(term, 0) + 1
        return frequencies

    def _index_memory_record(self, record_id: str, tenant: str, body: dict[str, Any]) -> int:
        content = body.get("content", "")
        tags = body.get("tags", [])
        if not isinstance(content, str) or not isinstance(tags, list):
            raise ValueError("Memory content and tags must be valid before indexing")
        terms = self._memory_terms(content, [tag for tag in tags if isinstance(tag, str)])
        with self._connect() as db:
            db.execute(
                "DELETE FROM ai_orchestrator_memory_terms WHERE tenant_id=? AND record_id=?",
                (tenant, record_id),
            )
            db.executemany(
                "INSERT INTO ai_orchestrator_memory_terms "
                "(tenant_id,record_id,term,frequency) VALUES (?,?,?,?)",
                [(tenant, record_id, term, frequency) for term, frequency in terms.items()],
            )
        return len(terms)

    def _execute_memory_domain(self, group, item, payload, tenant, actor):
        action = item["action_index"]
        if action == 1:
            content = self._require_text(payload, "content", 100_000)
            if group == 16:
                self._require_text(payload, "source")
            if group == 17:
                confidence = payload.get("confidence")
                if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
                    raise ValueError("confidence must be between 0 and 1")
            return {"status": "memory_validated", "content_length": len(content)}
        if action == 2:
            content = self._require_text(payload, "content", 100_000)
            tags = payload.get("tags", [])
            if not isinstance(tags, list) or len(tags) > 100:
                raise ValueError("tags must be a list of at most 100 values")
            body = dict(payload.get("data", {}))
            if not isinstance(payload.get("data", {}), dict):
                raise ValueError("data must be an object")
            body.update({"content": content, "tags": tags, "source": payload.get("source"),
                         "confidence": payload.get("confidence", 1.0)})
            created = self._execute_common_record_operation(
                item, {**payload, "data": body}, tenant, actor
            )
            indexed = self._index_memory_record(created["record_id"], tenant, body)
            return {**created, "indexed_terms": indexed}
        if action == 6:
            record_id = self._require_text(payload, "record_id", 128)
            with self._connect() as db:
                row = db.execute(
                    "SELECT payload_json FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                    (tenant, "ai_orchestrator.007", item["group"], record_id),
                ).fetchone()
            if row is None:
                raise KeyError("Memory record not found in this tenant and domain")
            indexed = self._index_memory_record(record_id, tenant, json.loads(row["payload_json"]))
            return {"status": "memory_indexed", "record_id": record_id,
                    "indexed_terms": indexed}
        if action in (7, 8, 9):
            record_id = self._require_text(payload, "record_id", 128)
            transitions = {
                7: ({"registered", "active", "paused"}, "archived"),
                8: ({"archived"}, "active"),
                9: ({"registered", "active", "paused", "archived"}, "deleted"),
            }
            allowed_from, new_state = transitions[action]
            with self._connect() as db:
                row = db.execute(
                    "SELECT status FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                    (tenant, "ai_orchestrator.007", item["group"], record_id),
                ).fetchone()
                if row is None:
                    raise KeyError("Memory record not found in this tenant and domain")
                if row["status"] not in allowed_from:
                    raise ValueError(
                        f"Invalid memory lifecycle transition: {row['status']} -> {new_state}"
                    )
                if action == 9:
                    db.execute(
                        "UPDATE ai_orchestrator_batch_records "
                        "SET payload_json='{}',status='deleted',updated_at=? "
                        "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                        (_now(), tenant, "ai_orchestrator.007", item["group"], record_id),
                    )
                    db.execute(
                        "DELETE FROM ai_orchestrator_memory_terms "
                        "WHERE tenant_id=? AND record_id=?",
                        (tenant, record_id),
                    )
                else:
                    db.execute(
                        "UPDATE ai_orchestrator_batch_records SET status=?,updated_at=? "
                        "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                        (
                            new_state, _now(), tenant, "ai_orchestrator.007",
                            item["group"], record_id,
                        ),
                    )
            return {"status": new_state, "record_id": record_id}
        if action == 5:
            record_id = self._require_text(payload, "record_id", 128)
            updated = self._execute_common_record_operation(item, payload, tenant, actor)
            with self._connect() as db:
                row = db.execute(
                    "SELECT payload_json FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? AND record_id=?",
                    (tenant, "ai_orchestrator.007", item["group"], record_id),
                ).fetchone()
            if row is None:
                raise KeyError("Memory record not found after update")
            indexed = self._index_memory_record(record_id, tenant, json.loads(row["payload_json"]))
            return {**updated, "indexed_terms": indexed}
        if action == 10:
            source = self._require_text(payload, "source")
            return {"status": "provenance_checked", "source": source,
                    "verified": bool(payload.get("source_verified", False))}
        if action == 11:
            related = self._require_list(payload, "related_record_ids")
            if any(not isinstance(value, str) or not value for value in related):
                raise ValueError("related_record_ids must contain non-empty strings")
            return {"status": "knowledge_links_prepared", "link_count": len(related)}
        if action == 12:
            query = self._require_text(payload, "query", 2048).casefold()
            terms = sorted(set(self._memory_terms(query, [])))
            if not terms:
                return {"status": "relevance_evaluated", "matches": []}
            placeholders = ",".join("?" for _ in terms)
            with self._connect() as db:
                rows = db.execute(
                    "SELECT terms.record_id,SUM(terms.frequency) AS score "
                    "FROM ai_orchestrator_memory_terms AS terms "
                    "JOIN ai_orchestrator_batch_records AS records "
                    "ON records.tenant_id=terms.tenant_id AND records.record_id=terms.record_id "
                    "WHERE terms.tenant_id=? AND terms.term IN (" + placeholders + ") "
                    "AND records.parent_id='ai_orchestrator.007' "
                    "AND records.status NOT IN ('archived','deleted') "
                    "GROUP BY terms.record_id ORDER BY score DESC,terms.record_id LIMIT 20",
                    (tenant, *terms),
                ).fetchall()
            return {"status": "relevance_evaluated",
                    "matches": [{"record_id": row["record_id"], "score": row["score"]}
                                for row in rows],
                    "search_mode": "tenant_scoped_lexical_index"}
        if action == 13:
            return {"status": "memory_search_simulated", "executed": False,
                    "semantic_index_available": False}
        if action == 16:
            return {"status": "access_check", "allowed": False,
                    "reason": "trusted_access_policy_not_bound"}
        if action == 17:
            return {"status": "context_recommendation",
                    "recommendation": "retrieve_by_explicit_query", "selected": False}
        return self._execute_common_record_operation(item, payload, tenant, actor)

    def _execute_tool_execution_domain(self, group, item, payload, tenant, actor):
        action = item["action_index"]
        if action == 1:
            tool_id = self._require_text(payload, "tool_id", 128)
            schema = payload.get("input_schema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise ValueError("input_schema must be an object schema")
            return {"status": "tool_request_validated", "tool_id": tool_id}
        if action == 2:
            tool_id = self._require_text(payload, "tool_id", 128)
            schema = payload.get("input_schema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise ValueError("input_schema must be an object schema")
            body = dict(payload.get("data", {}))
            if not isinstance(payload.get("data", {}), dict):
                raise ValueError("data must be an object")
            body.update({"tool_id": tool_id, "input_schema": schema, "lifecycle": "registered"})
            return self._execute_common_record_operation(
                item, {**payload, "data": body}, tenant, actor
            )
        if action == 6:
            tool_id = self._require_text(payload, "tool_id", 128)
            return {"status": "execution_preflight", "tool_id": tool_id,
                    "execution_prepared": True, "execution_started": False}
        if action == 10:
            schema = payload.get("input_schema")
            arguments = payload.get("arguments")
            if not isinstance(schema, dict) or not isinstance(arguments, dict):
                raise ValueError("input_schema and arguments must be objects")
            required = schema.get("required", [])
            properties = schema.get("properties", {})
            if (
                not isinstance(required, list)
                or any(not isinstance(key, str) for key in required)
                or not isinstance(properties, dict)
                or any(not isinstance(key, str) for key in properties)
            ):
                raise ValueError("invalid object schema")
            missing = [key for key in required if key not in arguments]
            unknown = [key for key in arguments if key not in properties]
            type_errors = []
            for key, value in arguments.items():
                definition = properties.get(key)
                if not isinstance(definition, dict):
                    type_errors.append(key)
                    continue
                expected = definition.get("type")
                allowed_types = {"string", "integer", "number", "boolean", "object", "array"}
                if expected not in allowed_types:
                    type_errors.append(key)
                    continue
                enum_values = definition.get("enum")
                if enum_values is not None and not isinstance(enum_values, list):
                    type_errors.append(key)
                    continue
                valid = {
                    "string": lambda item: isinstance(item, str),
                    "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
                    "number": lambda item: (
                        isinstance(item, (int, float)) and not isinstance(item, bool)
                    ),
                    "boolean": lambda item: isinstance(item, bool),
                    "object": lambda item: isinstance(item, dict),
                    "array": lambda item: isinstance(item, list),
                }.get(expected, lambda item: True)(value)
                if not valid or (
                    "enum" in definition and value not in definition["enum"]
                ):
                    type_errors.append(key)
            return {
                "status": "schema_valid" if not missing and not unknown and not type_errors
                else "schema_invalid",
                "missing": missing, "unknown": unknown, "type_errors": type_errors,
            }
        if action == 12:
            return {"status": "policy_evaluated", "allowed": False,
                    "reason": "execution_policy_not_bound", "external_dispatch": False}
        if action == 13:
            return {"status": "tool_execution_simulated", "executed": False,
                    "external_dispatch": False}
        if action == 16:
            return {"status": "approval_required", "authorized": False,
                    "execution_started": False, "external_dispatch": False}
        if action == 17:
            adapters = self._require_list(payload, "adapters", 50)
            return {"status": "adapter_recommendation", "candidate_count": len(adapters),
                    "selected": False}
        return self._execute_common_record_operation(item, payload, tenant, actor)

    def _execute_common_record_operation(self, item, payload, tenant, actor):
        """Shared domain contract; the 25 bound methods preserve explicit dispatch boundaries."""
        parent = item["parent_function_id"]
        action = item["action_index"]
        record_id = payload.get("record_id")
        record_type = item["group"]
        if action == 1:
            self._encode(payload)
            return {"status": "validated", "valid": True, "record_id": record_id}
        if action == 2:
            body = payload.get("data", {})
            encoded = self._encode(body)
            record_id = str(uuid.uuid4())
            now = _now()
            with self._connect() as db:
                db.execute("""INSERT INTO ai_orchestrator_batch_records
                    (tenant_id, parent_id, record_id, record_type, payload_json,
                     status, created_at, updated_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                    (tenant,parent,record_id,record_type,encoded,"registered",now,now))
            return {"status": "created", "record_id": record_id}
        if action in (3, 5, 6, 7, 8, 9, 14, 18, 19):
            if not isinstance(record_id, str) or not record_id:
                return {"status": "needs_input", "required": ["record_id"]}
            with self._connect() as db:
                row = db.execute("""SELECT * FROM ai_orchestrator_batch_records
                    WHERE tenant_id=? AND parent_id=? AND record_id=? AND record_type=?""",
                    (tenant,parent,record_id,record_type)).fetchone()
                if row is None or (row["status"] == "deleted" and action != 18):
                    raise KeyError("Record not found in this tenant and domain")
                if action == 5:
                    body = payload.get("data", {})
                    if not isinstance(body, dict):
                        raise ValueError("data must be an object")
                    current = self._decode(row)["payload"]
                    current.update(body)
                    encoded = self._encode(current)
                    db.execute(
                        """UPDATE ai_orchestrator_batch_records
                           SET payload_json=?, updated_at=?
                        WHERE tenant_id=? AND parent_id=? AND record_id=? AND record_type=?""",
                        (encoded,_now(),tenant,parent,record_id,record_type))
                    return {"status":"updated","record_id":record_id}
                if action == 14:
                    current = self._decode(row)["payload"]
                    current["last_result"] = payload.get("result")
                    current["result_recorded_at"] = _now()
                    encoded = self._encode(current)
                    db.execute(
                        """UPDATE ai_orchestrator_batch_records
                           SET payload_json=?, updated_at=?
                        WHERE tenant_id=? AND parent_id=? AND record_id=? AND record_type=?""",
                        (encoded,_now(),tenant,parent,record_id,record_type))
                    return {"status":"result_recorded","record_id":record_id}
                if action in (6,7,8,9):
                    new_state = {6:"planned",7:"paused",8:"active",9:"cancelled"}[action]
                    allowed = {
                        "registered": {"planned", "paused", "active", "cancelled"},
                        "planned": {"active", "paused", "cancelled"},
                        "paused": {"active", "cancelled"},
                        "active": {"paused", "cancelled"},
                        "cancelled": set(),
                    }
                    if new_state not in allowed.get(row["status"], set()):
                        raise ValueError(
                            f"Invalid status transition: {row['status']} -> {new_state}"
                        )
                    db.execute("""UPDATE ai_orchestrator_batch_records SET status=?,updated_at=?
                        WHERE tenant_id=? AND parent_id=? AND record_id=? AND record_type=?""",
                        (new_state,_now(),tenant,parent,record_id,record_type))
                    return {"status":new_state,"record_id":record_id}
                record = self._decode(row)
                if action == 18:
                    events = db.execute(
                        """SELECT operation, actor, created_at
                           FROM ai_orchestrator_batch_events
                        WHERE tenant_id=? AND parent_id=? AND record_id=? ORDER BY event_id""",
                        (tenant,parent,record_id)).fetchall()
                    return {
                        "status": "history", "record_id": record_id,
                        "events": [dict(x) for x in events],
                    }
                return {"status":"exported" if action == 19 else "retrieved","record":record}
        if action == 4 or action == 15:
            with self._connect() as db:
                rows = db.execute("""SELECT * FROM ai_orchestrator_batch_records
                    WHERE tenant_id=? AND parent_id=? AND record_type=?
                    ORDER BY created_at DESC LIMIT ?""",
                    (
                        tenant, parent, record_type,
                        min(max(int(payload.get("limit", 100)), 1), 500),
                    ),
                ).fetchall()
            if action == 15:
                with self._connect() as db:
                    count = db.execute(
                        "SELECT COUNT(*) FROM ai_orchestrator_batch_records "
                        "WHERE tenant_id=? AND parent_id=? AND record_type=?",
                        (tenant,parent,record_type),
                    ).fetchone()[0]
                return {"status":"metrics","count":count,"domain":record_type}
            return {"status":"listed","records":[self._decode(row) for row in rows]}
        if action == 20:
            with self._connect() as db:
                rows = db.execute(
                    "SELECT status,COUNT(*) AS count FROM ai_orchestrator_batch_records "
                    "WHERE tenant_id=? AND parent_id=? AND record_type=? GROUP BY status",
                    (tenant,parent,record_type),
                ).fetchall()
            return {"status": "domain_status", "domain": record_type,
                    "records_by_status": {row["status"]: row["count"] for row in rows}}
        if action in (10,11,12,13,16,17):
            # Planning, policy, routing, simulation and tool execution are advisory/preflight only.
            if action == 16:
                return {"status":"approval_required","authorized":False,"external_dispatch":False}
            if action == 13:
                return {"status":"simulated","executed":False,"external_dispatch":False}
            if action == 17:
                return {"status":"route_recommendation","selected":False,"external_dispatch":False}
            return {"status":"checked","valid":True,"external_dispatch":False}
        raise ValueError("Unsupported operation index")

class _Connection:
    def __init__(self, connection, close: bool, lock: RLock):
        self.connection, self.close_connection, self.lock = connection, close, lock
    def __enter__(self):
        self.lock.acquire()
        return self.connection
    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None: self.connection.commit()
            else: self.connection.rollback()
            if self.close_connection: self.connection.close()
        finally:
            self.lock.release()
