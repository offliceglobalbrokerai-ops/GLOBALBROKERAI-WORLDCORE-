# Kernel Completion 03 — Execution Gateway, Sandbox and Resource Enforcement

**Purpose:** provide a fail-closed, measurable boundary for executing third-party modules without running untrusted code inside the API process.
**Existing implementation:** `worldcore/kernel/execution.py`, `resources.py`, `linux_sandbox_profile.py`, `linux_namespaces.py`, `linux_seccomp.py`, `cgroup_v2.py`, `cgroup_exec.py`, `worldcore/plugins/sandbox.py`.
**Completion status:** current gateway/supervisor foundations exist; OS enforcement and platform acceptance remain release blockers until independently tested.

## 1. Security principle

The kernel must never import, eval, exec or otherwise run an uploaded plugin inside the FastAPI or kernel control process. All third-party execution crosses a separately configured launcher boundary. If the launcher is absent, invalid, unreviewed or cannot prove required controls, execution is denied. Metadata registration remains available without execution.

## 2. Execution request contract

A request includes:
- unique execution ID and idempotency key;
- authenticated principal and canonical tenant ID;
- module ID/version and plugin package identity;
- verified artifact digest and entrypoint;
- exact capability/permission required;
- finite JSON input payload with size/depth limits;
- CPU, memory, process, file descriptor, output and wall-clock budgets;
- cancellation/deadline context;
- trace and audit correlation IDs.

The server derives actor and tenant. Never trust a client-supplied tenant ID without comparing it to authenticated context. Package root and entrypoint must resolve inside a verified immutable package directory; reject traversal, symlinks escaping the root and time-of-check/time-of-use replacement.

## 3. Admission pipeline

1. authenticate principal and resolve tenant;
2. verify module registered, enabled and version approved;
3. verify package signature/digest and dependency lock;
4. authorize exact capability in current tenant context;
5. validate payload as bounded finite JSON;
6. reserve per-tenant, per-module and global quotas;
7. create durable execution record and lease;
8. create isolated process with restricted identity and environment;
9. apply OS-enforced CPU/memory/PID/file-descriptor/time limits;
10. apply filesystem allow-list and read-only package mount;
11. deny network by default; allow only explicit destination/protocol policy;
12. apply syscall restrictions and namespace/container boundary;
13. stream/drain stdout/stderr with hard byte limits;
14. return bounded structured result and release resources in all paths.

No execution begins if any required control is unavailable.

## 4. OS isolation profile

A reviewed Linux profile must demonstrate, not merely configure:
- separate unprivileged UID/GID and supplementary group policy;
- mount namespace and minimal read-only root filesystem;
- private temporary directory with size cap;
- PID namespace or equivalent process-tree containment;
- network namespace or explicit egress policy;
- seccomp allow-list or reviewed deny policy;
- cgroup v2 CPU, memory, pids and I/O controls;
- no-new-privileges and capability dropping;
- file descriptor closure and controlled environment;
- process group/descendant termination;
- bounded IPC and output;
- no access to host sockets, home directories, credentials or kernel database.

A JSON launcher argv or an environment flag is not evidence that these controls are active. Health status must distinguish configured, operator-reviewed, runtime-detected and independently verified.

## 5. Resource model

The existing `ResourceManager` performs thread-safe accounting. CPU units are abstract units and memory MiB are estimates. This is admission accounting, not OS enforcement.

Completed enforcement requires:
- global, tenant, module and execution quotas. `ResourceManager` now accounts aggregate tenant CPU/memory reservations across that tenant's modules, requires explicit tenant budgets for tenant-bound execution, and keeps tenant budgets separate from OS enforcement claims;
- atomic reservation and release;
- per-tenant concurrency and pending limits;
- actual cgroup/job-object measurement and hard limits;
- wall-clock timeout and process-count limit;
- output and temporary-storage caps;
- cleanup after timeout, cancellation, launcher failure and kernel restart;
- fairness so one tenant cannot monopolize all workers.

Reservations must be associated with durable execution IDs so restart reconciliation can release orphaned reservations without releasing live work owned by another process.

## 6. Cancellation and process supervision

Cancellation is an explicit state transition. A request to cancel is not proof of termination. The supervisor must:
- authenticate and tenant-check the caller;
- latch cancellation before process start to close race windows;
- send graceful termination where safe;
- enforce a bounded grace period;
- terminate the complete process tree;
- verify process exit and persist terminal state;
- report incomplete termination as a security incident.

POSIX process groups do not provide universal containment against deliberate daemonization. Windows requires Job Objects or an equivalent tested process-tree mechanism. Unsupported platforms must disable third-party execution rather than claim equivalent security.

## 7. Output and protocol safety

Use a versioned, length-bounded JSON protocol over controlled stdin/stdout or a local IPC channel. Validate schema and output size. Treat output as untrusted data; do not interpret it as instructions or HTML. Redact secrets. Do not permit a plugin to choose arbitrary host paths, executable commands, environment variables or callback URLs.

## 8. Failure semantics

- sandbox absent/unverified: deny;
- capability missing/revoked: deny;
- quota exhausted: reject before process start;
- invalid package digest/path: quarantine and deny;
- timeout: terminate process tree, persist timeout;
- output overflow: terminate and record bounded failure;
- cancellation: persist cancelled only after termination acceptance/verification according to platform contract;
- lease lost: worker must not commit result;
- kernel crash: mark stale execution interrupted after exclusive recovery ownership; never blindly replay a possibly side-effecting job.

## 9. Required tests and evidence

- no launcher configured means no process creation;
- unreviewed launcher cannot enable production execution;
- path traversal and symlink escape rejected;
- tenant/module/capability mismatch denied;
- malformed, oversized, deeply nested and non-finite JSON rejected;
- CPU/memory/PID/time/output limits actually enforced by OS;
- network and filesystem escape tests;
- child-process tree killed on cancellation and timeout;
- cancellation race before spawn and during spawn;
- resource reservations released on every terminal path and after safe recovery;
- malicious stdout/stderr flood bounded;
- sandbox profile inspected on each supported OS;
- integration tests run on the actual deployment kernel and device profile.

## 10. Completion gates

The execution layer is complete only when enforcement is demonstrated on each supported platform with adversarial tests and recorded evidence. A successful subprocess invocation, launcher configuration, accounting quota or unit test using a trusted test command is not sufficient proof of sandbox security. Until then, keep plugin execution disabled by default and preserve the local metadata kernel.
