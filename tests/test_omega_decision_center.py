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
    result = runtime.execute('002.001', tenant_id='tenant-a', case_id='case-1', payload={'action': 'open', 'source': 'api'})
    assert result['main_function'] == MAIN_FUNCTION
    assert result['revision'] == 1
    assert result['status'] == 'processed'
    events = runtime.store.events('tenant-a', 'case-1')
    assert len(events) == 1 and events[0]['subfunction_id'] == '002.001'

def test_execute_chain_connects_outputs_between_subfunctions(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    result = runtime.execute_chain(['002.001', '002.021', '002.041', '002.061'], tenant_id='tenant-a', case_id='case-chain', payload={'request': 'choose a safe option'})
    assert result['executed_count'] == 4
    assert result['final_state']['revision'] == 4
    assert result['final_state']['state']['last_subfunction_id'] == '002.061'
    assert len(runtime.store.events('tenant-a', 'case-chain')) == 4

def test_tenant_state_and_evidence_are_isolated(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    runtime.execute('002.001', tenant_id='tenant-a', case_id='same', payload={'value': 'A'})
    runtime.execute('002.001', tenant_id='tenant-b', case_id='same', payload={'value': 'B'})
    assert runtime.store.get('tenant-a', 'same')['state']['last_payload']['value'] == 'A'
    assert runtime.store.get('tenant-b', 'same')['state']['last_payload']['value'] == 'B'
    assert len(runtime.store.events('tenant-a', 'same')) == 1
    assert len(runtime.store.events('tenant-b', 'same')) == 1

def test_revision_conflict_rejects_stale_write(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    runtime.execute('002.001', tenant_id='t', case_id='c', payload={'value': 1})
    with pytest.raises(ValueError, match='revision conflict'):
        runtime.execute('002.002', tenant_id='t', case_id='c', payload={'value': 2}, expected_revision=0)

def test_approval_requires_explicit_authorization(tmp_path):
    runtime = OmegaDecisionCenter(tmp_path / 'decisions.db')
    with pytest.raises(PermissionError):
        runtime.execute('002.261', tenant_id='t', case_id='c', payload={'action': 'approve'})
    result = runtime.execute('002.261', tenant_id='t', case_id='c', payload={'action': 'approve', 'authorized': True})
    assert result['status'] == 'processed'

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
    runtime.execute('002.001', tenant_id='t', case_id='c', payload={'v': 1})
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
