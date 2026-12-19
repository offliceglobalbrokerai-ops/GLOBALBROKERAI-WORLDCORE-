# Linux Runtime Verification X

## Purpose

This module inspects selected kernel-exposed properties of an already-running
Linux workload. It complements cgroup, Bubblewrap, namespace and seccomp
command builders. It is not a process launcher or sandbox implementation.

## Required checks

- NoNewPrivs=1 and Seccomp=2 in the process status record;
- distinct user, mount, PID, network, IPC and UTS namespace inode identifiers
  compared with the host process;
- exact cgroup v2 membership, process attachment and read-back resource limits;
- read-only process root mount;
- stable Linux process start-time identity before and after inspection.

A failed check appears in blockers. verify_or_raise raises an exception instead
of returning a passing result when any required check fails.

## Evidence fingerprint

The report includes a UTC timestamp, process start-time ticks and SHA-256 over
the canonical report body. This fingerprint detects accidental report changes;
it is not a digital signature, trusted timestamp, or proof that the inspected
kernel state was truthful.

## Security boundary

A passing report is a point-in-time observation for one PID. It does not prove
continuous enforcement, tenant isolation across the whole application, safety
of the workload, or correctness of every mount and syscall policy. A privileged
operator may alter runtime state after the probe. Production use still requires
a trusted launcher that invokes verification before untrusted code is released,
continuous lifecycle controls, adversarial integration tests and independent
security assessment.

The synthetic procfs/cgroup tests validate parsing and fail-closed decisions;
they do not prove that a real Linux host enforces the sandbox correctly.
