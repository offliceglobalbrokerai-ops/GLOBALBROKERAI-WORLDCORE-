# Unified Kernel Remediation

Canonical working branch: `integration/kernel-remediation-20261223`

This branch is the single integration track for the kernel remediation work.
It is not a production release and must not be merged into `main` until the
required review and runtime tests have passed.

## Integrated source changes in this branch

- Starts from the reviewed tenant/identity workstream, including tenant-scoped
  permissions, durable plugin revocation generations, launch serialization,
  package path binding, archive streaming limits, and conservative process
  recovery.
- Integrates worker lease fencing and bounded heartbeat shutdown from
  `work/01-worker-lease-heartbeat-20261223`.
- Adds a production-readiness evaluator separate from local control-plane
  health. `/kernel/status` now exposes `production_status`,
  `production_ready`, and `production_blockers`.
- Adds ten explicit production gates. Each gate requires a `verified` status
  plus an evidence reference, verifier identity, and verification timestamp.
  Missing or merely configured evidence is reported as `unverified`; a
  configured launcher is not accepted as proof of OS isolation.

## Required production gates

1. Host OS sandbox enforcement.
2. Linux namespaces.
3. Seccomp enforcement.
4. Filesystem isolation.
5. Network isolation.
6. cgroups v2 resource limits.
7. Process-tree containment.
8. Externally signed audit checkpoints.
9. Independent security review.
10. Full repository test suite.

The readiness evaluator is an evidence gate, not a sandbox implementation or
a security verifier. Evidence metadata alone is never sufficient: a trusted,
host-controlled verifier must explicitly return the literal boolean `True`
for each gate. No trusted production verifier is currently wired into the
kernel API, so the API correctly remains `not_ready`.

## Remaining blockers

- No production OS sandbox has been implemented and independently verified.
- Linux namespaces, seccomp, filesystem/network isolation and cgroups v2 have
  not been demonstrated on a supported host.
- Same-host process recovery still has a process-creation crash window and
  cannot contain descendants that escape their process group.
- Cross-host worker coordination and distributed scheduling are not complete.
- Approval quorum/key lifecycle and externally anchored audit integrity need
  separate security review and acceptance tests.
- The lease/heartbeat worker implementation and its expanded regression tests
  have been copied into this integration branch. Other worker workstreams,
  authority/quorum, audit anchoring, and release workstreams are not yet fully
  reconciled.

## Verification status

- Source files and branch contents reviewed through GitHub.
- Regression tests have been added to the focused test runner.
- Tests have NOT been executed in this environment.
- No GitHub Actions, merge, or deployment has been performed.
- Production readiness remains `not_ready`.
