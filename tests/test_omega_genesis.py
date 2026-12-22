from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import sqlite3
import pytest
from multiprocessing import Event, Process, Queue
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from worldcore.omega import (AgentProfile, ApprovalAuthority, ApprovalDecision, ApprovalNonceStore, ApprovalQuorum, AuditIntegrityError, AuditLog, Capability, Decision, DelegationError, Mechanism, MechanismRegistry, OmegaDirector, OmegaOrchestrator, OperationRequest, PolicyEngine, Principal, RevocationRegistry, create_vote, public_key_bytes)


def _ephemeral_quorum(authorities, required_domains=2, nonce_store=None):
    return ApprovalQuorum(
        authorities, required_domains, nonce_store,
        allow_ephemeral_nonce_store=nonce_store is None,
    )


def _consume_nonce_worker(database, ready, start, results, now, expiry):
    store = ApprovalNonceStore(database)
    ready.put(True)
    start.wait()
    results.put(store.consume("parallel-authority", "parallel-once", expiry, now))


def _request(action="read", risk="normal"):
    return OperationRequest("req-1", Principal("agent-1", "agent"), action, "doc:1", risk)


def _capability(capability_id="cap-1"):
    return Capability(capability_id, "agent-1", frozenset({"read"}), frozenset({"doc:1"}), datetime.now(timezone.utc) + timedelta(minutes=2), "policy-authority")


def test_omega_is_central_director_but_not_self_authorizing():
    omega = OmegaDirector()
    assert omega.status.role == "CENTRAL_SECURITY_DIRECTOR"
    assert omega.status.operational_lifetime_years >= 15
    proposal = omega.propose({"action": "deploy_security_generation"})
    assert proposal["state"] == "PROPOSED" and proposal["approval_required"] is True and not hasattr(omega, "execute")


def test_policy_denies_without_capability():
    assert OmegaDirector().assess(_request(), ()).decision == Decision.DENY


def test_policy_allows_matching_unexpired_capability():
    assert OmegaDirector().assess(_request(), (_capability(),)).decision == Decision.ALLOW


def test_policy_requires_approval_for_protected_operation():
    req = OperationRequest("req-2", Principal("agent-1", "agent"), "change_policy", "policy")
    policy_capability = Capability(
        "cap-policy", "agent-1", frozenset({"change_policy"}),
        frozenset({"policy"}), datetime.now(timezone.utc) + timedelta(minutes=2),
        "policy-authority",
    )
    assert OmegaDirector().assess(req, (policy_capability,)).decision == Decision.REQUIRE_APPROVAL


def test_capability_requires_timezone_aware_expiry():
    with pytest.raises(ValueError):
        Capability("cap", "agent", frozenset({"read"}), frozenset({"doc"}), datetime.now(), "issuer")


def test_signed_approval_needs_two_distinct_trust_domains():
    keys = [Ed25519PrivateKey.generate() for _ in range(3)]
    authorities = [ApprovalAuthority(f"a{i}", f"domain-{i}", public_key_bytes(key)) for i, key in enumerate(keys)]
    quorum = _ephemeral_quorum(authorities)
    now = datetime.now(timezone.utc)
    votes = [create_vote(keys[i], f"a{i}", "sha256:change", True, now, now + timedelta(minutes=5), f"nonce-{i}") for i in range(2)]
    assert quorum.evaluate("sha256:change", votes, now) == ApprovalDecision.APPROVED
    assert quorum.evaluate("sha256:change", votes[:1], now) == ApprovalDecision.PENDING


def test_approval_rejects_tampered_signature_wrong_change_and_expired_vote():
    key = Ed25519PrivateKey.generate()
    authority = ApprovalAuthority("a1", "policy", public_key_bytes(key))
    quorum = _ephemeral_quorum([authority], 1)
    now = datetime.now(timezone.utc)
    expired = create_vote(key, "a1", "change-A", True, now - timedelta(minutes=2), now - timedelta(minutes=1), "nonce")
    assert quorum.evaluate("change-A", [expired], now) == ApprovalDecision.PENDING
    fresh = create_vote(key, "a1", "change-A", True, now, now + timedelta(minutes=2), "n2")
    forged = type(fresh)(fresh.authority_id, fresh.change_digest, fresh.approve, fresh.issued_at, fresh.expires_at, fresh.nonce, b"x" * 64)
    assert quorum.evaluate("change-A", [forged], now) == ApprovalDecision.PENDING
    assert quorum.evaluate("change-B", [fresh], now) == ApprovalDecision.PENDING


def test_negative_vote_fails_closed():
    keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
    authorities = [ApprovalAuthority(f"a{i}", f"d{i}", public_key_bytes(key)) for i, key in enumerate(keys)]
    quorum = _ephemeral_quorum(authorities)
    now = datetime.now(timezone.utc)
    votes = [create_vote(keys[0], "a0", "change", True, now, now + timedelta(minutes=2), "1"), create_vote(keys[1], "a1", "change", False, now, now + timedelta(minutes=2), "2")]
    assert quorum.evaluate("change", votes, now) == ApprovalDecision.REJECTED


def test_mechanism_registry_rejects_duplicate_and_missing_dependencies():
    registry = MechanismRegistry()
    item = Mechanism("trust-root", "establish identity", (), ("identity",), (), "identity boundary", ("no-self-grant",), "low", (), ("test-trust",))
    registry.register(item)
    with pytest.raises(ValueError):
        registry.register(item)
    dependent = Mechanism("policy", "enforce permissions", (), (), ("missing",), "policy boundary", ("deny-by-default",), "medium", (), ("test-policy",))
    with pytest.raises(ValueError):
        registry.register(dependent)


def test_audit_chain_detects_tampering_and_exports_checkpoint(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)
    audit.append("authorization", {"decision": "DENY"})
    second = audit.append("incident", {"id": "i-1"})
    checkpoint = audit.export_checkpoint()
    assert audit.verify(checkpoint["head_hash"]) == second["record_hash"]
    path.write_text(path.read_text(encoding="utf-8").replace('"decision":"DENY"', '"decision":"ALLOW"'), encoding="utf-8")
    with pytest.raises(AuditIntegrityError):
        audit.verify()
    with pytest.raises(AuditIntegrityError):
        audit.append("after-tamper", {})


def test_revoked_capability_is_not_accepted(tmp_path):
    registry = RevocationRegistry(tmp_path / "revocations.sqlite3")
    cap = _capability()
    engine = PolicyEngine(revocations=registry)
    assert engine.assess(_request(), (cap,)).decision == Decision.ALLOW
    registry.revoke(cap.capability_id, "credential compromise")
    assert registry.is_revoked(cap.capability_id)
    assert engine.assess(_request(), (cap,)).decision == Decision.DENY


def test_revocation_persists_across_registry_restart(tmp_path):
    database = tmp_path / "durable-revocations.sqlite3"
    first = RevocationRegistry(database)
    first.revoke("capability-after-restart", "security incident")
    restarted = RevocationRegistry(database)
    assert restarted.is_revoked("capability-after-restart")


def test_revocation_store_fails_closed_on_corrupt_database(tmp_path):
    database = tmp_path / "corrupt-revocations.sqlite3"
    database.write_bytes(b"not-a-valid-sqlite-database")
    with pytest.raises(sqlite3.DatabaseError):
        RevocationRegistry(database)


def _director(tmp_path, audit=None):
    return OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=audit or AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega-state.sqlite3",
    )


def test_omega_controls_agent_delegation_and_revocation(tmp_path):
    registry = RevocationRegistry(tmp_path / "revocations.sqlite3")
    omega = OmegaDirector(
        revocations=registry, audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega-state.sqlite3",
    )
    omega.register_agent(AgentProfile("agent-7", "security analyst", frozenset({"read_logs", "classify_event"})))
    grant = omega.assign("task-1", "agent-7", "triage security event", frozenset({"read_logs"}), frozenset({"logs:security"}))
    assert grant.capability.issuer == "OMEGA-OMNISHIELD-GENESIS"
    revoked_request = OperationRequest(
        "revoked-task-check", Principal("agent-7", "agent"),
        "read_logs", "logs:security",
    )
    assert omega.assess(revoked_request, (grant.capability,)).decision == Decision.ALLOW
    with pytest.raises(DelegationError):
        omega.assign("task-2", "agent-7", "escalate", frozenset({"grant_privilege"}), frozenset({"system:*"}))
    with pytest.raises(DelegationError):
        omega.assign("task-3", "agent-7", "long job", frozenset({"read_logs"}), frozenset({"logs"}), timedelta(days=2))
    revoked = omega.revoke("task-1", "task completed")
    assert revoked.state == "REVOKED"
    assert registry.is_revoked(grant.capability.capability_id)
    assert omega.assess(revoked_request, (grant.capability,)).decision == Decision.DENY
    assert omega.get_task("task-1").state == "REVOKED"


def test_orchestration_requires_director_configuration():
    with pytest.raises(RuntimeError, match="not configured"):
        OmegaDirector().register_agent(AgentProfile("agent", "worker", frozenset({"read"})))


def test_orchestrator_rejects_missing_or_wrong_control_key(tmp_path):
    registry = RevocationRegistry(tmp_path / "revocations.sqlite3")
    with pytest.raises(TypeError):
        OmegaOrchestrator(registry, None, tmp_path / "state.sqlite3")
    orchestrator = OmegaOrchestrator(
        registry, None, tmp_path / "state.sqlite3", control_key=object()
    )
    with pytest.raises(DelegationError, match="trusted OMEGA director"):
        orchestrator.register_agent(
            AgentProfile("spoofed", "worker", frozenset({"read"})),
            _control_key=object(),
        )


def test_agent_and_task_registry_persist_across_director_restart(tmp_path):
    state = tmp_path / "persistent-omega.sqlite3"
    revocations_db = tmp_path / "persistent-revocations.sqlite3"
    audit_path = tmp_path / "persistent-audit.jsonl"
    first = OmegaDirector(
        revocations=RevocationRegistry(revocations_db),
        audit=AuditLog(audit_path),
        state_database=state,
    )
    first.register_agent(AgentProfile("persistent-agent", "worker", frozenset({"read"})))
    first.assign("persistent-task", "persistent-agent", "restart check", frozenset({"read"}), frozenset({"resource:one"}))
    restarted = OmegaDirector(
        revocations=RevocationRegistry(revocations_db),
        audit=AuditLog(audit_path),
        state_database=state,
    )
    assert restarted.list_agents() == (AgentProfile("persistent-agent", "worker", frozenset({"read"})),)
    restored = restarted.get_task("persistent-task")
    assert restored.agent_id == "persistent-agent"
    assert restored.capability.issuer == "OMEGA-OMNISHIELD-GENESIS"
    assert restored.state == "ACTIVE"


def test_revoked_task_state_persists_across_restart(tmp_path):
    state = tmp_path / "state.sqlite3"
    revocations_db = tmp_path / "revocations.sqlite3"
    audit_path = tmp_path / "audit.jsonl"
    registry = RevocationRegistry(revocations_db)
    first = OmegaDirector(
        revocations=registry, audit=AuditLog(audit_path), state_database=state,
    )
    first.register_agent(AgentProfile("agent", "worker", frozenset({"read"})))
    first.assign("task", "agent", "test", frozenset({"read"}), frozenset({"resource"}))
    first.revoke("task", "completed")
    restarted = OmegaDirector(
        revocations=RevocationRegistry(revocations_db),
        audit=AuditLog(audit_path),
        state_database=state,
    )
    assert restarted.get_task("task").state == "REVOKED"
    assert registry.is_revoked("task:task")


def test_invalid_signature_does_not_consume_approval_nonce(tmp_path):
    now = datetime.now(timezone.utc)
    key = Ed25519PrivateKey.generate()
    authority = ApprovalAuthority("durable-a", "durable-domain", public_key_bytes(key))
    vote = create_vote(key, "durable-a", "sha256:change", True, now, now + timedelta(minutes=5), "retry-after-invalid")
    forged = type(vote)(vote.authority_id, vote.change_digest, vote.approve, vote.issued_at, vote.expires_at, vote.nonce, b"x" * 64)
    store = ApprovalNonceStore(tmp_path / "approval-nonces.sqlite3")
    verifier = _ephemeral_quorum([authority], required_domains=1, nonce_store=store)
    assert verifier.evaluate("sha256:change", [forged], now) == ApprovalDecision.PENDING
    assert verifier.evaluate("sha256:change", [vote], now) == ApprovalDecision.APPROVED


def test_approval_vote_nonce_cannot_be_replayed_after_restart(tmp_path):
    now = datetime.now(timezone.utc)
    keys = [Ed25519PrivateKey.generate() for _ in range(2)]
    authorities = [ApprovalAuthority(f"durable-{i}", f"durable-domain-{i}", public_key_bytes(key)) for i, key in enumerate(keys)]
    votes = tuple(create_vote(key, f"durable-{i}", "sha256:durable-change", True, now, now + timedelta(minutes=5), f"durable-nonce-{i}") for i, key in enumerate(keys))
    database = tmp_path / "approval-nonces.sqlite3"
    first_verifier = _ephemeral_quorum(authorities, nonce_store=ApprovalNonceStore(database))
    assert first_verifier.evaluate("sha256:durable-change", votes, now) == ApprovalDecision.APPROVED
    restarted_verifier = _ephemeral_quorum(authorities, nonce_store=ApprovalNonceStore(database))
    assert restarted_verifier.evaluate("sha256:durable-change", votes, now) == ApprovalDecision.PENDING


def test_approval_nonce_store_atomically_rejects_duplicate_use(tmp_path):
    now = datetime.now(timezone.utc)
    store = ApprovalNonceStore(tmp_path / "approval-nonces.sqlite3")
    expiry = now + timedelta(minutes=5)
    assert store.consume("authority-1", "one-time", expiry, now) is True
    assert store.consume("authority-1", "one-time", expiry, now) is False


def test_approval_nonce_store_fails_closed_on_corrupt_database(tmp_path):
    database = tmp_path / "corrupt-approval-nonces.sqlite3"
    database.write_bytes(b"not-a-valid-sqlite-database")
    with pytest.raises(sqlite3.DatabaseError):
        ApprovalNonceStore(database)


def test_sensitive_operation_requires_capability_and_exact_approval():
    from worldcore.omega.policy import operation_digest
    now = datetime.now(timezone.utc)
    request = OperationRequest("req-sensitive", Principal("owner-agent", "agent"), "change_policy", "security-constitution")
    keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
    authorities = [ApprovalAuthority("policy", "policy-domain", public_key_bytes(keys[0])), ApprovalAuthority("verification", "verification-domain", public_key_bytes(keys[1]))]
    quorum = _ephemeral_quorum(authorities)
    digest = operation_digest(request, "1.0.0")
    votes = tuple(create_vote(key, authority_id, digest, True, now, now + timedelta(minutes=5), authority_id + "-nonce") for key, authority_id in zip(keys, ("policy", "verification")))
    capability = Capability("cap-sensitive", "owner-agent", frozenset({"change_policy"}), frozenset({"security-constitution"}), now + timedelta(minutes=5), "owner")
    result = PolicyEngine().assess_with_approval(request, (capability,), quorum, votes, now)
    assert result.decision == Decision.ALLOW


def test_sensitive_operation_cannot_be_approved_without_capability():
    now = datetime.now(timezone.utc)
    request = OperationRequest("req-no-cap", Principal("untrusted-agent", "agent"), "change_policy", "security-constitution")
    keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
    authorities = [ApprovalAuthority("policy", "policy-domain", public_key_bytes(keys[0])), ApprovalAuthority("verification", "verification-domain", public_key_bytes(keys[1]))]
    quorum = _ephemeral_quorum(authorities)
    from worldcore.omega.policy import operation_digest
    digest = operation_digest(request, "1.0.0")
    votes = tuple(create_vote(key, authority_id, digest, True, now, now + timedelta(minutes=5), authority_id + "-nonce") for key, authority_id in zip(keys, ("policy", "verification")))
    result = PolicyEngine().assess_with_approval(request, (), quorum, votes, now)
    assert result.decision == Decision.DENY


def test_approval_for_one_operation_cannot_authorize_another():
    now = datetime.now(timezone.utc)
    request = OperationRequest("req-original", Principal("agent-1", "agent"), "change_policy", "security-constitution")
    altered = OperationRequest("req-altered", Principal("agent-1", "agent"), "change_policy", "security-constitution")
    keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
    authorities = [ApprovalAuthority("policy", "policy-domain", public_key_bytes(keys[0])), ApprovalAuthority("verification", "verification-domain", public_key_bytes(keys[1]))]
    quorum = _ephemeral_quorum(authorities)
    from worldcore.omega.policy import operation_digest
    digest = operation_digest(request, "1.0.0")
    votes = tuple(create_vote(key, authority_id, digest, True, now, now + timedelta(minutes=5), authority_id + "-nonce") for key, authority_id in zip(keys, ("policy", "verification")))
    capability = Capability("cap-altered", "agent-1", frozenset({"change_policy"}), frozenset({"security-constitution"}), now + timedelta(minutes=5), "policy-authority")
    result = PolicyEngine().assess_with_approval(altered, (capability,), quorum, votes, now)
    assert result.decision == Decision.REQUIRE_APPROVAL


def test_production_quorum_requires_persistent_nonce_store():
    keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
    authorities = [ApprovalAuthority(f"production-{i}", f"production-domain-{i}", public_key_bytes(key)) for i, key in enumerate(keys)]
    with pytest.raises(ValueError, match="persistent ApprovalNonceStore is required"):
        ApprovalQuorum(authorities)


def test_approval_nonce_store_is_atomic_across_processes(tmp_path):
    now = datetime.now(timezone.utc)
    expiry = now + timedelta(minutes=5)
    database = str(tmp_path / "parallel-approval-nonces.sqlite3")
    ready, results, start = Queue(), Queue(), Event()
    workers = [Process(target=_consume_nonce_worker, args=(database, ready, start, results, now, expiry)) for _ in range(2)]
    for worker in workers:
        worker.start()
    try:
        assert ready.get(timeout=15) is True
        assert ready.get(timeout=15) is True
        start.set()
        outcomes = sorted([results.get(timeout=15), results.get(timeout=15)])
        assert outcomes == [False, True]
    finally:
        start.set()
        for worker in workers:
            worker.join(timeout=15)
            if worker.is_alive():
                worker.terminate()
                worker.join(timeout=5)
    assert all(worker.exitcode == 0 for worker in workers)


def test_orchestrator_serializes_concurrent_duplicate_task_assignments(tmp_path):
    from threading import Barrier
    omega = _director(tmp_path)
    omega.register_agent(AgentProfile("parallel-agent", "worker", frozenset({"read"})))
    barrier = Barrier(8)

    def attempt_assignment(_):
        barrier.wait(timeout=5)
        try:
            omega.assign("same-task", "parallel-agent", "parallel test", frozenset({"read"}), frozenset({"resource:one"}))
            return "assigned"
        except DelegationError:
            return "rejected"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt_assignment, range(8)))
    assert outcomes.count("assigned") == 1
    assert outcomes.count("rejected") == 7
    assert omega.get_task("same-task").state == "ACTIVE"


def test_orchestrator_rejects_empty_or_blank_agent_authority(tmp_path):
    omega = _director(tmp_path)
    with pytest.raises(DelegationError):
        omega.register_agent(AgentProfile("empty-agent", "worker", frozenset()))
    with pytest.raises(DelegationError):
        omega.register_agent(AgentProfile("blank-action-agent", "worker", frozenset({" "})))
    with pytest.raises(DelegationError):
        omega.register_agent(AgentProfile("omega", "reserved", frozenset({"read"})))


def test_orchestrator_does_not_publish_agent_when_audit_write_fails(tmp_path):
    class BrokenAudit:
        def append(self, *_args, **_kwargs):
            raise OSError("audit storage unavailable")

    omega = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=BrokenAudit(),
        state_database=tmp_path / "omega-state.sqlite3",
    )
    with pytest.raises(OSError, match="audit storage unavailable"):
        omega.register_agent(AgentProfile("unlogged-agent", "worker", frozenset({"read"})))
    with pytest.raises(DelegationError, match="unknown or disabled"):
        omega.assign("task-after-audit-failure", "unlogged-agent", "must not run", frozenset({"read"}), frozenset({"resource:one"}))


def test_orchestrator_requires_nonblank_revocation_reason(tmp_path):
    omega = _director(tmp_path)
    omega.register_agent(AgentProfile("revocation-agent", "worker", frozenset({"read"})))
    omega.assign("revocation-task", "revocation-agent", "test", frozenset({"read"}), frozenset({"resource:one"}))
    with pytest.raises(DelegationError, match="revocation reason is required"):
        omega.revoke("revocation-task", "   ")


def test_omega_state_store_rejects_memory_database(tmp_path):
    with pytest.raises(ValueError, match="durable OMEGA state database"):
        OmegaDirector(
            revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
            state_database=":memory:",
        )


def test_omega_state_store_fails_closed_on_corrupt_database(tmp_path):
    database = tmp_path / "corrupt-omega-state.sqlite3"
    database.write_bytes(b"not-a-valid-sqlite-database")
    with pytest.raises(sqlite3.DatabaseError):
        OmegaDirector(
            revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
            state_database=database,
        )


def test_custom_omega_policy_uses_same_revocation_registry(tmp_path):
    registry = RevocationRegistry(tmp_path / "revocations.sqlite3")
    policy = PolicyEngine()
    omega = OmegaDirector(
        policy, revocations=registry, state_database=tmp_path / "state.sqlite3",
    )
    assert omega.policy.revocations is registry


def test_omega_rejects_conflicting_policy_revocation_registry(tmp_path):
    first = RevocationRegistry(tmp_path / "first.sqlite3")
    second = RevocationRegistry(tmp_path / "second.sqlite3")
    with pytest.raises(ValueError, match="share one revocation registry"):
        OmegaDirector(
            PolicyEngine(revocations=first), revocations=second,
            state_database=tmp_path / "state.sqlite3",
        )


def test_omega_launches_only_agent_with_active_delegation(tmp_path):
    import sys
    omega = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega.sqlite3",
        worker_state_directory=tmp_path / "workers",
        allowed_worker_executables=(sys.executable,),
    )
    omega.register_agent(AgentProfile("managed-agent", "worker", frozenset({"process.start", "read"})))
    with pytest.raises(KeyError):
        omega.start_worker("missing-task", sys.executable, ("-c", "pass"))
    omega.assign(
        "read-only-task", "managed-agent", "must not launch process",
        frozenset({"read"}), frozenset({"workspace:managed-agent"}),
    )
    with pytest.raises(PermissionError, match="process.start"):
        omega.start_worker("read-only-task", sys.executable, ("-c", "pass"))
    grant = omega.assign(
        "managed-task", "managed-agent", "supervised execution",
        frozenset({"process.start"}), frozenset({"workspace:managed-agent"}),
    )
    status = omega.start_worker(grant.task_id, sys.executable, ("-c", "import time; time.sleep(30)"))
    assert status.running
    stopped = omega.stop_worker("managed-agent", grace_seconds=0.2)
    assert not stopped.running
    assert omega.worker_status("managed-agent").return_code is not None


def test_omega_refuses_to_launch_revoked_delegation(tmp_path):
    import sys
    omega = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega.sqlite3",
        worker_state_directory=tmp_path / "workers",
        allowed_worker_executables=(sys.executable,),
    )
    omega.register_agent(AgentProfile("revoked-agent", "worker", frozenset({"process.start"})))
    grant = omega.assign(
        "revoked-task", "revoked-agent", "must not run",
        frozenset({"process.start"}), frozenset({"workspace:revoked-agent"}),
    )
    omega.revoke(grant.task_id, "test revocation")
    with pytest.raises(PermissionError, match="inactive task"):
        omega.start_worker(grant.task_id, sys.executable, ("-c", "pass"))


def test_omega_revocation_terminates_running_worker_process_group(tmp_path):
    import sys
    omega = OmegaDirector(
        revocations=RevocationRegistry(tmp_path / "revocations.sqlite3"),
        audit=AuditLog(tmp_path / "audit.jsonl"),
        state_database=tmp_path / "omega.sqlite3",
        worker_state_directory=tmp_path / "workers",
        allowed_worker_executables=(sys.executable,),
    )
    omega.register_agent(AgentProfile("live-agent", "worker", frozenset({"process.start"})))
    grant = omega.assign(
        "live-task", "live-agent", "revocation must stop process",
        frozenset({"process.start"}), frozenset({"workspace:live-agent"}),
    )
    started = omega.start_worker(grant.task_id, sys.executable, ("-c", "import time; time.sleep(30)"))
    assert started.running
    revoked = omega.revoke(grant.task_id, "security violation")
    assert revoked.state == "REVOKED"
    stopped = omega.worker_status("live-agent")
    assert not stopped.running
    assert stopped.return_code is not None
