# OMEGA decision engine

## Decision evaluation

POST /omega/decisions/evaluate evaluates 2–10 explicit alternatives against a transparent, deterministic scoring model. Each option supplies impact, confidence, reversibility, risk, cost and evidence references. An optional budget applies a fixed penalty to options over budget.

The score is:
impact × 20 + confidence × 25 + reversibility × 10 + cost_efficiency × 5 − risk × 10 − budget_penalty.

The response includes each score component, ranked alternatives, reason codes, evidence references, approval requirement and a unique decision ID. A score tie, missing evidence for the leading option, or all options exceeding the budget produces needs_human_review and no selected winner.

## Authority boundary

- The evaluator recommends; it does not make an irreversible or legally binding decision.
- Every result sets execution_authorized=false and human_decision_required=true.
- High risk, low reversibility or an external effect requires explicit human approval.
- The evaluator does not call agents, tools, providers, payment systems or kernel mutation APIs.
- The evaluator is deterministic and auditable; it is not general intelligence and does not infer facts not supplied as evidence.

## Verification

Regression tests: tests/test_omega_decision.py. Local test execution is required before marking this feature verified.
