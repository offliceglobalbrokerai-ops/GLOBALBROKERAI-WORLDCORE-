"""Policy-driven pre-execution trust decisions for plugin workloads.

The gate chooses a minimum isolation profile from workload trust and data
classification, enforces capability/network policy, and fingerprints its
decision. The external launcher remains responsible for enforcing the selected
profile; this module does not create an OS isolation boundary itself.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Iterable


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")

_PROFILES = {"process": 0, "gvisor": 1, "microvm": 2}
_TRUST = {"untrusted": 0, "verified": 1, "trusted": 2}
_DATA = {"public": 0, "internal": 1, "confidential": 2, "regulated": 3}


class ExecutionPolicyError(ValueError):
    """Raised when an execution request is malformed or violates policy."""


@dataclass(frozen=True)
class ExecutionContext:
    """Immutable security-relevant facts supplied by the trusted control plane."""

    plugin_id: str
    tenant_id: str
    artifact_sha256: str
    trust_level: str
    data_classification: str
    requested_capabilities: tuple[str, ...] = ()
    network_access: bool = False

    def __post_init__(self) -> None:
        for name in ("plugin_id", "tenant_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise ValueError(f"{name} must be a canonical non-empty identifier")
        if not isinstance(self.artifact_sha256, str) or not _SHA256.fullmatch(self.artifact_sha256):
            raise ValueError("artifact_sha256 must be a lowercase SHA-256 digest")
        if self.trust_level not in _TRUST:
            raise ValueError("trust_level must be untrusted, verified or trusted")
        if self.data_classification not in _DATA:
            raise ValueError("unsupported data_classification")
        if (
            isinstance(self.requested_capabilities, (str, bytes))
            or not isinstance(self.requested_capabilities, tuple)
            or len(set(self.requested_capabilities)) != len(self.requested_capabilities)
            or any(not isinstance(item, str) or not _ID.fullmatch(item)
                   for item in self.requested_capabilities)
        ):
            raise ValueError("requested_capabilities must be a tuple of unique identifiers")
        if not isinstance(self.network_access, bool):
            raise ValueError("network_access must be a boolean")


class ExecutionTrustGate:
    """Fail-closed policy evaluator that emits a content-addressed decision."""

    def __init__(
        self,
        *,
        supported_profiles: Iterable[str] = ("process", "gvisor", "microvm"),
        allowed_capabilities: Iterable[str] = (),
        allow_network: bool = False,
        policy_version: str = "1.0.0",
    ) -> None:
        profiles = frozenset(supported_profiles)
        if not profiles or not profiles <= _PROFILES.keys():
            raise ValueError("supported_profiles must contain known isolation profiles")
        capabilities = frozenset(allowed_capabilities)
        if any(not isinstance(item, str) or not _ID.fullmatch(item) for item in capabilities):
            raise ValueError("allowed_capabilities must contain canonical identifiers")
        if not isinstance(allow_network, bool):
            raise ValueError("allow_network must be a boolean")
        if not isinstance(policy_version, str) or not _ID.fullmatch(policy_version):
            raise ValueError("policy_version must be a canonical identifier")
        self.supported_profiles = profiles
        self.allowed_capabilities = capabilities
        self.allow_network = allow_network
        self.policy_version = policy_version

    def evaluate(self, context: ExecutionContext) -> dict[str, object]:
        if not isinstance(context, ExecutionContext):
            raise TypeError("context must be an ExecutionContext")

        risk = max(
            _TRUST["untrusted"] - _TRUST[context.trust_level],
            _DATA[context.data_classification],
        )
        if context.trust_level == "untrusted" or context.data_classification in {
            "confidential", "regulated"
        }:
            required_profile = "microvm"
        elif context.trust_level == "verified" or context.data_classification == "internal":
            required_profile = "gvisor"
        else:
            required_profile = "process"

        blockers: list[str] = []
        if required_profile not in self.supported_profiles:
            blockers.append("required_isolation_profile_unavailable")
        denied_capabilities = sorted(
            set(context.requested_capabilities) - self.allowed_capabilities
        )
        if denied_capabilities:
            blockers.append("capability_not_allowed")
        if context.network_access and not self.allow_network:
            blockers.append("network_access_not_allowed")

        approved = not blockers
        body: dict[str, object] = {
            "policy_version": self.policy_version,
            "plugin_id": context.plugin_id,
            "tenant_id": context.tenant_id,
            "artifact_sha256": context.artifact_sha256,
            "trust_level": context.trust_level,
            "data_classification": context.data_classification,
            "requested_capabilities": sorted(context.requested_capabilities),
            "denied_capabilities": denied_capabilities,
            "required_isolation_profile": required_profile,
            "network_mode": "allow" if context.network_access else "deny",
            "approved": approved,
            "status": "approved" if approved else "blocked",
            "blockers": sorted(blockers),
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        body["decision_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return body

    def require_approved(self, context: ExecutionContext) -> dict[str, object]:
        decision = self.evaluate(context)
        if not decision["approved"]:
            raise ExecutionPolicyError(
                "execution denied by trust policy: " + ", ".join(decision["blockers"])
            )
        return decision
