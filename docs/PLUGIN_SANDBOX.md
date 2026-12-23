# WORLDCORE Plugin Process Isolation

## Execution boundary

Plugin execution remains disabled unless an operator explicitly configures
`WORLDCORE_PLUGIN_SANDBOX_LAUNCHER` as a JSON array of executable arguments.
The launcher is invoked without a shell and receives the package root and
relative entrypoint as arguments. A JSON request using protocol
`worldcore.plugin.v1` is sent on stdin; the launcher must return one JSON
object on stdout.

Example configuration shape (replace with a reviewed, locally installed
sandbox launcher and its exact policy arguments):

```bash
export WORLDCORE_PLUGIN_SANDBOX_LAUNCHER='["/absolute/path/to/reviewed-sandbox-wrapper","--policy","/absolute/path/to/policy.json"]'
```

The wrapper is responsible for enforcing OS-level isolation: dedicated
unprivileged identity, read-only package mount, restricted writable scratch
space, network disabled by default, syscall restrictions, CPU/memory/process
limits and cleanup. Do not point this setting directly at Python, a shell, or
an untrusted executable. The supervisor's timeout and output checks are
additional controls, not a substitute for OS isolation.

The kernel execution gateway can delegate a request to this process-launch
boundary when an operator configures a launcher. This does not make arbitrary
plugin code safe: the launcher must itself enforce the OS isolation policy,
and the end-to-end plugin API path remains unavailable until reviewed sandbox
integration and platform-specific tests exist.


## Additional process-boundary controls

The launcher now receives a finite-JSON request subject to a configurable
input byte limit. On POSIX, the launcher is started in a new session and a
timeout terminates its process group, not only its immediate process. On
other platforms, the immediate process is terminated. This remains process
lifecycle hardening, not an OS security sandbox. Output size is checked after
the child exits; deployments must still use an OS-level sandbox/runtime that
limits output, memory, CPU, filesystem and network access.


### Bounded output capture

The process supervisor drains stdout and stderr concurrently in fixed-size chunks. It retains at most the configured output limit plus one detection byte per stream and terminates the process group immediately when a stream exceeds the limit. It also bounds post-exit pipe draining: if a descendant inherits and keeps stdout/stderr open after the launcher exits, the supervisor kills the remaining POSIX process group and fails closed instead of waiting indefinitely. Writer and reader joins are bounded. This prevents unbounded in-memory `communicate()` capture and inherited-pipe hangs. On non-POSIX platforms, only the immediate process can be terminated by this implementation; descendant cleanup requires a platform-specific job/process-group adapter. OS sandbox policy and CPU/RAM enforcement remain the responsibility of the configured launcher.


## Production publisher-signature enforcement

Set `WORLDCORE_PLUGIN_SIGNATURE_REQUIRED=true` to require an active publisher
Ed25519 key and a valid signature over the exact uploaded ZIP bytes at install
and runtime verification. The application wires the publisher trust registry
into the tenant package manager. Invalid boolean configuration is rejected at
startup. The default remains `false` for local development; production
operators must explicitly enable this setting and enroll/review publisher
keys before accepting third-party packages. Signature verification does not
replace the separately configured OS sandbox launcher.


### Configuration validation

Supervisor construction rejects non-finite or non-positive timeouts, boolean or
non-integer byte limits, and malformed launcher argument sequences. Launcher
arguments are passed as an argv array with no shell expansion. These checks
prevent ambiguous configuration values; they do not establish that the
configured executable is trusted or that it enforces isolation.


## Runtime integrity gate (development branch)

Before plugin execution is authorized, the tenant runtime policy now requires
the package store to provide a successful integrity-verification result. The
package manager verifies the retained archive digest and extracted installation
tree on every runtime authorization, regardless of whether publisher signatures
are mandatory. When `WORLDCORE_PLUGIN_SIGNATURE_REQUIRED=true`, it additionally
requires a verified publisher signature and rechecks the active publisher key;
revoked or missing keys fail closed. Missing verifiers, modified archives and
modified installed files deny execution.

This integrity gate does not provide OS isolation. The configured external
sandbox launcher remains mandatory for execution and must enforce filesystem,
network, CPU, memory and process restrictions. Runtime and security tests have
been added but have not yet been executed in this workflow.


### Bounded timeout cleanup

Timeout handling signals the POSIX process group and uses bounded waits for
the launcher, output-reader threads and input writer. If inherited pipe handles
do not close promptly, the supervisor closes its pipe endpoints rather than
waiting indefinitely. This is best-effort process cleanup; it is not a
cross-platform guarantee against uninterruptible processes. Non-POSIX
descendant termination still requires a platform-specific job-object adapter.


### Execution-scoped cancellation

The process supervisor reserves an execution ID before starting the
external process. A cancellation request received during process startup is
retained and applied immediately after process creation; requests for a
registered process terminate its process group on POSIX, or the immediate
child on other platforms. This closes the dispatch-to-process-registration
window in which a cancellation could previously be lost. The execution
supervisor records an explicit `cancelled` terminal state and the gateway
releases its accounting reservation in its normal cleanup path. A false return
means the execution ID is neither starting nor registered as active.


If the operating system refuses the termination request, cancellation returns
false and does not mark the execution as cancelled. The caller must not assume
that the process stopped; the durable execution will subsequently resolve
through its normal completion, timeout or failure path.


### Platform-specific enforcement status

The current in-process supervisor does not yet create or assign a Windows
Job Object. On Windows, its direct-child termination must not be interpreted
as process-tree containment. A production Windows deployment must place the
configured launcher inside an independently reviewed Job Object or container
policy configured to terminate descendants on job close and enforce CPU,
memory, process-count, filesystem and network restrictions. Until that adapter
and its Windows integration tests are implemented, Windows process-tree
containment is an explicit release blocker. The same principle applies on
POSIX: a new process session is lifecycle control, not namespace, syscall,
filesystem or network isolation.


### Cancellation during process startup

Execution IDs are reserved before the launcher is created, so a cancellation
request received during startup is retained and applied immediately after
process creation. If the operating system rejects process-group termination,
the supervisor attempts best-effort termination of the direct child, reaps it
with a bounded wait, clears the execution-ID registration, and reports a
sandbox error rather than claiming that the full process boundary was stopped.
This fallback does not guarantee descendant cleanup; deployments must treat
that error as a process-containment failure and rely on the configured
OS-level sandbox supervisor for final cleanup.

## Kernel health readiness semantics

The health report deliberately marks plugin execution as not ready even when a
launcher argv is configured. Parsing configuration cannot establish that an
executable is trusted or applies OS controls. The report exposes configuration
validity separately from verified isolation and CPU/memory enforcement; both
verification flags remain false until a reviewed platform adapter and
independent integration evidence exist. POSIX process-group handling is
lifecycle control only. Windows process-tree containment is not provided by
the in-process supervisor.


## Linux cgroup v2 resource-control adapter

`worldcore.kernel.cgroup_v2.CgroupV2Manager` provides a dependency-free
adapter for an operator-delegated cgroup v2 directory. It requires the
`cpu`, `memory` and `pids` controllers and configures `cpu.max`,
`memory.max` and `pids.max`, then reads each value back before reporting
success. It uses a stable, non-reversible execution-ID digest for group names
and only removes empty groups (never recursively deletes cgroup contents).

The trusted launcher must call `create()`, then `attach()` for its own PID,
and only then start untrusted plugin code. Attaching an already-running
untrusted process is too late: it may have created descendants before entering
the cgroup. The delegated root must be prepared by the host administrator;
this library does not mount cgroupfs, change parent delegation, or elevate
privileges. Missing controllers, permissions, or read-back mismatches fail
closed.

This adapter enforces resource accounting at the Linux cgroup boundary. It does
not provide namespaces, syscall filtering, filesystem isolation, network
isolation, privilege dropping, or a complete sandbox. Those controls remain
separate release requirements. Windows Job Objects are not implemented.


## Trusted cgroup-before-exec launcher shim

`worldcore.kernel.cgroup_exec` provides a small Linux-only helper for a
trusted launcher chain. It writes its own PID to the already-created
`cgroup.procs` file before replacing itself with the downstream sandbox
runtime using `execvpe`. This avoids the unsafe pattern of starting an
untrusted runtime and attempting to move it into a cgroup afterward.

The helper is available as an opt-in first stage in the
`PluginProcessSupervisor` launcher chain. The operator must configure the
trusted launcher argv to invoke this helper, pass the execution cgroup path,
and provide the actual isolation runtime as its child command. The cgroup must be created
before launch and removed only after the process boundary is empty. A launcher
must treat failure to attach as fatal. The downstream runtime still needs
separate namespace, syscall, filesystem, network and identity restrictions.


## Supervisor integration for per-execution cgroup limits

`PluginProcessSupervisor` can now receive both a `CgroupV2Manager` and
`CgroupV2Limits`. Both are required together. In this mode every invocation
must have a durable execution ID, and the configured launcher argv must
contain exactly one `{cgroup_path}` token. The supervisor creates the
execution cgroup before process launch, substitutes its path into the trusted
launcher argv, and removes the group after the process boundary has finished.
Failure to remove the group is surfaced as an execution error rather than
silently treated as successful cleanup.

A typical trusted argv prefix is conceptually:

`python -m worldcore.kernel.cgroup_exec {cgroup_path} -- <trusted-isolation-runtime> ...`

The cgroup shim joins the group before replacing itself with the isolation
runtime. The isolation runtime must then start the plugin entrypoint and enforce
its own namespace, seccomp, filesystem, network and identity policy. The
cgroup limits apply to processes that remain in that cgroup; the manager does
not provide a mechanism to move escaped descendants back into it.

This integration is opt-in and requires a real delegated Linux cgroup v2
hierarchy with cpu, memory and pids controllers. A normal temporary directory
is not a valid integration environment. The automated tests mock group
creation/removal and verify supervisor lifecycle ordering; they do not prove
kernel-level resource enforcement. The cgroup path placeholder must only be
used in a trusted launcher configuration controlled by the operator.


## Linux namespace argv policy

`worldcore.kernel.linux_namespaces.LinuxNamespacePolicy` builds an argv
prefix for the system `unshare` utility. It requires user, mapped-root,
mount, PID, network, IPC and UTS namespaces, plus a private proc mount.
The child command is validated as a non-empty sequence of NUL-free strings;
the returned argv must be passed to a process API with `shell=False`.

This is a command builder, not an isolation runtime. It does not execute
`unshare`, verify kernel support, configure a restricted filesystem root,
drop capabilities, install seccomp filters, or constrain network interfaces.
A trusted launcher must treat any namespace creation failure as fatal and
must not start plugin code outside the requested namespaces. User namespace
creation may be disabled by the host kernel or distribution policy. The
operator must test this policy on the actual deployment host before enabling
plugin execution. Cgroup membership should be established before this command
is executed so the namespace utility and its descendants inherit the limits.


### Cgroup-first namespace launcher composition

`LinuxNamespacePolicy.build_cgroup_launcher(python_executable)` creates the
launcher prefix expected by `PluginProcessSupervisor` when cgroup enforcement
is enabled. The supervisor substitutes `{cgroup_path}` and appends the
package root and entrypoint. The resulting order is:

1. `worldcore.kernel.cgroup_exec` joins the already-configured execution cgroup.
2. The shim uses `exec` to replace itself with util-linux `unshare`.
3. `unshare` creates the required namespaces or exits with failure.
4. Only after successful namespace creation does the trusted runtime receive
   the package root and entrypoint.

This helper only composes argv. It does not prove that the configured Python,
`unshare`, or downstream runtime binaries are trusted, nor that the host
permits user namespaces. Operators must use absolute, trusted executable paths
and a trusted runtime which validates the package and applies filesystem,
capability and syscall restrictions. The launcher must never fall back to
running the plugin outside namespaces.


## Linux read-only filesystem policy builder

`worldcore.kernel.linux_filesystem.LinuxFilesystemPolicy` builds a Bubblewrap
argv for a dedicated plugin root filesystem. The root filesystem must be an
explicit path other than the host root `/`; the policy binds it read-only at
the sandbox root, provides isolated `/proc` and `/dev`, and mounts a
writable tmpfs only at `/tmp` or `/var/tmp`. It clears the inherited
environment and supplies a minimal PATH and HOME. Network and other namespaces
are requested by Bubblewrap's `--unshare-all`.

This is an argv builder, not an active sandbox integration. It does not create
or validate the root filesystem, verify Bubblewrap's binary or version, create
required directories inside the image, install seccomp filters, drop host
capabilities, or prove that Bubblewrap successfully established isolation.
The configured runtime must be a trusted, operator-installed Bubblewrap binary;
startup failure must be fatal with no unsandboxed fallback. The root filesystem
must contain only the files needed by the plugin runtime and must not expose
host secrets or writable host mounts. Tests for this builder validate argv
construction only; they do not prove kernel-level filesystem isolation.


## Linux seccomp policy builder

`worldcore.kernel.linux_seccomp.LinuxSeccompPolicy` builds an OCI Runtime
Specification seccomp profile for a trusted OCI-compatible runtime. The
profile returns `EPERM` (errno 1 by default) for selected high-risk system
calls involving mount changes, namespace manipulation, tracing, kernel
module loading, key management, reboot and selected kernel interfaces.
Architectures must be explicitly selected from the supported OCI architecture
names.

This is a deny-list hardening profile, not a complete syscall allowlist. Its
default action is `SCMP_ACT_ALLOW`, so it must not be described as blocking
all unlisted system calls. The JSON artifact is not installed by the policy
builder. The separate `linux_seccomp_exec` stage now consumes the same
deny-list or allowlist names through native libseccomp after Bubblewrap setup.
The OCI JSON itself is still not passed to Bubblewrap. Unsupported syscall
names, missing libseccomp or filter installation errors prevent plugin exec.
A production policy still needs a workload-specific allowlist, architecture
coverage tests and independent runtime verification. The presence of this
builder or installer code does not prove that any syscall is blocked until a
real Linux integration run verifies the kernel filter.

## Unified Linux sandbox composition contract

`worldcore.kernel.linux_sandbox_profile.LinuxSandboxProfile` composes the
cgroup-before-exec shim with the Bubblewrap filesystem/namespace argv builder
and exposes the OCI seccomp profile as a separate artifact. The intended argv
order is cgroup shim, then Bubblewrap, then the plugin runtime. Bubblewrap's
`--unshare-all` is used directly; this composition must not be wrapped in the
separate util-linux `unshare` builder, which would create a redundant namespace
layer.

A material integration gap remains: the current Bubblewrap adapter does not
install the OCI seccomp JSON document. The profile therefore reports
`seccomp_installed_by_this_profile=false` and
`complete_sandbox_verified=false`. Calling
`require_complete_enforcement()` fails closed until a reviewed runtime
adapter installs and verifies syscall filtering. This contract only builds
arguments and policy data; it does not execute Bubblewrap, create cgroups,
verify executable trust, or prove kernel enforcement.

The composition tests are source-level tests only. They must be run on a
supported Linux test host before this integration is considered runtime
validated. Do not enable plugin execution based solely on the presence of
these builders or their generated argv.

### Explicit default-deny seccomp allowlist mode

`LinuxSeccompPolicy` now supports an opt-in `allowed_syscalls` sequence. When
provided, the generated OCI profile uses `SCMP_ACT_ERRNO` as its default action
and allows only the explicitly named syscalls. The existing no-argument mode
remains a deny-list with `SCMP_ACT_ALLOW` as its default action for backward
compatibility; it must not be mistaken for a restrictive allowlist.

The allowlist is intentionally supplied by the deployment operator rather
than guessed by the library. It must be derived from observed and reviewed
workload requirements for the exact runtime, architecture and libc, then
validated by the target OCI runtime/libseccomp. A syntactically valid syscall
name may still be unsupported on a target architecture. An incomplete list
can prevent the runtime from starting or functioning correctly. This feature
only emits policy data: it does not install seccomp filters, and the composed
Bubblewrap launcher still does not consume this OCI profile. Complete sandbox
readiness therefore remains false.

## Native seccomp install-and-exec stage

`worldcore.kernel.linux_seccomp_exec` adds a Linux-only launcher stage backed
by the system `libseccomp` library. The composed command places this stage
inside Bubblewrap: cgroup attachment happens first, Bubblewrap establishes
the filesystem and namespaces, then the seccomp stage loads the filter and
uses `exec` to replace itself with the plugin runtime. Loading the filter
after Bubblewrap setup avoids blocking the mount and namespace syscalls that
Bubblewrap needs during initialization. The filter is inherited across exec.

The installer supports only the detected native architecture and fails closed
if libseccomp is missing, a syscall name cannot be resolved, a rule cannot be
added, or the kernel rejects filter loading. The default deny-list mode blocks
only its explicit list and allows other syscalls. The optional allowlist mode
defaults to EPERM and requires `execve` so the filtered launcher can start the
plugin. A real production allowlist must also include every syscall required
by the interpreter, dynamic loader, libc and plugin workload; a syntactically
valid but incomplete list may prevent startup or operation.

The plugin root filesystem must contain the trusted Python interpreter,
WORLDCORE launcher module and compatible libseccomp shared library at the
configured in-sandbox paths. The executable and root filesystem must be
operator-controlled and integrity-verified. This code builds argv and the
installer implementation; it has not been run against a real Bubblewrap,
cgroup v2 hierarchy or Linux kernel in this workflow. The readiness flag
therefore remains false until an integration run verifies the installed
filter (including a denied syscall probe) and all other sandbox boundaries.


## Host acceptance probe

A non-destructive host preflight is available as:

```bash
WORLDCORE_PLUGIN_CGROUP_ROOT=/sys/fs/cgroup/worldcore-delegated \\
  python -m worldcore.kernel.linux_sandbox_probe
```

The command emits a JSON report and exits non-zero if any required check is
missing or fails. It checks the Linux host, executable Bubblewrap availability,
a real Bubblewrap namespace canary, libseccomp availability, a seccomp
`ptrace` denial canary, and the delegated cgroup v2 `cpu`, `memory` and
`pids` controllers. It does not modify cgroup controller configuration or
create persistent groups. The cgroup directory must already be delegated and
have the required controllers enabled.

A successful result is host-specific preflight evidence only. It does not
certify the sandbox, verify every policy edge case, or automatically enable
plugin execution. Keep `WORLDCORE_PLUGIN_SANDBOX_REVIEWED` unset until the
operator has reviewed the exact launcher and policy on the target host and
completed independent security acceptance. The probe is intentionally
fail-closed when Bubblewrap, libseccomp, namespace support or cgroup controls
are unavailable.


## Verified cgroup process-tree cleanup

The cgroup v2 adapter now exposes `terminate_and_remove()`. After the
supervisor has stopped its launcher boundary, cleanup writes to the kernel's
`cgroup.kill` interface, polls `cgroup.events` until the kernel reports
`populated 0`, and only then removes the execution group. It has a bounded
timeout and fails closed if either kernel interface is missing, the populated
state is invalid, members remain, or the group cannot be removed. It never
recursively deletes cgroup contents.

When this method is available, the plugin supervisor uses it for normal
completion, timeout/cancellation cleanup, and launch-failure cleanup. This
provides a second, cgroup-scoped cleanup boundary for descendants that escaped
the launcher's immediate process group but remained in the execution cgroup.
It does not contain a process that deliberately migrated itself out of the
cgroup; the delegated hierarchy and permissions must prevent untrusted code
from writing to parent cgroup control files. Host acceptance must verify that
the deployed kernel exposes `cgroup.kill` and that the plugin identity cannot
move processes outside its assigned group.

Unit tests model the cgroup control files and cleanup state. They are not a
substitute for a real delegated cgroup v2 integration run. Linux sandbox
readiness remains false until the host canaries and independent review pass.
