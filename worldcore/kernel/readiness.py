"""Explicit production-readiness gates for the WORLDCORE kernel.

Core health and production readiness are intentionally separate: a healthy
metadata/control plane does not imply that untrusted plugin code can execute
safely on this host.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

REQUIRED_PRODUCTION_GATES = (
    "host_os_sandbox",
    "linux_namespaces",
    "seccomp_enforcement",
    "filesystem_isolation",
    "network_isolation",
    "cgroups_v2_limits",
    "process_tree_containment",
    "external_audit_checkpoint",
    "independent_security_review",
    "full_test_suite",
)


def evaluate_production_readiness(
    evidence: Mapping[str, Any] | None = None,
    *,
    evidence_verifier: Callable[[str, Mapping[str, Any]], bool] | None = None,
) -> dict[str, object]:
    """Return ready only when every required gate has explicit verified evidence.

    Missing, malformed, or merely configured evidence is never treated as
    verified. A caller-supplied evidence record is only a claim: it is accepted
    only when a trusted, host-controlled verifier validates it. The verifier
    must not be exposed to untrusted API clients. This function does not
    perform OS security checks itself.
    """
    supplied = evidence if isinstance(evidence, Mapping) else {}
    gates: dict[str, dict[str, str]] = {}
    blockers: list[str] = []
    for name in REQUIRED_PRODUCTION_GATES:
        raw = supplied.get(name)
        status = raw.get("status") if isinstance(raw, Mapping) else None
        evidence_fields = ("evidence_ref", "verified_by", "verified_at")
        traceable = isinstance(raw, Mapping) and all(
            isinstance(raw.get(field), str) and raw[field].strip()
            for field in evidence_fields
        )
        verified = False
        reason = "missing_verified_evidence"
        if status == "verified":
            reason = "missing_traceable_evidence"
            if traceable:
                reason = "trusted_verifier_unavailable"
                if evidence_verifier is not None:
                    reason = "trusted_verifier_rejected"
                    try:
                        verified = evidence_verifier(name, raw) is True
                    except Exception:
                        verified = False
        if not verified:
            gates[name] = {"status": "unverified", "reason": reason}
            blockers.append(name)
        else:
            gates[name] = {"status": "verified", "reason": "trusted_verifier_accepted"}
    ready = not blockers
    return {
        "status": "ready" if ready else "not_ready",
        "ready": ready,
        "gates": gates,
        "blockers": blockers,
        "note": (
            "All required production gates have explicit verified evidence."
            if ready
            else "Kernel control-plane health does not certify production security."
        ),
    }
