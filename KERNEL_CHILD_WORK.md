# Child workstream
Parent: `work/kernel-03-os-sandbox-20261223`
Branch: `work/03-sandbox-resource-limits-20261223`

## Assignment
Sandbox limits: harden timeout, aggregate output/input limits, pipe handling and failure reporting. Add tests; launcher configuration alone is never proof of isolation.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.