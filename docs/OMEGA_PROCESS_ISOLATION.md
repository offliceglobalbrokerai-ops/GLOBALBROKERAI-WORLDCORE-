# OMEGA process supervision and isolation boundary

## Implemented in this change

- A trusted local supervisor launches only absolute executable paths explicitly
  allowlisted at construction.
- Each agent receives a distinct mode-0700 workspace owned by the supervisor OS user.
- Workers do not inherit the parent's environment; only a minimal environment and
  explicitly supplied non-reserved values are passed.
- Shell invocation is never used. Arguments are passed as an argv vector.
- OMEGA starts a worker only for an active, unexpired, non-revoked task whose
  capability explicitly includes process.start and whose agent is enabled.
- Workers receive a new session/process group, closed inherited descriptors, null
  standard input/output, a restrictive umask, CPU/address-space/file-size/open-file/
  process-count/core-dump limits, Linux PR_SET_NO_NEW_PRIVS and PR_SET_PDEATHSIG.
- OMEGA records worker start/stop events through the supplied audit callback.
- Stop targets the complete process group and escalates from SIGTERM to SIGKILL.
- Durable task revocation terminates that agent process; supervisor-parent death
  terminates the direct worker process.

## Security boundary that is NOT claimed

This is hardened process supervision, not a complete hostile-code sandbox.
PR_SET_NO_NEW_PRIVS and rlimits do not provide filesystem namespace isolation,
network isolation, syscall filtering, separate OS identities, protection against
same-UID process inspection, or a defense against kernel vulnerabilities.

A production hostile-agent deployment MUST add and verify a platform sandbox
(e.g. dedicated unprivileged UID/GID per agent, mount/user/network namespaces,
seccomp allowlist, read-only base filesystem, bounded writable workspace, and
explicit network policy). If the host cannot enforce those controls, treat agents
as trusted code and do not claim containment.

Android/Termux commonly lacks the privileges and namespace support required for
the full Linux sandbox. It can run the local supervisor tests, but a passing test
suite on Termux is not evidence that namespace/seccomp isolation is active.

## Operational rules

- Keep OmegaDirector, its control key, the supervisor and IPC server in the
  trusted control plane. Never import or expose the director object in worker code.
- Give each worker only its own IPC credential and narrow task-status/heartbeat
  interface. Do not pass the supervisor's secrets in worker environment variables.
- Do not automatically restart a worker after a security violation. Record the
  event, revoke its delegation, terminate its process group, and require an
  explicit OMEGA decision before relaunch.
- Store the supervisor state directory on a local filesystem with restrictive
  ownership and permissions. Back it up only through an authenticated, integrity-
  checked process.
- The 15-year service-life requirement requires versioned state migrations,
  key rotation, compatibility testing and recovery drills; it is not established
  by this implementation alone.

## Credential lifecycle

When configured with a credential database, OMEGA can issue, retrieve, rotate and
revoke per-agent 256-bit IPC credentials. The database and its parent directory
are restricted to the owning OS user (0600 file, 0700 directory). OMEGA can update
an attached live IPC server immediately after rotation or revocation; if the
control process restarts, load each active credential from the store before
starting the IPC listener.

Credential values are stored as raw secret material protected by filesystem
permissions. This implementation does not provide hardware-backed key storage
or encryption at rest. Device/disk encryption and separately protected backups
remain required for sensitive deployments. A credential returned by OMEGA must
only be delivered to the corresponding trusted worker through a protected
provisioning channel; never put it in logs or source control.

For replay protection that survives restarts, construct AgentIPCServer with a
private nonce_database path. Without it, IPC nonce replay protection is process-local
and resets when the server restarts.
