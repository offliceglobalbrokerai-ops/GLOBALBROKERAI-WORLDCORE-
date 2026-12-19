# Linux Runtime Verification X

## Purpose

The module \`worldcore.kernel.linux_runtime_verifier\` adds a read-only probe
for selected kernel-enforced properties of an already-running Linux workload.
It complements the existing cgroup, Bubblewrap, namespace and seccomp command
builders.

## What it checks

- \`NoNewPrivs=1\` and \`Seccomp=2\` in the process status record;
- distinct user, mount, PID, network, IPC and UTS namespace inode identifiers
  compared with the host process;
- exact cgroup v2 membership and process attachment;
- read-back equality for CPU, memory and PID limits;
- read-only options on the process root mount in the mount table.

Any failed check blocks the report. The verifier is deliberately read-only: it
does not launch a process, change cgroup settings, install seccomp filters, or
create namespaces.

## Security boundary

A passing report is a point-in-time observation for one PID. It does not prove
continuous enforcement, tenant isolation across the whole application, safety
of the workload, or correctness of every mount and syscall policy. A privileged
operator may alter runtime state after the probe. Production use still requires
a trusted launcher, continuous lifecycle controls, adversarial integration
tests and independent security assessment.

## Tests

The tests use synthetic procfs and cgroup fixtures. They validate parsing and
fail-closed decisions; they are not evidence that a real Linux host enforces
the sandbox correctly.
