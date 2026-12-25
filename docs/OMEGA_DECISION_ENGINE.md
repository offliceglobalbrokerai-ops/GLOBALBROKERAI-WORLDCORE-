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


## Operational task prioritization

POST /omega/decisions/prioritize accepts 1–100 work items and ranks them using impact, urgency, risk, whether the task blocks other work, and unresolved dependency count.

The score is:
impact × 20 + urgency × 25 + risk × 15 + blocking_bonus × 20 − dependency_count × 5.

Only items in ready or queued state can be recommended as the next actionable task. Blocked, in-progress and approval-waiting items remain visible but cannot be selected as the next actionable item. The result is a ranking only: execution remains disabled and operator review remains required.

## Agent registry visibility

The live OMEGA panel displays all 40 declared specialist roles and whether the host has explicitly registered a runtime handler for each role. A role without a handler is metadata only and cannot run tasks. Registry visibility does not grant kernel capabilities or credentials.

## Test coverage added

- Deterministic alternative scoring, evidence and budget gates.
- Human review on ties, missing evidence and high-risk alternatives.
- API persistence and execution-disabled response.
- Task priority ordering, blocked-task exclusion and invalid-input handling.
- Per-agent handler readiness in the 40-role registry.

Tests have been added to the repository but have not yet been executed in this session.
