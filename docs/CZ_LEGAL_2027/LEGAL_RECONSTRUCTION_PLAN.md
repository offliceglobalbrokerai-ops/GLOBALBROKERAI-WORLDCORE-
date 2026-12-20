# Legal reconstruction planning layer

## Purpose

`worldcore/legal_reconstruction_plan.py` creates a dated, source-linked plan of
potential amendment steps from normalized e-Sbírka records. It is an intermediate
validation layer between the consolidation audit and any future legal-text assembler.

## Preconditions for each step

A step is included only when all of the following hold:

1. The requested date and the source effective-from date are real ISO calendar dates.
2. The effective-from date is on or before the requested date.
3. The instruction code is present in the verified instruction catalog.
4. Amendment, source and target endpoints each resolve to exactly one IRI.
5. Every endpoint resolves to an imported `version_fragment` record.

Unresolved, ambiguous, malformed or undocumented data is reported as a blocker.
Future-dated steps are excluded from the plan for the requested date.

## Output and safety

Each step retains the source relation IRI, effective date, instruction code,
normalized operation class and all three fragment IRIs. Steps are ordered by
effective date and source IRI for deterministic review.

The output explicitly sets `text_assembled=false` and
`automatic_execution=false`. The module does not mutate legal text, infer missing
instructions, resolve legal conflicts, or determine legal effect beyond the
source-provided date. `ready_for_human_review` means only that this limited plan
passed its technical preconditions; it is not legal approval or proof of a complete
consolidated text.

## Local tests

```bash
python -m pytest tests/test_legal_reconstruction_plan.py
```

The test is local-only. No network, GitHub Actions, downloads or installs are used.
