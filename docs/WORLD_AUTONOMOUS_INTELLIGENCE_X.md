# WORLD AUTONOMOUS INTELLIGENCE X — Algorithm Lab

## Implemented slice

The first algorithm-research component is a bounded, deterministic experiment
runner. Trusted evaluators are registered explicitly; candidates are evaluated
against fixed JSON-compatible cases; failures are isolated per candidate;
results are ranked by pass ratio with deterministic tie-breaking; and the
report includes a SHA-256 evidence fingerprint.

## Security and scientific limits

- No arbitrary Python source, plugins, shell commands, or generated code are
  dynamically executed by this lab.
- Evaluators are trusted in-process callables. They must be pure and bounded;
  this version does not enforce CPU, memory, wall-clock, or side-effect limits.
- A score describes only the supplied cases. It is not a proof of correctness,
  generalization, novelty, or superiority on unseen data.
- The report digest detects content changes but is not a signature, trusted
  timestamp, or independent audit.
- Production research requires sandboxed evaluator execution, dataset lineage,
  statistical validation, adversarial cases, reproducibility controls, and
  independent review.

## API

Create `AlgorithmLab`, register uniquely named trusted evaluator functions,
and call `run(experiment_id=..., cases=...)` with a bounded sequence of
`EvaluationCase` objects. Each evaluator receives a fresh shallow copy of the
case input. Outputs must be finite JSON-compatible values.

## Acceptance

Tests cover deterministic ranking, tie-breaking, exception isolation,
invalid outputs, duplicate IDs, empty experiments, and candidate/case limits.
