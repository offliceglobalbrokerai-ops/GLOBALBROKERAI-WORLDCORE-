# 002. OMEGA Decision Center

## Main function
002. OMEGA Decision Center coordinates 500 individually addressable decision capabilities (002.001–002.500) in 25 groups of 20.

## Runtime
- One OmegaDecisionCenter runtime registers one bound handler for every catalog entry.
- execute() runs one selected capability in a tenant-scoped decision case.
- execute_chain() passes the prior result into the next capability and uses the same durable case state.
- SQLite stores revisioned case state and append-only execution evidence.
- Stale writes are rejected by expected-revision checks.
- Approval and rejection actions require explicit authorization; consequential decisions are not autonomously approved.
- Critical-risk input to capability 002.133 is blocked.

## Python API
    from worldcore.omega_decision_center import OmegaDecisionCenter
    center = OmegaDecisionCenter('omega-decisions.sqlite3')
    catalog = center.list_subfunctions()
    result = center.execute('002.001', tenant_id='authenticated-account',
                            case_id='decision-case-123',
                            payload={'action': 'open', 'source': 'api'})
    chain = center.execute_chain(['002.001', '002.021', '002.041', '002.061'],
                                 tenant_id='authenticated-account',
                                 case_id='decision-case-123',
                                 payload={'request': 'evaluate options'})

## Verification
Run locally without GitHub Actions: python -m pytest tests/test_omega_decision_center.py

The catalog and runtime are implemented as a connected baseline. Domain-specific analysis, external system integrations, and production authorization adapters must be implemented and verified before every capability is described as production-complete.