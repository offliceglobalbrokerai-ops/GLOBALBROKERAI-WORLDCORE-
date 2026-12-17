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

The current supervisor is a protocol and process-launch boundary only. It is
not wired to plugin API execution, and it does not claim that arbitrary plugin
code is safe. Keep plugin packages as data until a reviewed sandbox wrapper
and platform-specific integration tests exist.
