# OMEGA Universal Runtime & Adaptive Infrastructure

## Purpose

Provide one Python runtime layer that can inspect its host and choose a conservative
resource profile across Android/Termux, Linux, Windows, macOS, servers, containers
and small single-board computers. Platform-specific service installation and
background process supervision are separate adapters and are not implied by host
detection.

## Implemented in this increment

- Standard-library host detection: OS family, release, architecture, Python version,
  CPU count, best-effort RAM and disk observations, Android/Termux and container hints.
- Adaptive profiles: minimum, standard, performance and server, with bounded worker
  and task concurrency.
- Explicit lifecycle wrapper: inspect, validate the OMEGA control authority, and stop the wrapper. Successful validation reports the state as ready, not as executing business work. Startup checks only the OMEGA authority registry entry.
- Lazy OMEGA service initialization: constructing `OmegaControlPlane` registers/enables the authority without immediately creating the ten function registries, agent database, coordination engine, service bindings or function runtimes. Those services initialize once, under a lock, on first access. Full status, catalog, agent and connector diagnostics therefore remain on-demand.
- CLI diagnostics: `worldcore-omega-runtime inspect` and
  `worldcore-omega-runtime profile`; add `--json` for machine-readable output.
- Unit tests for profile selection, lifecycle and fail-closed behavior.

## Safety and scope

This increment does not execute shell commands, plugins, external connectors or
business subfunctions. Runtime start checks the existing control plane's enabled
authority only; it does not force lazy service initialization or run full diagnostics. it does not start all ten OMEGA functions or certify
their 1,000 registered subfunctions as operational. It does not install OS services,
configure automatic startup, expose network ports, or claim production readiness.

Memory and disk observations are best-effort. Missing measurements remain null;
they are not replaced with guessed values. The selected profile is a bounded
starting policy, not a guarantee of available memory or performance.

## Platform strategy

- Android/Termux and Linux: Python process; a later Termux adapter can integrate with
  Termux:Boot and Android lifecycle constraints only after explicit user opt-in.
- Windows: a later Windows service/process adapter.
- macOS: a later launchd adapter.
- Linux servers: a later systemd adapter.
- Docker: container-aware process mode; orchestration remains external and optional.
- Raspberry Pi: minimum/standard profile according to detected resources.

The core remains platform-neutral. Platform service managers must be optional,
isolated adapters and must never be required to import or test the core runtime.

## Local verification

Run:

```bash
python -m pytest tests/test_omega_universal_runtime.py -q
ruff check worldcore/omega_platform.py worldcore/omega_runtime.py tests/test_omega_universal_runtime.py
worldcore-omega-runtime inspect
worldcore-omega-runtime profile
```

GitHub Actions are not required.
