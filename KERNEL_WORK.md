# Kernel workstream 03 — OS sandbox enforcement

## Scope
Real OS isolation for plugin/process execution: namespaces, filesystem and network isolation, seccomp, cgroups v2, UID separation, resource limits and trustworthy runtime verification.

## Required audit
Inspect `worldcore/plugins/sandbox.py`, `worldcore/kernel/health.py`, Linux sandbox helpers and platform detection. Separate configuration from proven enforcement. Test on supported Linux and explicitly identify Android/Termux/PRoot limitations.

## Acceptance
Fail closed if any mandatory enforcement is unavailable or unverified. Add host-level tests for each enforcement primitive and tests proving unsupported environments cannot report sandbox as available. Never mark production sandbox verified based on a mock verifier.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Do not enable plugin execution until independent runtime evidence exists.

## Prepared next stage — after primary work is accepted
After sandbox substreams are accepted, reconcile host probes, namespaces, seccomp, cgroups, filesystem and network enforcement into a verified capability matrix; keep execution disabled where unverified.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.
