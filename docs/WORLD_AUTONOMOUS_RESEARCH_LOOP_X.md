# WORLD AUTONOMOUS RESEARCH LOOP X

## Architecture
The workflow gate defines ten sequential lifecycle stages, each with ten explicit
controls (100 controls total):

1. Question — scope, ownership, inputs, constraints, risk, evidence, reviewability, bounds, version, decision.
2. Hypothesis — same ten control dimensions applied to a falsifiable hypothesis.
3. Provenance — source references and their review trail.
4. Review — approval decision and reviewer evidence.
5. Plan — experiment objective and bounded method.
6. Test cases — standard, boundary, and adversarial case coverage.
7. Candidates — identity, version, constraints, and eligibility.
8. Execution — execution receipt, environment, policy, and outcome evidence.
9. Evaluation — metrics, repeatability, comparison, and limitations.
10. Publication — final report, approvals, reproducibility, and release decision.

## Enforcement
Stages must be recorded in order. Each stage requires exactly its ten named checks,
all explicitly true, at least one evidence reference, and a non-empty decision.
The event chain is SHA-256 linked and the snapshot has a deterministic digest.

## Integration boundary
This gate is a workflow/evidence coordinator. It does not itself fetch or authenticate
references, verify reviewer identity, launch sandboxed processes, run experiments,
or prove the assertions true. Production integration must bind these checks to
authenticated services, the trusted execution pipeline, durable storage, and signed
attestations. A hash chain is not a signature or trusted timestamp.
