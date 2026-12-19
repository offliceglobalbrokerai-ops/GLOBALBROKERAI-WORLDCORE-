# WORLD AUTONOMOUS CORE X

## Scope

The first executable orchestration slice provides a deterministic, bounded
work-plan DAG runner. It validates the complete plan before invoking any
handler, uses stable topological ordering, requires an explicit authorization
callback for each task, blocks dependents after denial/failure, validates
JSON-compatible inputs and outputs, and emits a content-addressed execution
report.

## Security boundary

- This is orchestration of registered trusted application handlers, not an
  autonomous AI model and not a plugin sandbox.
- It does not generate or modify source code, install dependencies, or grant
  capabilities.
- Handlers performing plugin or external work must call the existing kernel
  execution gateway and configured sandbox supervisor.
- The authorization callback must be connected to an authenticated policy
  service in production. A caller-supplied callback is not itself an identity
  system.
- The report digest detects accidental or later content changes only; it is
  not a digital signature, trusted timestamp, durable audit record, or proof
  that a handler's claims are true.
- Execution is sequential and in-process. There is no durable checkpointing,
  distributed scheduling, retry, timeout, or crash recovery in this slice.

## API

Register trusted handlers with `register_handler(name, callable)`, construct
a `WorkPlan` with a tenant ID and immutable tuple of `WorkItem` values, then
call `execute(plan)`. Authorization must return exactly `True`; exceptions
and all other values deny execution.

## Acceptance

The unit tests cover deterministic dependency ordering, cycle and dependency
validation, task bounds, authorization denial, dependent blocking, handler
failure, JSON safety, and report digest reproducibility. Production readiness
requires authenticated policy integration, durable execution state, sandboxed
handler delegation, operational telemetry, and independent adversarial review.
