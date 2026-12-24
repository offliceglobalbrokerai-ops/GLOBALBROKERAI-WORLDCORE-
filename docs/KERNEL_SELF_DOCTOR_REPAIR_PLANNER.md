# Kernel Self-Doctor and Repair Planner

## Scope

The Kernel Self-Doctor converts the existing `KernelHealthMonitor` report into stable, severity-ranked findings. Diagnosis is read-only and does not change module state, grants, storage, processes, or host configuration.

The Repair Planner creates plans only from explicitly registered operations. It does not infer a command from diagnostic text and has no shell, dynamic-import, arbitrary-file-write, network, or privilege-escalation facility.

## Workflow

1. Run `KernelSelfDoctor(kernel).diagnose()`.
2. Review finding IDs, severity, evidence, and impact.
3. Register a narrowly scoped `RepairOperation` with an explicit apply handler, verification predicate, risk classification, and rollback handler when reversible.
4. Build a plan from proposals referencing known finding IDs.
5. Stage the exact plan and deliver the one-time approval token to the authorized operator through the caller's trusted UI.
6. Approve with the token and a non-empty operator identity.
7. Execute. Each operation is checked against its registered risk/reversibility and its postcondition.
8. On failure, completed reversible operations are rolled back in reverse order. An operator may also explicitly roll back a completed plan.

## Risk and safety boundaries

- Plan creation never executes changes.
- Execution without explicit approval is rejected.
- Unknown operations, unknown findings, duplicate proposals, invalid JSON parameters, and risk mismatches are rejected.
- Reversible operations must provide rollback.
- Irreversible operations require explicit registration and approval; the framework does not promise rollback for them.
- No built-in operation changes host OS security settings, deletes user data, alters credentials, changes licenses, or executes arbitrary code.
- Approval state and rollback handles are currently process-local. A production deployment must persist plan state, approval attribution, and recovery journal transactionally before enabling operations that outlive one process.
- Audit callbacks are provided for integration with the kernel audit journal. A production adapter must fail closed if privileged audit recording fails.

## Current implementation limits

This is a safe framework, not a claim that every kernel fault can be repaired automatically. It currently provides diagnosis, prioritization, allow-listed plan construction, explicit approval, verification, and reversible rollback primitives. No default repair operations are registered. OS sandbox readiness remains an external verification gate; Self-Doctor cannot certify namespaces, seccomp, cgroups, filesystem/network isolation, or process-tree containment.

## Tests

Run the focused suite with:

```bash
python -m pytest tests/test_kernel_self_doctor.py -q
```

A passing unit suite does not replace full-suite, Linux integration, adversarial security, or release acceptance testing.


## API

The local API exposes `GET /kernel/self-doctor` for the same read-only report. It returns the overall metadata-kernel health, prioritized findings, evidence, and a safe recommended next step. It does not expose arbitrary repair-handler registration or an unauthenticated repair-execution endpoint. Approval/execution remains an in-process privileged integration until durable plan storage, role enforcement, and restart-safe rollback records are implemented.


## Workspace panel

The main workspace includes a Kernel Self-Doctor panel backed by `GET /kernel/self-doctor` and `GET /kernel/repairs/operations`. It displays severity, evidence summary, recommended next steps, and the reviewed repair-operation catalogue. The panel does not expose a generic command runner or execute a repair from a diagnostic finding.


## Privileged repair API

- `POST /kernel/repairs/plans` creates and stages a plan from current finding IDs and allow-listed operation names.
- `POST /kernel/repairs/plans/{plan_id}/approve` requires the one-time approval token.
- `POST /kernel/repairs/plans/{plan_id}/execute` executes only an approved plan.
- `POST /kernel/repairs/plans/{plan_id}/rollback` attempts a reverse-order rollback and reports irreversible or failed rollback items.

All four mutation endpoints require an authenticated platform OMEGA operator (`WORLDCORE_OMEGA_ADMINS`). Approval and execution are separate requests. Audit records include the requesting/approving operator identity. Plans, tokens, and rollback handles remain in process memory; a restart discards them. Do not register production repair operations until durable plan journaling and restart recovery are implemented and tested.
