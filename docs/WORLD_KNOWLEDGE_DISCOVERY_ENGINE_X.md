# WORLD KNOWLEDGE DISCOVERY ENGINE X

## Purpose

A bounded research registry for questions, falsifiable hypotheses, proposed
test plans, explicit human review, and hash-linked event evidence.

## Workflow

1. Register a scoped research question.
2. Propose a hypothesis with rationale and operator-supplied provenance references.
3. Require an explicit reviewer decision with a reason.
4. Permit test-plan registration only after approval.
5. Export a deterministic snapshot with a SHA-256-linked event chain.

## Safety and evidence limits

The component does not crawl external sources, verify provenance URLs, prove
novelty, decide scientific truth, or execute test plans. Approval is a workflow
control, not a correctness certificate. The current registry is in-memory;
durable storage, authenticated reviewer identities, and independent source
verification remain future integration requirements.
