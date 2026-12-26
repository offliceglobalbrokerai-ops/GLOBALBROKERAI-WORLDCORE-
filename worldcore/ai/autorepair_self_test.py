"""Safe self-diagnostic and in-memory self-repair for AI Orchestrator 001.

The runner never edits source files, permissions, databases, tenant data, or
security policy. It can only restore missing in-memory handler bindings from
the canonical catalog. All other failures are reported for manual repair.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from worldcore.ai.central_coordination_catalog import CATALOG


@dataclass(frozen=True)
class Finding:
    subfunction_id: str
    status: str
    issue: str | None = None
    repair: str | None = None


class OrchestratorSelfRepairTest:
    """Audit 500 registered subfunctions and safely restore missing bindings."""

    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    def run(self, *, repair: bool = True) -> dict[str, Any]:
        handlers = self.runtime.capability_runtime.handlers
        original_handlers = dict(handlers)
        findings: list[Finding] = []
        repaired = 0

        catalog_ids = [f"001.{item.sequence:03d}" for item in CATALOG]
        if len(CATALOG) != 500 or len(set(catalog_ids)) != 500:
            return self._report(
                findings=[
                    Finding("001", "FAIL", "Catalog must contain exactly 500 unique IDs")
                ],
                repaired=0,
                repair_enabled=repair,
            )

        definitions = {item.capability_key: item for item in CATALOG}
        expected_keys = set(definitions)
        actual_keys = set(handlers)

        for key in sorted(expected_keys):
            definition = definitions[key]
            subfunction_id = f"001.{definition.sequence:03d}"
            handler = handlers.get(key)

            if callable(handler):
                findings.append(Finding(subfunction_id, "PASS"))
                continue

            if not repair:
                findings.append(
                    Finding(subfunction_id, "FAIL", "Missing or non-callable handler")
                )
                continue

            try:
                # Restore only the in-memory binding from the canonical catalog.
                # This does not alter source code or persistent application data.
                restored = self.runtime.capability_runtime._bind(definition)
                if not callable(restored):
                    raise TypeError("Canonical binder did not return a callable")
                handlers[key] = restored
                if not callable(handlers.get(key)):
                    raise RuntimeError("Handler binding verification failed")
                repaired += 1
                findings.append(
                    Finding(
                        subfunction_id,
                        "REPAIRED",
                        "Missing or non-callable handler",
                        "Restored in-memory handler binding from canonical catalog",
                    )
                )
            except Exception as exc:
                handlers.clear()
                handlers.update(original_handlers)
                findings.append(
                    Finding(
                        subfunction_id,
                        "BLOCKED",
                        f"Safe rebind failed: {type(exc).__name__}: {exc}",
                    )
                )

        # Extra handlers are not deleted automatically; they may be extensions.
        extra_keys = actual_keys - expected_keys
        for key in sorted(extra_keys):
            findings.append(
                Finding("UNKNOWN", "BLOCKED", f"Unexpected handler key: {key}")
            )

        # Verify the canonical, read-only inspect path for every catalog item.
        for definition in CATALOG:
            subfunction_id = f"001.{definition.sequence:03d}"
            try:
                result = self.runtime.execute(
                    subfunction_id,
                    action="inspect",
                    payload={"tenant_id": "orchestrator-self-test"},
                )
                if (
                    result.get("id") != subfunction_id
                    or result.get("capability_key") != definition.capability_key
                ):
                    findings.append(
                        Finding(
                            subfunction_id,
                            "FAIL",
                            "Read-only inspection returned mismatched metadata",
                        )
                    )
            except Exception as exc:
                findings.append(
                    Finding(
                        subfunction_id,
                        "FAIL",
                        f"Read-only inspection failed: {type(exc).__name__}: {exc}",
                    )
                )

        return self._report(
            findings=findings,
            repaired=repaired,
            repair_enabled=repair,
        )

    @staticmethod
    def _report(
        *,
        findings: list[Finding],
        repaired: int,
        repair_enabled: bool,
    ) -> dict[str, Any]:
        counts = {
            status: sum(item.status == status for item in findings)
            for status in ("PASS", "REPAIRED", "FAIL", "BLOCKED")
        }
        return {
            "test": "AI Orchestrator 001 – AutoRepair Self-Test",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "catalog_expected": 500,
            "repair_enabled": repair_enabled,
            "repaired_in_memory_bindings": repaired,
            "counts": counts,
            "overall": (
                "PASS"
                if counts["FAIL"] == 0 and counts["BLOCKED"] == 0
                else "ATTENTION_REQUIRED"
            ),
            "findings": [asdict(item) for item in findings],
            "safety": {
                "source_files_modified": False,
                "database_modified": False,
                "tenant_data_modified": False,
                "permissions_modified": False,
                "security_policy_modified": False,
                "automatic_source_code_repair": False,
            },
        }
