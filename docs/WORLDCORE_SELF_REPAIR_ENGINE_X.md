# WORLDCORE SELF-REPAIR ENGINE X

## Purpose

A permanent Free Core, offline diagnostic planner that classifies supplied CI/test output and creates deterministic, reviewable repair plans.

## Current capabilities

- Classifies common test, import/dependency, syntax, policy, timeout/resource, network, and security/integrity failures.
- Produces stable SHA-256 fingerprints and bounded repair checklists.
- Requires human approval for every proposed repair.
- Marks security/integrity issues as requiring security review.
- Uses only the Python standard library and local input.

## Safety boundaries

- Does not run shell commands or tests.
- Does not write, modify, or commit source files.
- Does not install dependencies or access the network.
- Does not weaken Free Core policy to make tests pass.
- Does not guarantee detection or repair of every defect.
- A proposed repair is guidance, not a verified patch.

## Example

```python
from worldcore.kernel.self_repair import SelfRepairEngine

report = SelfRepairEngine().report("FAILED tests/test_example.py::test_case - AssertionError")
print(report)
```

## Next integration stage

Connect CI diagnostics to this planner through a read-only workflow artifact. Keep patch generation and application as separate, approval-gated operations; validate every patch in isolated CI before considering integration.
