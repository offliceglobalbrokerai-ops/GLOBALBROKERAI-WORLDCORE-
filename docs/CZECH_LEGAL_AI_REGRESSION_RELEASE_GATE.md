# CZ Legal AI Regression & Release Gate X

## Purpose
Compare a candidate structured benchmark report with a baseline and block release
when measurable regressions or required local checks are missing or unsuccessful.

## Gate rules
- Both benchmark reports must pass their canonical report-hash verification, and their overall and per-task accuracy values must be within 0..1.
- By default, baseline and candidate must use the same benchmark definition hash.
- Overall accuracy drop must not exceed the configured maximum (default 0.02).
- Configured per-task accuracy thresholds must be met.
- Every required check must exist, have status `passed`, and include an evidence reference.
- A check marked `not_run` is not a pass. Missing checks block release.

## Output
The decision contains baseline/candidate run IDs and versions, score comparisons,
release evidence, blocker codes, and a deterministic decision hash.

## Limitations
The gate evaluates submitted reports and evidence metadata; it does not execute
pytest, security scans, or deployment. Evidence references are not independently
authenticated by this module. A successful decision only approves a release
candidate under the supplied policy. It does not certify legal correctness,
production readiness, or authorize deployment.
