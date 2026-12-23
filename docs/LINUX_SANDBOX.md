# Linux OS sandbox for plugin execution

## What this provides

The built-in launcher in `worldcore.plugins.linux_sandbox_launcher` uses
[bubblewrap](https://github.com/containers/bubblewrap) as the OS isolation
boundary. It fails closed unless all of the following are available:

- Linux and a working `bwrap` installation;
- user/PID/network/IPC/UTS/cgroup namespace creation supported by the host;
- a system `python3` interpreter in the read-only runtime mount;
- a valid Python entrypoint contained inside the installed plugin package.

The child receives a read-only view of `/usr`, available runtime library
locations, and the plugin package at `/workspace`. It receives a private
`/tmp`, a minimal `/dev` and `/proc`, no inherited application environment,
no network namespace connectivity, no Linux capabilities, and no ability to
create nested user namespaces. The plugin runs as an isolated Python process;
the API process never imports the plugin entrypoint.

The outer `PluginProcessSupervisor` continues to enforce wall-clock timeout,
bounded stdin/stdout/stderr, process-group cancellation and JSON protocol
validation. Optional cgroup v2 integration can additionally enforce CPU,
memory and PID limits. A configured cgroup group is attached by the trusted
launcher before bubblewrap starts the plugin child.

## Operator configuration

Install bubblewrap using the trusted package manager for the host. Install
WORLDCORE into the Python environment that runs the supervisor, then configure
the launcher argv as JSON (replace the interpreter path with that environment's
actual `python` executable):

```bash
export WORLDCORE_PLUGIN_SANDBOX_LAUNCHER='["/path/to/worldcore-python","-m","worldcore.plugins.linux_sandbox_launcher"]'
export WORLDCORE_PLUGIN_SANDBOX_REVIEWED=true

# Optional, but recommended on a delegated cgroup v2 host:
# Add the cgroup placeholder to the launcher argv when enabling cgroup limits.
export WORLDCORE_PLUGIN_SANDBOX_LAUNCHER='["/path/to/worldcore-python","-m","worldcore.plugins.linux_sandbox_launcher","{cgroup_path}"]'
export WORLDCORE_PLUGIN_CGROUP_V2_ROOT=/sys/fs/cgroup/worldcore-delegated
export WORLDCORE_PLUGIN_CGROUP_CPU_QUOTA_US=100000
export WORLDCORE_PLUGIN_CGROUP_CPU_PERIOD_US=100000
export WORLDCORE_PLUGIN_CGROUP_MEMORY_MAX_BYTES=268435456
export WORLDCORE_PLUGIN_CGROUP_PIDS_MAX=64
```

When `WORLDCORE_PLUGIN_CGROUP_V2_ROOT` is set, the supervisor creates a
unique cgroup for each execution, applies and reads back the CPU, memory and
PID limits, and substitutes `{cgroup_path}` in the launcher argv. The trusted
launcher attaches itself before starting bubblewrap and verifies membership.
The supervisor kills any residual cgroup members and removes the group after
execution. Cgroup configuration without a delegated root, a matching launcher
placeholder, or usable controllers fails closed. Each limit can be omitted to
use the corresponding `CgroupV2Limits` default.

A reviewed seccomp-BPF policy is mandatory. Compile the policy for the host architecture with a reviewed toolchain and store it as a protected regular file (not group/world writable). Configure its path:

```bash
export WORLDCORE_PLUGIN_SECCOMP_BPF=/etc/worldcore/plugin-seccomp.bpf
```

The launcher validates the file type, size (1–4096 classic-BPF instructions), alignment and write permissions, passes its file descriptor to bubblewrap using `--seccomp`, and fails closed if the policy is absent or invalid. WORLDCORE deliberately does not ship a permissive generic syscall allowlist: the policy must be tested against the exact Python runtime, architecture and plugin protocol on the deployment host. A syntactically valid BPF file is not proof that its policy is safe.

The review flag is an explicit operator attestation, not an automatic security
certification. Keep the launcher opt-in. If bubblewrap, namespace support,
runtime mounts or the entrypoint contract are unavailable, execution exits with
a non-zero status and the supervisor reports failure; there is no in-process or
unsandboxed fallback.

The built-in launcher currently accepts Python `.py` entrypoints only. The
plugin entrypoint must implement the WORLDCORE JSON-stdin/JSON-stdout protocol
and return one JSON object. Other runtimes need their own independently
reviewed launcher.

## Platform limitations and remaining assurance

Android Termux and Ubuntu proot commonly lack the kernel privileges or namespace
support required by bubblewrap. In those environments the correct result is
`SandboxUnavailableError`, not weaker execution. Use a full Linux host with
delegated user namespaces and a patched kernel for integration verification.

This implementation requires a separately reviewed seccomp-BPF policy and provides namespace, filesystem, network and capability isolation when the host enforces bubblewrap correctly. It does not generate or certify the syscall policy. Cgroup v2 quotas are configured only when a delegated cgroup manager is explicitly supplied. Neither the sandbox nor the kernel has undergone an independent security audit.
Do not describe it as production-certified until those controls and a real-host
adversarial test suite have been completed.
