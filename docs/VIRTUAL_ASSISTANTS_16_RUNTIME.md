# WORLD CORE X — 16 Virtual Assistants Runtime

Status: first executable scheduling layer; not an autonomous AI workforce and not a
claim that 16 model instances run simultaneously.

## Logical roles

The runtime defines 16 independently addressable roles: coordinator, baseline,
algorithm optimization, test generation, security, memory/resources, reliability,
architecture, API/identity, plugins/sandbox, storage, AI orchestration, performance,
documentation, independent replication, and integration gate.

Each role becomes executable only after the application explicitly registers a
trusted handler. The runtime does not silently call a cloud service, execute
model-generated code, or grant kernel capabilities.

## Device profile

Default profile is 16 logical roles, 2 concurrent handlers, and 8 total queued plus
running tasks. Reduce concurrency to 1 if Android reports memory pressure. A host
with measured spare resources may explicitly configure a larger worker count up to
16. Android memory expansion/storage swap is not equivalent to physical RAM.

## Execution and safety

- Bounded thread pool and bounded pending queue; overload is rejected.
- Handler registration is explicit and duplicate registration is rejected.
- Results preserve task and assistant identifiers.
- Shutdown rejects new work and can cancel queued work.
- No autonomous Git writes, branch creation, merge, deploy, credentials, or
  generated-code execution.
- This scheduler is process-local, not a distributed queue or OS sandbox.
  Multi-process/global quotas require a separate verified implementation.

## Run tests

Run: python -m pytest tests/test_virtual_assistants.py

These tests must be executed in the target environment before the runtime is
considered verified. No GitHub Actions workflow is required or permitted.
