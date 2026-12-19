"""Fail-closed orchestration joining trust policy, runtime checks and signatures.

The launcher callback is an operator-owned adapter. This pipeline does not
itself create namespaces, configure network policy, or prove that a launcher
obeyed its contract. It verifies selected Linux controls after launch and
signs the resulting evidence.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from worldcore.kernel.cgroup_v2 import CgroupV2Limits
from worldcore.kernel.execution_attestation import ExecutionAttestationSigner
from worldcore.kernel.execution_trust_gate import ExecutionContext, ExecutionTrustGate
from worldcore.kernel.linux_runtime_verifier import LinuxRuntimeVerifier


class TrustedExecutionPipelineError(RuntimeError):
    """Execution was denied, could not be verified, or could not be attested."""


@dataclass(frozen=True)
class LaunchReceipt:
    """Minimum identity returned by a trusted launcher adapter."""

    pid: int
    cgroup_relative_path: str


def _digest_report(report: Mapping[str, Any]) -> dict[str, Any]:
    body = dict(report)
    body.pop("report_sha256", None)
    canonical = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    body["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return body


class TrustedExecutionPipeline:
    """Gate -> operator launcher -> Linux verifier -> Ed25519 attestation.

    launch(decision) must start the workload only after applying the selected
    isolation and network policy, and return its PID and cgroup path.
    stop(pid) must terminate the workload and its descendants.
    """

    def __init__(
        self,
        *,
        trust_gate: ExecutionTrustGate,
        runtime_verifier: LinuxRuntimeVerifier,
        cgroup_limits: CgroupV2Limits,
        attestation_signer: ExecutionAttestationSigner,
        launch: Callable[[Mapping[str, Any]], LaunchReceipt],
        stop: Callable[[int], None],
    ) -> None:
        if not isinstance(trust_gate, ExecutionTrustGate):
            raise TypeError("trust_gate must be an ExecutionTrustGate")
        if not callable(getattr(runtime_verifier, "verify_or_raise", None)):
            raise TypeError("runtime_verifier must provide verify_or_raise()")
        if not isinstance(cgroup_limits, CgroupV2Limits):
            raise TypeError("cgroup_limits must be CgroupV2Limits")
        if not isinstance(attestation_signer, ExecutionAttestationSigner):
            raise TypeError("attestation_signer must be an ExecutionAttestationSigner")
        if not callable(launch) or not callable(stop):
            raise TypeError("launch and stop callbacks are required")
        self._gate = trust_gate
        self._verifier = runtime_verifier
        self._limits = cgroup_limits
        self._signer = attestation_signer
        self._launch = launch
        self._stop = stop

    def execute(self, context: ExecutionContext) -> dict[str, Any]:
        """Run only approved work; terminate it if verification or signing fails."""
        if not isinstance(context, ExecutionContext):
            raise TypeError("context must be an ExecutionContext")
        try:
            decision = self._gate.require_approved(context)
        except Exception as exc:
            raise TrustedExecutionPipelineError("execution denied by trust policy") from exc

        receipt: LaunchReceipt | None = None
        try:
            receipt = self._launch(decision)
            if not isinstance(receipt, LaunchReceipt):
                raise TrustedExecutionPipelineError("launcher returned an invalid receipt")
            if isinstance(receipt.pid, bool) or not isinstance(receipt.pid, int) or receipt.pid <= 0:
                raise TrustedExecutionPipelineError("launcher returned an invalid process ID")
            if not isinstance(receipt.cgroup_relative_path, str) or not receipt.cgroup_relative_path:
                raise TrustedExecutionPipelineError("launcher omitted the cgroup path")

            runtime_report = self._verifier.verify_or_raise(
                receipt.pid,
                expected_cgroup_relative_path=receipt.cgroup_relative_path,
                limits=self._limits,
            )
            if runtime_report.get("pid") != receipt.pid:
                raise TrustedExecutionPipelineError("runtime report process identity mismatch")
            if runtime_report.get("verified") is not True:
                raise TrustedExecutionPipelineError("runtime verification did not pass")

            # Bind control-plane identity and policy decision into the signed report.
            bound_report = dict(runtime_report)
            bound_report.update({
                "plugin_id": context.plugin_id,
                "tenant_id": context.tenant_id,
                "artifact_sha256": context.artifact_sha256,
                "decision_sha256": decision["decision_sha256"],
            })
            bound_report = _digest_report(bound_report)
            envelope = self._signer.issue(decision, bound_report)
            return {
                "status": "attested",
                "decision": decision,
                "runtime_report": bound_report,
                "attestation": envelope,
            }
        except Exception as exc:
            if receipt is not None and isinstance(receipt.pid, int) and not isinstance(receipt.pid, bool) and receipt.pid > 0:
                try:
                    self._stop(receipt.pid)
                except Exception as stop_exc:
                    raise TrustedExecutionPipelineError(
                        "execution failed and workload termination also failed"
                    ) from stop_exc
            if isinstance(exc, TrustedExecutionPipelineError):
                raise
            raise TrustedExecutionPipelineError(
                "execution was not attested; workload termination was requested"
            ) from exc
