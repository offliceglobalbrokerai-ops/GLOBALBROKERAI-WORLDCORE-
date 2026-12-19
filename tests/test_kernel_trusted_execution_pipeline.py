"""Tests for fail-closed trusted execution pipeline orchestration."""
import hashlib
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel.cgroup_v2 import CgroupV2Limits
from worldcore.kernel.execution_attestation import (
    ExecutionAttestationSigner, ExecutionAttestationVerifier,
)
from worldcore.kernel.execution_trust_gate import ExecutionContext, ExecutionTrustGate
from worldcore.kernel.trusted_execution_pipeline import (
    LaunchReceipt, TrustedExecutionPipeline, TrustedExecutionPipelineError,
)


class FakeVerifier:
    def __init__(self, report):
        self.report = report
        self.calls = []

    def verify_or_raise(self, pid, *, expected_cgroup_relative_path, limits):
        self.calls.append((pid, expected_cgroup_relative_path, limits))
        if isinstance(self.report, Exception):
            raise self.report
        return dict(self.report)


def context():
    return ExecutionContext(
        plugin_id="plugin-a", tenant_id="tenant-a", artifact_sha256="a" * 64,
        trust_level="trusted", data_classification="public",
    )


def valid_report(pid=4321):
    body = {
        "status": "verified", "verified": True, "pid": pid,
        "process_start_time_ticks": "12345",
        "generated_at": "2030-01-01T00:00:00+00:00",
        "checks": {"seccomp_filter_mode": True}, "blockers": [],
    }
    body["report_sha256"] = hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()).hexdigest()
    return body


def make_pipeline(verifier, *, allowed=True, stopped=None):
    private_key = Ed25519PrivateKey.generate()
    return TrustedExecutionPipeline(
        trust_gate=ExecutionTrustGate(
            supported_profiles=("process",), allowed_capabilities=(), allow_network=False,
        ),
        runtime_verifier=verifier,
        cgroup_limits=CgroupV2Limits(),
        attestation_signer=ExecutionAttestationSigner(
            key_id="test-key", private_key=private_key,
        ),
        launch=lambda decision: LaunchReceipt(4321, "/tenant-a/execution-a"),
        stop=lambda pid: stopped.append(pid),
    ), private_key


def test_pipeline_binds_decision_runtime_and_signed_evidence():
    verifier = FakeVerifier(valid_report())
    stopped = []
    pipeline, key = make_pipeline(verifier, stopped=stopped)
    result = pipeline.execute(context())
    assert result["status"] == "attested"
    assert result["runtime_report"]["tenant_id"] == "tenant-a"
    assert result["runtime_report"]["plugin_id"] == "plugin-a"
    assert result["runtime_report"]["decision_sha256"] == result["decision"]["decision_sha256"]
    assert result["attestation"]["key_id"] == "test-key"
    consumed = set()
    verifier = ExecutionAttestationVerifier(
        trusted_keys={"test-key": key.public_key()},
        consume_nonce=lambda key_id, nonce, expires_at: (
            False if (key_id, nonce) in consumed else not consumed.add((key_id, nonce))
        ),
    )
    verified = verifier.verify(result["attestation"])
    assert verified["tenant_id"] == "tenant-a"
    assert verified["plugin_id"] == "plugin-a"
    assert verified["artifact_sha256"] == "a" * 64
    assert stopped == []


def test_failed_runtime_verification_requests_workload_termination():
    verifier = FakeVerifier(RuntimeError("verification blocked"))
    stopped = []
    pipeline, _ = make_pipeline(verifier, stopped=stopped)
    with pytest.raises(TrustedExecutionPipelineError, match="process identity mismatch"):
        pipeline.execute(context())
    assert stopped == [4321]


def test_policy_denial_never_launches_workload():
    calls = []
    stopped = []
    private_key = Ed25519PrivateKey.generate()
    pipeline = TrustedExecutionPipeline(
        trust_gate=ExecutionTrustGate(supported_profiles=("gvisor",)),
        runtime_verifier=FakeVerifier(valid_report()),
        cgroup_limits=CgroupV2Limits(),
        attestation_signer=ExecutionAttestationSigner(key_id="k", private_key=private_key),
        launch=lambda decision: calls.append(decision) or LaunchReceipt(4321, "/x"),
        stop=lambda pid: stopped.append(pid),
    )
    with pytest.raises(TrustedExecutionPipelineError, match="denied"):
        pipeline.execute(context())
    assert calls == []
    assert stopped == []


def test_runtime_pid_mismatch_terminates_process():
    report = valid_report(pid=9999)
    stopped = []
    pipeline, _ = make_pipeline(FakeVerifier(report), stopped=stopped)
    with pytest.raises(TrustedExecutionPipelineError, match="not attested"):
        pipeline.execute(context())
    assert stopped == [4321]


def test_invalid_launcher_receipt_fails_closed_before_verification():
    stopped = []
    private_key = Ed25519PrivateKey.generate()
    pipeline = TrustedExecutionPipeline(
        trust_gate=ExecutionTrustGate(supported_profiles=("process",)),
        runtime_verifier=FakeVerifier(valid_report()),
        cgroup_limits=CgroupV2Limits(),
        attestation_signer=ExecutionAttestationSigner(key_id="k", private_key=private_key),
        launch=lambda decision: {"pid": 4321},
        stop=lambda pid: stopped.append(pid),
    )
    with pytest.raises(TrustedExecutionPipelineError, match="invalid receipt"):
        pipeline.execute(context())
    assert stopped == []
