# WORLD ADVERSARIAL TEST CASE GENERATOR X

## Purpose
Generate deterministic, bounded JSON input variations from operator-supplied seed
objects. Supported mutations include empty objects/arrays/strings, singleton arrays,
integer boundary neighbors, boolean flips, null alternatives, and Unicode strings.

## Guarantees
- Stable ordering and deterministic output for identical inputs.
- Explicit hypothesis and plan linkage.
- Per-case SHA-256 input fingerprints and report digest.
- Configurable maximum case count, traversal depth, and string length.
- No source-code generation or execution.

## Limitations
Generated cases are not exhaustive fuzzing and do not have expected outputs. An
independent oracle is required to judge correctness. Seed provenance is not verified.
This generator does not provide CPU/memory/time isolation for downstream evaluators.
