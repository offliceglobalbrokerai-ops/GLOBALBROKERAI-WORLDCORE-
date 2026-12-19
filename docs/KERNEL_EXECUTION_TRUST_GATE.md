# Kernel Execution Trust Gate X

## Purpose

The execution trust gate evaluates security-relevant workload context before a
plugin process is launched. It selects a minimum isolation profile, applies
capability and network policy, and emits a SHA-256 fingerprint for the decision.

## Policy

- Untrusted code requires the microvm profile.
- Confidential or regulated data requires the microvm profile regardless of
  the plugin's trust level.
- Verified code or internal data requires the gvisor profile.
- Only trusted code handling public data can use the process profile.
- Network access is denied by default.
- Requested capabilities must be explicitly allowlisted.
- If the required profile is not available, execution is blocked.

## Launcher integration

When configured on PluginProcessSupervisor, the gate is mandatory for each
execution. The caller must supply an ExecutionContext. The supervisor hashes
the actual package tree and rejects a mismatch with the context artifact digest.
The configured launcher must contain exactly one {isolation_profile} and one
{network_mode} argument placeholder. The supervisor expands those values and
passes the canonical decision and its fingerprint in the launcher environment.

The launcher must independently enforce the selected profile and network mode.
A placeholder being expanded is not proof that the launcher applies those
controls. Production deployments must pin and review the launcher binary,
validate its configuration, and test the resulting OS boundary.

## Scope and limitations

The gate does not authenticate the source of ExecutionContext by itself, verify
plugin signatures, configure a microVM, or continuously monitor a running
process. The control plane must construct context from trusted registry and
tenant data. Runtime verification and independent adversarial testing remain
required. The SHA-256 decision fingerprint is not a digital signature.
