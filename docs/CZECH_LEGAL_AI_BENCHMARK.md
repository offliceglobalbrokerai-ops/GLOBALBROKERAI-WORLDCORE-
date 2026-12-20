# CZ Legal AI Benchmark X

## Purpose
Scores structured outputs from a legal AI system against an explicitly reviewed
gold set. Supported tasks are provision retrieval, citation resolution, temporal
version selection, amendment relation retrieval, evidence grounding, and safe
abstention.

## Gold-set requirements
Every case requires a unique case ID, supported task type, `review_status=reviewed`,
reviewer identity, and source reference. Gold answers are supplied by the benchmark
owner and are not generated or legally approved by this module.

## Metrics
- Overall and per-task accuracy.
- Provision retrieval precision, recall and F1.
- Answer and abstention rates.
- Missing predictions count as incorrect; unknown prediction IDs are rejected.
- Canonical hashes identify the gold definition, submitted predictions, and report.

## Safety and limitations
This is a deterministic structured evaluator, not a language-model judge. It does
not measure legal reasoning quality from free-form prose, verify source references,
or prove the gold labels are legally correct. Real benchmark cases require qualified
human review and traceable official evidence. A passing fixture test is not a
production accuracy result. No model is run and no legal correctness or production
readiness is certified.
