# Kernel Runtime and Security Isolation

## Runtime contract

Plugin code is never imported or executed in the WorldCore API process. The
kernel gateway validates the request, checks the kernel capability, reserves
tenant/module accounting quota, revalidates the tenant grant and installed
package at the process-launch boundary, then delegates to
`PluginProcessSupervisor`.

The tenant permission supplied by an organization is distinct from the
kernel capability. The API performs an admission-time package check; the
gateway repeats the check immediately before launching the external process.
The package manager must provide runtime integrity verification and a canonical
installed-package location. Missing verifier support is a denial.

## Process boundary

The supervisor requires an operator-configured argv launcher. It never uses a
shell, passes a minimal environment, closes inherited file descriptors, uses
bounded JSON input/output, enforces a wall-clock timeout, and tracks/cancels
process groups. Without a launcher, execution is disabled.

The launcher is a trusted security component, not plugin code. It must enforce
the operating-system isolation profile before starting the plugin: unprivileged
identity, read-only/minimal filesystem view, no host secrets, default-deny
network, syscall policy, and process-tree containment. A launcher that merely
starts the entrypoint is not a security sandbox.

## Linux cgroup v2

Optional cgroup v2 integration applies CPU, memory and PID limits to a
per-execution cgroup. The trusted launcher must attach itself to the supplied
`{cgroup_path}` before it forks or executes any plugin-controlled code.
WorldCore performs a kernel-level `cgroup.kill` during cleanup and verifies
that the cgroup is empty before removing it. If group-wide kill or empty-state
verification fails, cleanup fails closed and reports that containment may
remain.

Configure using:

- `WORLDCORE_PLUGIN_SANDBOX_LAUNCHER`: JSON argv array for the trusted launcher;
  exactly one argument must contain `{cgroup_path}` when cgroups are enabled.
- `WORLDCORE_PLUGIN_CGROUP_ROOT`: operator-delegated cgroup v2 directory.
- `WORLDCORE_PLUGIN_CGROUP_CPU_QUOTA_US` (default `100000`).
- `WORLDCORE_PLUGIN_CGROUP_CPU_PERIOD_US` (default `100000`).
- `WORLDCORE_PLUGIN_CGROUP_MEMORY_MAX_BYTES` (default `268435456`).
- `WORLDCORE_PLUGIN_CGROUP_PIDS_MAX` (default `64`).

Setting a cgroup root without a launcher is rejected. The delegated hierarchy
must expose the cpu, memory and pids controllers, the kernel `cgroup.kill`
interface and `cgroup.events`, and permit the service to create/configure
per-execution groups.

## Accounting versus enforcement

Kernel `ResourceManager` CPU/memory quotas are admission accounting only.
They are not operating-system enforcement. Hard limits are provided only when
the trusted launcher correctly attaches to the configured cgroup and the
kernel confirms the cgroup controls. cgroups do not replace namespaces,
filesystem restrictions, syscall filtering or network isolation.

## Operational acceptance criteria

A deployment is not considered isolated merely because a launcher command is
configured. The operator must independently review the launcher and verify
that it applies the controls above. Production acceptance also requires
runtime tests on the target Linux host with delegated cgroup v2, including
attempted filesystem/network access, process spawning, timeout, cancellation,
output overflow, and descendant cleanup. Unit tests using fake cgroup files
verify WorldCore's control flow; they do not prove host kernel enforcement.
