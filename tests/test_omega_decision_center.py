import pytest

from worldcore.omega_decision_center import CATALOG, MAIN_FUNCTION, OmegaDecisionCenter

def test_catalog_registers_exactly_500_unique_subfunctions():
    assert len(CATALOG) == 500
    assert CATALOG[0].subfunction_id == '002.001'
    assert CATALOG[-1].subfunction_id == '002.500'
    assert len({item.subfunction_id for item in CATALOG}) == 500
    assert len({item.capability_key for item in CATALOG}) == 500
    assert len({item.name for item in CATALOG}) == 500

def test_catalog_has_25_groups_with_20_subfunctions_each(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    assert len(runtime.list_subfunctions()) == 500
    assert all(len(runtime.list_subfunctions(group)) == 20 for group in range(1, 26))

def test_every_subfunction_has_a_bound_handler(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    assert len(runtime.handlers) == 500
    assert all(callable(runtime.handlers[item.subfunction_id]) for item in CATALOG)

def test_execute_persists_shared_case_state_and_evidence(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.execute('002.001', tenant_id='tenant-a', case_id='case-1', payload={'action': 'open', 'source': 'api', 'subject': 'Test decision', 'owner': 'operator'})
    assert result['main_function'] == MAIN_FUNCTION
    assert result['revision'] == 1
    assert result['status'] == 'processed'
    events = runtime.store.events('tenant-a', 'case-1')
    assert len(events) == 1 and events[0]['subfunction_id'] == '002.001'

def test_execute_chain_connects_outputs_between_subfunctions(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.execute_chain(['002.001', '002.021', '002.041', '002.061'], tenant_id='tenant-a', case_id='case-chain', payload={'request': 'choose a safe option', 'subject': 'Choose a safe option', 'owner': 'operator', 'source': 'test'})
    assert result['executed_count'] == 4
    assert result['final_state']['revision'] == 4
    assert result['final_state']['state']['last_subfunction_id'] == '002.061'
    assert len(runtime.store.events('tenant-a', 'case-chain')) == 4

def test_tenant_state_and_evidence_are_isolated(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    runtime.execute('002.001', tenant_id='tenant-a', case_id='same', payload={'value': 'A', 'subject': 'Tenant A', 'owner': 'operator', 'source': 'test'})
    runtime.execute('002.001', tenant_id='tenant-b', case_id='same', payload={'value': 'B', 'subject': 'Tenant B', 'owner': 'operator', 'source': 'test'})
    assert runtime.store.get('tenant-a', 'same')['state']['last_input_summary']['input']['value'] == 'A'
    assert runtime.store.get('tenant-b', 'same')['state']['last_input_summary']['input']['value'] == 'B'
    assert len(runtime.store.events('tenant-a', 'same')) == 1
    assert len(runtime.store.events('tenant-b', 'same')) == 1

def test_revision_conflict_rejects_stale_write(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    runtime.execute('002.001', tenant_id='t', case_id='c', payload={'value': 1, 'subject': 'Revision test', 'owner': 'operator', 'source': 'test'})
    with pytest.raises(ValueError, match='revision conflict'):
        runtime.execute('002.002', tenant_id='t', case_id='c', payload={'value': 2, 'subject': 'Revision test', 'owner': 'operator', 'source': 'test'}, expected_revision=0)

def test_approval_requires_verified_identity_and_scoped_provider(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    with pytest.raises(PermissionError):
        runtime.execute('002.261', tenant_id='t', case_id='c', payload={'action': 'approve'})
    with pytest.raises(PermissionError):
        runtime.execute('002.261', tenant_id='t', case_id='c', payload={'action': 'approve', 'authorized': True})

    class ApprovalProvider:
        def verify_approval(self, payload):
            return {'verified': True, 'approver_id': 'reviewer-1',
                    'scopes': ['omega:approval:approve'],
                    'approval_case_id': payload['approval_case_id'],
                    'action': payload['action']}

    runtime.bind_services({'approval_identity_provider': ApprovalProvider()})
    result = runtime.execute('002.261', tenant_id='t', case_id='c',
                             payload={'action': 'approve', 'approval_case_id': 'approval-1'})
    assert result['result']['approval_state'] == 'approved'
    assert result['result']['identity_verified'] is True
    assert result['execution_authorized'] is False
    plan = runtime.execute('002.281', tenant_id='t', case_id='c',
                           payload={'approval_case_id': 'approval-1', 'tasks': [{'task_id': 'approved-release'}]})
    assert plan['result']['plan_created'] is True

def test_critical_risk_is_blocked(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.execute('002.133', tenant_id='t', case_id='risk', payload={'risk_level': 'critical'})
    assert result['status'] == 'blocked'

def test_invalid_ids_and_inputs_are_rejected(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    with pytest.raises(KeyError): runtime.execute('002.501', tenant_id='t', case_id='c')
    with pytest.raises(ValueError, match='tenant_id'): runtime.execute('002.001', tenant_id='', case_id='c')
    with pytest.raises(ValueError, match='case_id'): runtime.execute('002.001', tenant_id='t', case_id='')

def test_chain_rejects_duplicates_and_unknown_ids(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    with pytest.raises(ValueError, match='unique'): runtime.execute_chain(['002.001', '002.001'], tenant_id='t', case_id='c')
    with pytest.raises(KeyError): runtime.execute_chain(['002.999'], tenant_id='t', case_id='c')

def test_evidence_is_append_only(tmp_path):
    import sqlite3
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    runtime.execute('002.001', tenant_id='t', case_id='c', payload={'v': 1, 'subject': 'Evidence test', 'owner': 'operator', 'source': 'test'})
    with sqlite3.connect(tmp_path / 'decisions.db') as db:
        with pytest.raises(sqlite3.IntegrityError, match='append-only'): db.execute('DELETE FROM omega_decision_events')
def test_option_evaluation_uses_omega_engine_and_never_authorizes_execution(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.evaluate_options(
        tenant_id='tenant-a', case_id='decision-1', subject='Select rollout',
        options=[
            {'option_id': 'a', 'title': 'Staged rollout', 'impact': 4, 'confidence': 0.9, 'reversibility': 5, 'risk': 1, 'cost': 10, 'evidence_refs': ['evidence:a']},
            {'option_id': 'b', 'title': 'Immediate rollout', 'impact': 5, 'confidence': 0.6, 'reversibility': 1, 'risk': 5, 'cost': 20, 'evidence_refs': ['evidence:b']},
        ],
    )
    assert result['subfunction_id'] == '002.117'
    assert result['execution_authorized'] is False
    assert result['human_decision_required'] is True
    assert result['result']['recommended_option_id'] == 'a'
    assert runtime.store.get('tenant-a', 'decision-1')['state']['execution_authorized'] is False

def test_task_prioritization_uses_omega_engine_and_keeps_execution_disabled(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.prioritize_tasks(
        tenant_id='tenant-a', case_id='priorities',
        tasks=[
            {'task_id': 'blocked', 'title': 'Blocked task', 'state': 'blocked', 'impact': 5, 'urgency': 5, 'risk': 5},
            {'task_id': 'ready', 'title': 'Ready task', 'state': 'ready', 'impact': 3, 'urgency': 4, 'risk': 2},
        ],
    )
    assert result['subfunction_id'] == '002.181'
    assert result['execution_authorized'] is False
    assert result['result']['next_task_id'] == 'ready'



def test_each_domain_group_executes_specific_logic_and_persists_result(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'domain-groups.db')
    cases = [
        ('002.021', {'sources': [{'id': 's1'}], 'facts': ['verified fact']}, 'data_complete'),
        ('002.041', {'subject': 'Delivery delay', 'causes': ['supplier'], 'symptoms': ['late']}, 'candidate_root_causes'),
        ('002.061', {'primary_goal': 'Reduce delay', 'metrics': [{'name': 'days', 'target': 2}]}, 'measurable'),
        ('002.101', {'options': [
            {'option_id': 'a', 'title': 'A', 'impact': 4, 'confidence': 0.9, 'reversibility': 5, 'risk': 1, 'cost': 10, 'evidence_refs': ['e:a']},
            {'option_id': 'b', 'title': 'B', 'impact': 3, 'confidence': 0.8, 'reversibility': 4, 'risk': 2, 'cost': 8, 'evidence_refs': ['e:b']},
        ]}, 'ranked_options'),
        ('002.133', {'risks': [{'probability': 5, 'severity': 5}]}, 'blocked'),
        ('002.181', {'tasks': [{'task_id': 't1', 'duration': 4}]}, 'total_duration'),
        ('002.301', {'actual': {'quality': 80}, 'targets': {'quality': 90}}, 'deviations'),
        ('002.481', {'metrics': [{'name': 'latency', 'value': 10}]}, 'total_capabilities'),
    ]
    for function_id, payload, expected_key in cases:
        result = runtime.execute(function_id, tenant_id='domain-test', case_id=function_id, payload=payload)
        assert expected_key in result['result']
        assert result['execution_authorized'] is False
        assert runtime.store.get('domain-test', function_id)['state']['last_subfunction_id'] == function_id


def test_approval_cannot_be_forged_and_execution_plan_waits_for_approval(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'approval-gate.db')
    with pytest.raises(PermissionError):
        runtime.execute('002.261', tenant_id='t', case_id='c',
                        payload={'action': 'approve', '_identity_verified': True, '_approver_id': 'forged'})
    plan = runtime.execute('002.281', tenant_id='t', case_id='c',
                           payload={'tasks': [{'task_id': 'release'}]})
    assert plan['result']['status'] == 'blocked_pending_approval'
    assert plan['result']['plan_created'] is False



def test_500_capability_runtime_is_exposed_through_omega_control_plane(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    kernel = Kernel(tmp_path / 'omega-platform.db')
    try:
        omega = OmegaControlPlane(kernel)
        capabilities = omega.list_orchestrator_decision_capabilities()
        assert len(capabilities) == 500
        assert capabilities[0]['subfunction_id'] == '002.001'
        result = omega.execute_orchestrator_decision_capability(
            '002.001',
            {'subject': 'Platform integration', 'owner': 'operator', 'source': 'test'},
            tenant_id='tenant-platform', case_id='integration-case',
        )
        assert result['status'] == 'processed'
        assert result['execution_authorized'] is False
        assert result['result']['registered'] is True
    finally:
        kernel.close()



def test_audit_capability_reads_real_evidence_and_verifies_hash_chain(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'audit-integrity.db')
    runtime.execute('002.001', tenant_id='audit-tenant', case_id='audit-case',
                    payload={'subject': 'Audit decision', 'owner': 'operator', 'source': 'test'})
    audit = runtime.execute('002.341', tenant_id='audit-tenant', case_id='audit-case',
                             payload={})
    assert audit['result']['event_count'] >= 1
    assert audit['result']['audit_integrity']['valid'] is True
    assert audit['result']['trace_complete'] is True
    assert runtime.store.verify_integrity()['valid'] is True



def test_in_memory_database_keeps_schema_and_state_across_connections():
    runtime = OmegaDecisionCenter(':memory:')
    result = runtime.execute('002.001', tenant_id='memory-tenant', case_id='memory-case',
                             payload={'subject': 'Memory case', 'owner': 'operator', 'source': 'test'})
    assert result['revision'] == 1
    assert runtime.store.get('memory-tenant', 'memory-case')['revision'] == 1
    assert runtime.store.verify_integrity()['valid'] is True


def test_all_25_domain_groups_have_executable_contracts(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "all-groups.db")
    cases = [
        ("002.001", {"subject": "Decision", "owner": "operator", "source": "test"}, "registered"),
        ("002.021", {"sources": [{"id": "s1"}], "facts": ["f1"]}, "data_complete"),
        ("002.041", {"problem": "Delay", "causes": ["supplier"]}, "problem_statement"),
        ("002.061", {"primary_goal": "Reduce delay", "metrics": [{"name": "days", "target": 2}]}, "measurable"),
        ("002.081", {"options": [{"option_id": "a", "title": "A"}]}, "candidate_count"),
        ("002.101", {"subject": "Choose", "options": [
            {"option_id": "a", "title": "A", "impact": 4, "confidence": 0.9, "reversibility": 5, "risk": 1, "cost": 10, "evidence_refs": ["e:a"]},
            {"option_id": "b", "title": "B", "impact": 3, "confidence": 0.8, "reversibility": 4, "risk": 2, "cost": 8, "evidence_refs": ["e:b"]},
        ]}, "recommended_option_id"),
        ("002.121", {"risks": [{"probability": 5, "severity": 5}]}, "risk_profile"),
        ("002.141", {"baseline": 100}, "scenario_count"),
        ("002.161", {"costs": [{"amount": 20}], "benefits": [{"amount": 35}]}, "net_value"),
        ("002.181", {"tasks": [{"task_id": "t1", "duration": 4}]}, "total_duration"),
        ("002.201", {"policy_checks": [{"passed": True}]}, "compliant"),
        ("002.221", {"opinions": [{"position": "approve"}]}, "consensus"),
        ("002.241", {"explanation": "Based on evidence"}, "human_decision_required"),
        ("002.261", {"action": "prepare"}, "approval_state"),
        ("002.281", {"tasks": [{"task_id": "t1"}]}, "plan_created"),
        ("002.301", {"actual": {"quality": 80}, "targets": {"quality": 90}}, "deviations"),
        ("002.321", {"changes": [{"field": "budget"}]}, "proposed_version"),
        ("002.341", {}, "audit_events"),
        ("002.361", {"expected_value": 10, "actual_value": 12}, "variance"),
        ("002.381", {"integration_checks": [{"healthy": True}]}, "healthy_integrations"),
        ("002.401", {"automation_rules": ["r1"], "triggers": ["t1"]}, "automation_eligible"),
        ("002.421", {"exceptions": [{"severity": "critical"}]}, "escalation_required"),
        ("002.441", {"cases": [{"case_id": "c1"}]}, "item_count"),
        ("002.461", {"health_checks": [{"passed": True}]}, "healthy"),
        ("002.481", {"metrics": [{"name": "latency", "value": 10}]}, "total_capabilities"),
    ]
    for function_id, payload, expected_key in cases:
        result = runtime.execute(
            function_id, tenant_id="all-groups", case_id=function_id, payload=payload
        )
        assert expected_key in result["result"], function_id
        assert result["result"]["capability_id"] == function_id
        assert result["execution_authorized"] is False


def test_material_change_invalidates_prior_approval(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "approval-invalidation.db")

    class ApprovalProvider:
        def verify_approval(self, payload):
            return {"verified": True, "approver_id": "reviewer-1",
                    "scopes": ["omega:approval:approve"],
                    "approval_case_id": payload["approval_case_id"],
                    "action": payload["action"]}

    runtime.bind_services({"approval_identity_provider": ApprovalProvider()})
    approval = runtime.execute(
        "002.261", tenant_id="t", case_id="c",
        payload={"action": "approve", "approval_case_id": "approval-1"},
    )
    assert approval["result"]["approval_state"] == "approved"

    change = runtime.execute(
        "002.321", tenant_id="t", case_id="c",
        payload={"changes": [{"field": "scope"}], "material_change": True},
    )
    assert change["state"]["approval_state"] == "pending"

    plan = runtime.execute(
        "002.281", tenant_id="t", case_id="c",
        payload={"approval_case_id": "approval-1", "tasks": [{"task_id": "release"}]},
    )
    assert plan["result"]["plan_created"] is False
    assert plan["result"]["status"] == "blocked_pending_approval"


def test_nested_credentials_are_redacted_before_processing_and_evidence(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "redaction.db")
    result = runtime.execute(
        "002.028", tenant_id="t", case_id="c",
        payload={"source": {"name": "provider", "api_token": "do-not-store"},
                 "facts": ["public fact"]},
    )
    saved = runtime.store.get("t", "c")["state"]["last_input_summary"]["input"]
    assert result["result"]["normalized_data"]["source"]["api_token"] == "[REDACTED]"
    assert saved["source"]["api_token"] == "[REDACTED]"
    assert "do-not-store" not in str(runtime.store.events("t", "c"))


def test_runtime_rejects_reserved_identity_assertions_without_provider(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "reserved-identity.db")
    with pytest.raises(PermissionError):
        runtime.execute(
            "002.261", tenant_id="t", case_id="c",
            payload={"action": "approve", "_identity_verified": True,
                     "_approver_id": "attacker"},
        )


def test_all_500_capability_ids_dispatch_without_missing_contracts(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "all-500-dispatch.db")
    payload = {
        "subject": "Pre-test decision",
        "problem": "Validate every registered decision capability",
        "owner": "operator",
        "source": "pretest",
        "sources": [{"id": "source-1", "verified": True}],
        "source_checks": [{"verified": True}],
        "facts": ["confirmed fact"],
        "assumptions": ["bounded assumption"],
        "unknowns": [],
        "contradictions": [],
        "options": [
            {"option_id": "option-a", "title": "Option A", "impact": 4,
             "confidence": 0.9, "reversibility": 5, "risk": 1, "cost": 10,
             "evidence_refs": ["evidence:a"]},
            {"option_id": "option-b", "title": "Option B", "impact": 3,
             "confidence": 0.8, "reversibility": 4, "risk": 2, "cost": 8,
             "evidence_refs": ["evidence:b"]},
        ],
        "risks": [{"probability": 1, "severity": 1}],
        "baseline": 100,
        "costs": [{"amount": 10}],
        "benefits": [{"amount": 20}],
        "budget": 100,
        "tasks": [{"task_id": "task-1", "duration": 2}],
        "policy_checks": [{"passed": True}],
        "opinions": [{"position": "approve"}],
        "metrics": [{"name": "quality", "target": 90}],
        "actual": {"quality": 85},
        "targets": {"quality": 90},
        "changes": [{"field": "description"}],
        "expected_value": 10,
        "actual_value": 12,
        "integration_checks": [{"healthy": True}],
        "automation_rules": ["rule-1"],
        "triggers": ["trigger-1"],
        "cases": [{"case_id": "case-1"}],
        "health_checks": [{"passed": True}],
        "test_results": [],
        "urgency": 3,
        "priority": 3,
    }
    for item in CATALOG:
        result = runtime.execute(
            item.subfunction_id,
            tenant_id="pretest-all-500",
            case_id=item.subfunction_id,
            payload=payload,
        )
        assert result["subfunction_id"] == item.subfunction_id
        assert result["result"]["capability_id"] == item.subfunction_id
        assert result["execution_authorized"] is False


def test_audit_hash_chain_detects_event_metadata_tampering(tmp_path):
    import sqlite3

    database = tmp_path / "event-tampering.db"
    runtime = OmegaDecisionCenter(database)
    runtime.execute(
        "002.001", tenant_id="audit", case_id="tamper",
        payload={"subject": "Audit", "owner": "operator", "source": "test"},
    )
    with sqlite3.connect(database) as db:
        db.execute("DROP TRIGGER omega_decision_events_no_update")
        db.execute(
            "UPDATE omega_decision_events SET event_type='tampered' WHERE event_id=1"
        )
    integrity = runtime.store.verify_integrity()
    assert integrity["valid"] is False
    assert integrity["reason"] == "event_hash_mismatch"


def test_oversized_decision_payload_is_rejected_before_persistence(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "payload-limit.db")
    with pytest.raises(ValueError, match="1 MB"):
        runtime.execute(
            "002.001", tenant_id="t", case_id="large",
            payload={"subject": "Large", "owner": "operator", "source": "test",
                     "notes": "x" * 1_000_001},
        )
    assert runtime.store.get("t", "large") is None


def test_chain_preflights_all_ids_before_persisting_any_step(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "chain-preflight.db")
    with pytest.raises(KeyError):
        runtime.execute_chain(
            ["002.001", "002.999"], tenant_id="t", case_id="c",
            payload={"subject": "Chain", "owner": "operator", "source": "test"},
        )
    assert runtime.store.get("t", "c") is None
    assert runtime.store.events("t", "c") == []


def test_approval_provider_must_attest_exact_case_and_action(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / "approval-binding.db")

    class MismatchedApprovalProvider:
        def verify_approval(self, payload):
            return {
                "verified": True,
                "approver_id": "reviewer-1",
                "scopes": ["omega:approval:approve"],
                "approval_case_id": "different-case",
                "action": "approve",
            }

    runtime.bind_services({"approval_identity_provider": MismatchedApprovalProvider()})
    with pytest.raises(PermissionError, match="exact approval case"):
        runtime.execute(
            "002.261", tenant_id="t", case_id="c",
            payload={"action": "approve", "approval_case_id": "requested-case"},
        )

def test_omega_control_plane_exposes_native_decision_center(tmp_path):
    from worldcore.kernel import Kernel
    from worldcore.omega import OmegaControlPlane

    kernel = Kernel(tmp_path / "omega-native-decision-center.db")
    omega = OmegaControlPlane(kernel)
    try:
        catalog = omega.list_decision_center_capabilities()
        assert len(catalog) == 500
        assert catalog[0]["subfunction_id"] == "002.001"
        assert catalog[-1]["subfunction_id"] == "002.500"

        result = omega.execute_decision_center_capability(
            "002.001",
            {"subject": "Native OMEGA API", "owner": "operator", "source": "test"},
            tenant_id="native-tenant",
            case_id="native-case",
        )
        assert result["revision"] == 1
        assert result["execution_authorized"] is False
    finally:
        omega.execution_function_runtime.tasks.close()
        kernel.close()
