# WORLDCORE Kernel – Execution Gap Audit

Audit date: 2026-12-18
Branch: `worldcore-development`
Scope: static review of the kernel source and existing kernel tests. No test suite was executed in this audit.

## Executive finding

The current kernel is a persistent, metadata-oriented lifecycle and governance layer. It is not yet a general-purpose module execution runtime. The source explicitly describes the registry as metadata-only and the `Kernel` façade as declarative/inert. The existing health-operation test expects execution mode `metadata_only`.

## Confirmed existing capabilities

- Module registration, enable/disable and unregister lifecycle.
- Dependency-aware module transitions and restore ordering.
- Deny-by-default application-level capability grants.
- Synchronous in-process event bus.
- SQLite persistence for module metadata, grants, configuration and event/audit records.
- Persistent configuration with rejection of secret-like keys/values.
- Health reporting for SQLite integrity and module dependency state.
- Sequential SHA-256 hash-linked audit journal with integrity verification.
- FastAPI management endpoints and test coverage authored for selected operations.

## Critical boundaries

1. **No module code execution:** registration does not import, load or execute module code.
2. **No OS-level isolation:** capability grants are application policy, not a process/container sandbox.
3. **No resource enforcement:** no demonstrated CPU, memory, process, file-descriptor or execution-time quotas.
4. **No supervised worker execution in this kernel façade:** no verified execution lifecycle, cancellation, timeout or crash-restart contract here.
5. **No distributed runtime:** no demonstrated cross-node scheduling, consensus, remote worker protocol or regional failover.
6. **No production assurance:** static source inspection and authored tests do not prove runtime correctness, security or production readiness.

## Priority implementation sequence

| Priority | Work package | Acceptance evidence |
|---|---|---|
| P0 | Define a versioned module execution contract; keep metadata registration separate from execution | Contract tests; invalid package rejection |
| P0 | Implement execution through an external, explicitly configured sandbox boundary; fail closed if absent | Negative tests prove no unsandboxed execution |
| P0 | Bind capability checks to each execution request and actor/tenant context | Deny-by-default authorization tests |
| P1 | Add resource limits, timeout, cancellation and process supervision | Deterministic limit/termination tests |
| P1 | Add durable execution state and crash recovery | Restart and interrupted-job tests |
| P1 | Add dependency resolution/version compatibility | Cycle, missing dependency and incompatible-version tests |
| P2 | Add worker protocol and distributed scheduling only after local isolation is proven | Multi-worker integration and failure tests |
| P2 | Add SDK, observability and performance benchmarks | Compatibility suite, telemetry checks and reproducible benchmarks |

## Safety and compatibility requirements

- Preserve the Free Core and avoid mandatory paid infrastructure.
- Do not execute uploaded plugin archives or arbitrary module code in the API process.
- Never treat metadata registration or a capability grant as proof of safe execution.
- Keep external sandbox launchers opt-in and fail closed when unavailable.
- Do not add a workflow trigger or run GitHub Actions as part of this audit.
- Implement and test in isolated local/free environments before considering production deployment.

## Evidence status

| Evidence | Status |
|---|---|
| Source files fetched from `worldcore-development` | Inspected |
| Existing kernel test files fetched | Inspected; tests not run |
| Runtime execution engine | Not present/confirmed in reviewed kernel façade |
| OS sandbox enforcement | Not present/confirmed in reviewed kernel capability policy |
| Production security audit | Not performed |
| Deployment readiness | Not established |

This audit is a bounded static review, not a complete repository-wide security audit.


## Additional bounded dispatch and sandbox controls

The development branch now contains a bounded in-process worker dispatcher with explicit overload rejection. The plugin process supervisor drains stdout and stderr concurrently and terminates the child process group when either stream exceeds its configured output cap, rather than collecting unbounded output through `communicate()`.

These are implementation changes with source-level verification only. The test cases have been added but have not been executed in this audit. The worker pool does not provide distributed scheduling, and the launcher is not itself proof of OS sandbox isolation. Startup recovery still requires an exclusive single-owner deployment protocol; it must not be enabled independently by multiple live service processes.


## Follow-up implementation status — Linux sandbox launcher

Follow-up source change on `feature/asia-world-core-x` adds
`worldcore/plugins/linux_sandbox_launcher.py`, an opt-in bubblewrap launcher.
It requests isolated user, PID, network, IPC, UTS and cgroup namespaces; a
read-only runtime and plugin package; private `/tmp`; no inherited application
environment; no Linux capabilities; and disabled nested user namespaces.
It accepts only Python entrypoints inside the package and returns a non-zero
status when bubblewrap or required host support is unavailable. The supervisor
continues to enforce process timeout, output limits, cancellation and JSON
protocol validation.

New tests cover argument validation, traversal and symlink escape rejection,
Python-only entrypoints, required bubblewrap isolation flags, and missing
bubblewrap fail-closed behavior. These tests were authored but have **not**
been executed in this update.

Remaining P0/P1 work: add and verify a dedicated seccomp syscall allowlist;
wire delegated cgroup v2 limits into application configuration and verify
CPU/memory/PID enforcement on a real host; add adversarial integration tests
on a full Linux kernel; verify descendant termination and namespace behavior;
and obtain an independent security review. Termux/proot is not considered proof
of OS sandbox support. Until those checks pass, this is an implemented
isolation boundary under development, not a production-certified sandbox.


## Follow-up implementation — bounded gateway and mandatory seccomp boundary

The execution gateway now serializes payloads once as finite UTF-8 JSON, enforces a configurable byte ceiling before authorization/audit/resource side effects, and preflights package roots and entrypoints to reject missing paths, traversal and symlink escapes. The per-execution memory reservation is propagated to the cgroup supervisor and capped by the operator's configured memory ceiling.

The Linux launcher now requires `WORLDCORE_PLUGIN_SECCOMP_BPF` to reference a protected regular file containing aligned classic-BPF instructions, passes the open descriptor to bubblewrap's `--seccomp` option, and fails closed if the policy is absent or invalid. WORLDCORE intentionally does not generate or ship a generic permissive syscall allowlist. Operators must compile, test and review a policy for the exact host architecture and Python runtime.

Kernel status now reports whether external sandbox execution is actually enabled, whether recovery is explicitly enabled, and bounded worker-pool capacity. Startup recovery is opt-in and requires explicit single-owner deployment attestation.

New tests cover payload byte limits, UTF-8 encoding, excessive nesting, package path escape, cgroup memory caps, mandatory seccomp configuration and health reporting. These tests are authored but have not been executed in this environment. A real Linux host must still verify bubblewrap option compatibility, seccomp behavior, cgroup CPU/memory/PID enforcement, process-tree termination and restart recovery. Independent security review and production certification remain outstanding.
