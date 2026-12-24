# Self-Doctor Finding Prioritization

## Purpose

Self-Doctor now returns findings in a deterministic, explainable priority order. The
prioritizer is a pure transformation: it copies input mappings, adds priority metadata,
and sorts the copies. It does not access the kernel, storage, filesystem, network, or
repair planner.

## Priority model

The model is named `fixed-severity-v1`. Its numeric score is an ordinal sorting aid,
not a probability, percentage, CVSS score, or prediction.

| Severity | Priority | Score | Interpretation |
|---|---:|---:|---|
| critical | P0 | 100 | Immediate operator attention; preserve evidence before changes |
| high | P1 | 80 | Address after P0 findings |
| medium | P2 | 60 | Schedule investigation and remediation |
| low | P3 | 40 | Track for planned maintenance |
| info | P4 | 10 | Informational; no core-kernel fault is asserted |

Unknown or missing severity is conservatively escalated to high (P1) and explicitly
marked in `priority_reason`. This avoids silently hiding new finding types.

Findings are sorted by descending score, then by check identifier and title. A
1-based `priority_rank` is assigned after sorting. The tie-break rules make output
stable for the same input.

## Output fields

Each finding includes the existing fields plus:

- `priority`: P0 through P4.
- `priority_score`: fixed ordinal score from the table above.
- `priority_rank`: deterministic 1-based position in this report.
- `impact`: qualitative impact label associated with severity.
- `priority_reason`: explanation for the assigned band.
- `priority_model`: `fixed-severity-v1`.
- `priority_score_is_probability`: always `false`.
- `evidence_status`: `structured` or `partial`; this is not a confidence probability.

The report also contains `priority_summary`, with model metadata and counts for every
priority band, including bands with zero findings. Existing severity counts and
overall health status remain available and unchanged.

## API

The existing read-only endpoint remains:

```http
GET /kernel/self-doctor
```

The Python entry point remains:

```python
report = kernel.self_doctor.diagnose()
for finding in report["findings"]:
    print(
        finding["priority_rank"],
        finding["priority"],
        finding["check"],
        finding["priority_reason"],
    )
```

The prioritizer is also available as
`worldcore.kernel.KernelFindingPrioritizer`.

## Safety and limitations

- Prioritization never performs repair or changes kernel state.
- It does not trust diagnostic text as executable instructions.
- It does not estimate attack likelihood or claim a quantitative risk probability.
- The model uses the health check's severity mapping, not asset criticality,
  exploitability, business impact, time sensitivity, or dependency blast radius.
- `evidence_status` describes whether the finding contains structured evidence; it
  does not prove that the underlying diagnosis is correct.
- Operators must review the underlying evidence before authorizing any repair.
- This is a deterministic triage model, not a security certification or a substitute
  for a formal risk assessment.

The design follows the general risk-management principle that prioritization should
be explainable and consider impact and available evidence. The present kernel model
deliberately avoids inventing likelihood values where the health monitor does not
supply them.

## Tests

Run locally from the repository root:

```bash
python -m pytest -q tests/test_kernel_prioritization.py tests/test_kernel_self_doctor.py
python -m ruff check \\
  worldcore/kernel/prioritization.py worldcore/kernel/self_doctor.py \\
  tests/test_kernel_prioritization.py tests/test_kernel_self_doctor.py
```

The repository write does not execute these commands. Results must be recorded only
after they have been run in a supported Python environment.
