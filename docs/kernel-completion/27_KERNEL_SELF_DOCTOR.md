# Kernel Self-Doctor

## Purpose

Kernel Self-Doctor is a read-only diagnostic interpretation layer for the WORLDCORE kernel. It consumes the existing `KernelHealthMonitor.report()` snapshot and returns prioritized findings, concise explanations, bounded evidence, and recommended operator actions.

## Current behavior

- Checks the existing health report without changing kernel state.
- Prioritizes database-integrity and audit-chain failures as critical.
- Reports module dependency and orphaned capability-grant problems as high severity.
- Treats unavailable or unverified optional sandbox execution as informational when the health report identifies a metadata-only or unverified launcher mode. It does not claim that plugin execution is safe.
- Handles monitor exceptions and malformed check output without exposing exception messages or arbitrary payloads.
- Marks every finding with `automatic_repair: false`; no repair, configuration write, module transition, grant change, shell command, or file mutation is performed.

## API

```python
from worldcore.kernel import Kernel

kernel = Kernel("data/worldcore.db")
report = kernel.self_doctor.diagnose()
print(report["status"])
for finding in report["findings"]:
    print(finding["severity"], finding["title"])
    print(finding["recommendation"])
```

The report contains a UTC generation timestamp, overall status, check/finding counts, deterministically prioritized findings, priority-band counts, and the underlying health snapshot. See [Self-Doctor Finding Prioritization](30_SELF_DOCTOR_FINDING_PRIORITIZATION.md) for the fixed-severity model and its limitations.

## Safety boundary

This release is diagnosis and recommendation only. It does not automatically repair the kernel. Any future repair executor must be a separate reviewed capability with explicit operator approval, a pre-change recovery point, a constrained allowlist of repair operations, and post-change verification. A successful diagnostic report is not a security certification and does not attest OS sandbox enforcement.

## Installation

From the repository root in the target environment (Python 3.11 or newer):

```bash
python -m pip install -e ".[dev]"
```

## Tests and lint

```bash
python -m pytest -q tests/test_kernel_self_doctor.py tests/test_kernel.py
python -m ruff check worldcore/kernel/self_doctor.py worldcore/kernel/runtime.py worldcore/kernel/__init__.py tests/test_kernel_self_doctor.py
```

These commands are instructions, not evidence that the tests or lint have already been executed. Target-device execution is still required.
