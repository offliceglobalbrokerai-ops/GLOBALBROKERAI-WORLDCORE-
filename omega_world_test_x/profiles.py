"""Allowlisted OMEGA WORLD TEST X test profiles.

Only repository-owned test modules listed here can be executed by the UI.
"""
from __future__ import annotations

from pathlib import Path

PROFILES: dict[str, dict[str, object]] = {
    "central_brain": {
        "title": "Centrální mozek OMEGA",
        "description": "Samostatná kontrola registru 100 podfunkcí, runtime dispatch a řetězového provádění.",
        "suites": [
            "test_omega_function_registry.py",
            "test_omega_function_runtime.py",
            "test_omega_central_brain_chain.py",
        ],
    },
    "functional": {
        "title": "Funkční testy",
        "description": "Ověření funkcí OMEGA, registrů, runtime mapování a akceptačních požadavků.",
        "suites": [
            "test_omega_world_class_acceptance.py",
            "test_omega_function_registry.py",
            "test_omega_function_runtime.py",
            "test_omega_evidence_function.py",
            "test_omega_decision_function.py",
            "test_omega_governance_function.py",
            "test_omega_execution_function.py",
            "test_omega_workforce_function.py",
            "test_omega_resource_function.py",
            "test_omega_intelligence_runtime.py",
            "test_omega_predictive_function.py",
        ],
    },
    "integration": {
        "title": "Integrační testy",
        "description": "Komunikace mezi centrálním mozkem, evidencí, koordinací a konektory.",
        "suites": [
            "test_omega_central_brain_chain.py",
            "test_omega_integration_evidence_runtime.py",
            "test_omega_coordination.py",
            "test_omega_context.py",
            "test_omega_external_connectors.py",
            "test_omega_world_test_x_api.py",
        ],
    },
    "security": {
        "title": "Bezpečnostní testy",
        "description": "Autorizace, bezpečnost kernelu, izolace tenantů a sandbox pluginů.",
        "suites": [
            "test_server_security.py",
            "test_kernel_hardening.py",
            "test_auth_api.py",
            "test_ai_runtime_authorization.py",
            "test_plugin_archive_security.py",
            "test_plugin_sandbox.py",
            "test_tenant_isolation.py",
            "test_intelligence_tenant_isolation.py",
        ],
    },
    "recovery": {
        "title": "Testy obnovy",
        "description": "Ověření databázové integrity, atomických operací a self-repair.",
        "suites": [
            "test_database.py",
            "test_kernel_atomicity.py",
            "test_kernel_self_repair_patch.py",
        ],
    },
    "regression": {
        "title": "Regresní testy",
        "description": "Opakovaná kontrola hlavních OMEGA funkcí a jejich návazností.",
        "suites": [
            "test_omega.py",
            "test_omega_audit.py",
            "test_omega_central_brain_chain.py",
            "test_omega_context.py",
            "test_omega_coordination.py",
            "test_omega_decision.py",
            "test_omega_decision_function.py",
            "test_omega_evidence_function.py",
            "test_omega_execution_function.py",
            "test_omega_external_connectors.py",
            "test_omega_full_system_validation.py",
            "test_omega_function_registry.py",
            "test_omega_function_runtime.py",
            "test_omega_governance_function.py",
            "test_omega_integration_evidence_runtime.py",
            "test_omega_intelligence_runtime.py",
            "test_omega_main_function_registry.py",
            "test_omega_predictive_function.py",
            "test_omega_resource_function.py",
            "test_omega_workforce_function.py",
            "test_omega_world_class_acceptance.py",
            "test_omega_world_test_x_api.py",
        ],
    },
    "stress": {
        "title": "Zátěžové testy",
        "description": "Omezené souběžné čtení registru OMEGA; lokální měření latence, propustnosti a paměti.",
        "suites": ["test_omega_world_stress.py"],
    },
}


def describe_profiles(tests_dir: Path) -> list[dict[str, object]]:
    """Return profile metadata and only the allowlisted suites present on disk."""
    result = []
    for profile_id, profile in PROFILES.items():
        declared = list(profile["suites"])
        available = [name for name in declared if (tests_dir / str(name)).is_file()]
        result.append({
            "profile_id": profile_id,
            "title": profile["title"],
            "description": profile["description"],
            "declared_suite_count": len(declared),
            "available_suite_count": len(available),
            "ready": bool(available) and len(available) == len(declared),
            "implemented": bool(declared),
            "missing_suites": [name for name in declared if name not in available],
        })
    return result


def suite_paths(profile_id: str, tests_dir: Path) -> list[Path]:
    """Resolve a profile to existing test files without accepting arbitrary paths."""
    profile = PROFILES.get(profile_id)
    if profile is None:
        raise ValueError(f"Unknown OMEGA WORLD TEST X profile: {profile_id}")
    names = list(profile["suites"])
    if not names:
        raise ValueError(f"OMEGA WORLD TEST X profile is not implemented: {profile_id}")
    paths = [tests_dir / str(name) for name in names]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing test suites for {profile_id}: {', '.join(missing)}")
    return paths
