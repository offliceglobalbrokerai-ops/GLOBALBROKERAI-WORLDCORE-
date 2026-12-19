# WORLD EXPERIMENTAL INTELLIGENCE ENGINE X

## Purpose
A bounded experiment runner for comparing explicitly registered trusted evaluators
against operator-supplied standard, boundary, and adversarial cases. It supports
repeated trials, aggregate score summaries, deterministic case fingerprints, and
a SHA-256 hash-linked event chain.

## Execution model
- Evaluators must be explicitly registered Python callables.
- No generated source, dynamic imports, shell commands, or AI-authored code is executed.
- Inputs and outputs must be finite JSON-compatible values.
- Candidate, case, and trial counts are bounded by constructor limits.
- Exceptions and non-JSON outputs are captured as failed case results.
- Ranking uses mean pass ratio, then candidate ID for deterministic tie-breaking.
- Reports contain hypothesis/plan references and operator-supplied provenance.

## Evidence
The report includes a canonical case digest, per-trial results, aggregate summaries,
and an append-only hash-linked event sequence. The report digest detects accidental
changes when independently recomputed; it is not a digital signature or trusted timestamp.

## Important limitations
- The runner does not authenticate hypothesis approval or verify plan IDs against
  the knowledge-discovery registry; callers must enforce that workflow gate.
- Boundary and adversarial labels/cases are supplied by the operator, not generated
  automatically.
- Evaluators run in-process. This module does not enforce CPU, memory, wall-clock,
  filesystem, network, or side-effect isolation.
- Provenance is not independently verified and evidence is not durably stored.
- Scores describe only the supplied cases and trials; they do not prove novelty,
  general correctness, or superiority to external systems.
- Production use requires an isolated launcher, durable evidence store, signed
  attestations, authenticated reviewers, and independent benchmark validation.
