# WORLD AUTONOMOUS IMPROVEMENT CONTROLLER X

## Purpose
Connect bounded adversarial input generation to the experimental evaluation engine.
For each generated input, a trusted operator-supplied oracle defines the expected
output. Explicitly registered candidate evaluators are compared with a baseline.

## Decision rule
A candidate is labelled `improvement_candidate` only when the highest-ranked
candidate is not the baseline, its repeated-trial score is stable, and its mean
score exceeds the baseline by the configured minimum margin. Otherwise the result
is `no_proven_improvement`.

## Safety and limitations
- The oracle and evaluators are trusted in-process callables.
- This module does not isolate CPU, memory, time, network, or side effects.
- Oracle correctness is not independently established.
- The result is bounded to the generated cases and configured trials.
- A candidate label is not production approval or proof of general superiority.
