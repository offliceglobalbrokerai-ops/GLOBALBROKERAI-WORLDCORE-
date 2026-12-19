# WORLD SELF-EVOLVING ENGINE X — bounded proposal generation

## Implemented component

`AlgorithmEvolutionEngine` creates deterministic candidate configurations by
applying explicitly supplied numeric parameter mutations to a JSON-compatible
baseline. Each mutation has a dotted parameter path, delta, and inclusive
minimum/maximum bounds. Out-of-range variants are rejected rather than clamped.
Candidate IDs and configuration fingerprints are content-derived.

## Safety boundary

This is configuration-space exploration, not autonomous source-code generation.
It does not load or execute generated code, discover arbitrary new algorithms,
or prove a candidate is better. It accepts only bounded, explicit numeric
mutations. The resulting variants must be evaluated separately by
`AlgorithmLab` using representative, held-out, and adversarial datasets.

The evaluator functions in `AlgorithmLab` remain trusted in-process code;
hard CPU, memory, wall-clock, and side-effect isolation are not provided here.

## Tests

Regression tests cover deterministic output, base immutability, bounds rejection,
nested parameter updates, content fingerprints, invalid parameters, duplicate
paths, and mutation limits.
