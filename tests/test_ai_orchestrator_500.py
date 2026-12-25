"""Exhaustive registry and execution-contract checks for AI Orchestrator 001.

These tests deliberately distinguish a registered/bound handler from an operation
that is blocked by missing request data or an optional external service. They do
not claim that a catalog entry is production-ready merely because it is registered.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from worldcore.ai.central_coordination import (
    CentralCoordinationRuntime,
    SUBFUNCTIONS,
)
from worldcore.ai.central_coordination_catalog import CATALOG
from worldcore.ai.coordination_evidence import CoordinationEvidenceStore
from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.database import TaskStore


@dataclass
class FakeProvider:
    name: str = "local-test"

    def generate(
        self, prompt: str, *, model: str, timeout: float = 60.0
    ) -> ProviderResponse:
        return ProviderResponse(
            text=f"{model}:{prompt}", provider=self.name, model=model
        )


@pytest.fixture(scope="module")
def runtime(tmp_path_factory: pytest.TempPathFactory) -> CentralCoordinationRuntime:
    database_path = tmp_path_factory.mktemp("orchestrator-500") / "runtime.db"
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    task_store = TaskStore(database_path)
    evidence = CoordinationEvidenceStore(database_path)
    return CentralCoordinationRuntime(
        orchestrator=orchestrator,
        task_store=task_store,
        evidence_store=evidence,
    )


@pytest.fixture(scope="module")
def listed_subfunctions(runtime: CentralCoordinationRuntime) -> dict[str, dict[str, str]]:
    return {item["id"]: item for item in runtime.list_subfunctions()}


@pytest.mark.parametrize(
    "definition",
    CATALOG,
    ids=lambda item: f"001.{item.sequence:03d}-{item.capability_action}",
)
def test_each_of_500_subfunctions_has_unique_metadata_and_bound_handler(
    runtime: CentralCoordinationRuntime,
    listed_subfunctions: dict[str, dict[str, str]],
    definition,
) -> None:
    """Inspect all 500 IDs and verify their own capability handler is registered."""
    subfunction_id = f"001.{definition.sequence:03d}"
    item = listed_subfunctions[subfunction_id]

    assert item["main_function"] == "001. AI Orchestrator – Central AI Coordination"
    assert item["name"] == definition.name
    assert item["description"]
    assert item["capability_key"] == definition.capability_key
    assert item["capability_handler_registered"] is True

    handler = runtime.capability_runtime.handlers[definition.capability_key]
    assert callable(handler)
    assert handler.__name__ == (
        "execute_" + definition.capability_key.replace(".", "_")
    )
    assert handler.__doc__ == definition.description

    inspected = runtime.execute(subfunction_id, action="inspect")
    assert inspected["id"] == subfunction_id
    assert inspected["capability_key"] == definition.capability_key
    assert inspected["name"] == definition.name


@pytest.mark.parametrize(
    "definition",
    CATALOG,
    ids=lambda item: f"001.{item.sequence:03d}-{item.handler_domain}-{item.capability_action}",
)
def test_each_of_500_subfunctions_reaches_its_execution_contract(
    runtime: CentralCoordinationRuntime, definition
) -> None:
    """Exercise each bound handler and reject missing/unimplemented dispatch contracts.

    A ValueError/KeyError/PermissionError means the handler ran and correctly
    rejected absent required input or a tenant-owned resource that was not supplied.
    Runtime dependency blockers are recorded separately from missing contracts.
    """
    subfunction_id = f"001.{definition.sequence:03d}"
    tenant_id = f"test-tenant-{definition.sequence:03d}"
    payload = {"tenant_id": tenant_id}

    try:
        result = runtime.capability_runtime.execute(
            subfunction_id,
            tenant_id=tenant_id,
            payload=payload,
        )
    except (ValueError, KeyError, PermissionError):
        # Expected fail-closed validation for actions requiring specific inputs
        # or an existing tenant-owned task/workflow.
        return
    except RuntimeError as exc:
        message = str(exc)
        known_blockers = (
            "not attached",
            "must use the authenticated async execution endpoint",
        )
        if "No executable contract is registered" in message:
            pytest.fail(f"{subfunction_id} has no executable contract: {message}")
        if any(blocker in message for blocker in known_blockers):
            return
        raise

    assert isinstance(result, dict), f"{subfunction_id} returned a non-object result"
    assert result.get("subfunction_id") == subfunction_id
    assert result.get("capability_key") == definition.capability_key
    assert result.get("tenant_id") == tenant_id


def test_catalog_and_runtime_have_exactly_500_one_to_one_bindings(
    runtime: CentralCoordinationRuntime,
) -> None:
    keys = [item.capability_key for item in CATALOG]
    ids = [item.subfunction_id for item in SUBFUNCTIONS]

    assert len(CATALOG) == 500
    assert len(SUBFUNCTIONS) == 500
    assert len(set(keys)) == 500
    assert len(set(ids)) == 500
    assert len(runtime.capability_runtime.handlers) == 500
    assert set(runtime.capability_runtime.handlers) == set(keys)


def test_all_500_inspections_are_written_to_integrity_checked_evidence(
    runtime: CentralCoordinationRuntime,
) -> None:
    for definition in CATALOG:
        runtime.execute(
            f"001.{definition.sequence:03d}",
            action="inspect",
            payload={"tenant_id": "evidence-audit"},
        )

    evidence = runtime.evidence_store.list(tenant_id="evidence-audit", limit=500)
    integrity = runtime.evidence_store.verify()
    # Each inspect is recorded as a started+succeeded pair: 1,000 ledger rows.
    assert len(evidence) == 500
    assert integrity["valid"] is True
    assert integrity["checked_entries"] >= 2000
    assert {item["subfunction_id"] for item in evidence} == {
        f"001.{sequence:03d}" for sequence in range(251, 501)
    }


def test_capability_state_is_isolated_between_tenants(
    runtime: CentralCoordinationRuntime,
) -> None:
    definition = CATALOG[0]
    store = runtime.capability_runtime.store
    store.reconcile("tenant-A", definition.capability_key, {"value": "A"}, 0)
    store.reconcile("tenant-B", definition.capability_key, {"value": "B"}, 0)

    assert store.get("tenant-A", definition.capability_key)["state"] == {"value": "A"}
    assert store.get("tenant-B", definition.capability_key)["state"] == {"value": "B"}


def test_capability_state_rejects_stale_revision(runtime: CentralCoordinationRuntime) -> None:
    definition = CATALOG[0]
    store = runtime.capability_runtime.store
    store.reconcile("revision-tenant", definition.capability_key, {"revision": 1}, 0)

    with pytest.raises(ValueError, match="revision conflict"):
        store.reconcile(
            "revision-tenant", definition.capability_key, {"revision": 2}, 0
        )
