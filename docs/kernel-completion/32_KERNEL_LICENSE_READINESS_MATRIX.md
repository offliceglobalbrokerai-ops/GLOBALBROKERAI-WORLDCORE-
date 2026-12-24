# Kernel Licensing Readiness Matrix

Snapshot branch: `kernel/runtime-hardening-20261224`
Source snapshot for the implementation and API-control changes: `49c40c594bda83d25f2c1ffe4ec436722d59fce2`
Disposition: **NOT READY FOR COMMERCIAL LICENSING OR FINAL CERTIFICATION**.

This matrix is deliberately evidence-based. A source implementation or test file
is not marked tested until it has actually run on a named supported environment.

## Product boundary

The product is one shared Kernel Core that can be embedded into GLOBALBROKERAI
or installed and licensed independently. Keep three deliverables separate:

1. Kernel Core — lifecycle, policy, storage, execution coordination and stable
   developer interfaces.
2. Kernel Control Center — customer/operator panel for configuration,
   monitoring, diagnostics and approved actions.
3. Distribution and licensing — installer, versioned artifacts, license
   verification, release manifest, SBOM, upgrade and rollback.

The control panel is not the kernel itself. Commercial entitlements do not
replace authentication, tenant authorization or OS sandbox enforcement.

## Evidence status

| Area | Source foundation found | Current status | Release blocker / acceptance evidence |
|---|---|---|---|
| Module registry and lifecycle | `registry.py`, `runtime.py`, registry tests | IMPLEMENTED_UNVERIFIED | Full lifecycle/dependency and concurrent mutation suites on frozen commit |
| Capabilities and tenant grants | `capabilities.py`, `permissions.py`, runtime/store | IMPLEMENTED_UNVERIFIED | Adversarial tenant/principal tests at every API and service boundary |
| Tenant operational configuration | `tenant_config.py`, `store.py`, `runtime.py` | IMPLEMENTED_UNVERIFIED | Tenant-isolation, audit atomicity, secret rejection, quota and restart tests; run against a frozen candidate |
| Durable execution | `execution.py`, `store.py`, `supervisor.py`, `worker_pool.py` | IMPLEMENTED_UNVERIFIED | Crash/restart, lease fencing, idempotency, cancellation and no-blind-replay drills |
| Linux sandbox | cgroups, namespaces, seccomp and filesystem helpers | BLOCKED | Real host-level isolation, process-tree, filesystem/network and resource-limit evidence per supported Linux target |
| Termux/local metadata core | Termux installer and local API | IMPLEMENTED_UNVERIFIED | Clean install, uninstall, upgrade and supported-device test; no sandbox parity claim |
| Resource quotas | `resources.py` | IMPLEMENTED_UNVERIFIED | Current accounting is not OS enforcement; production limits require independently measured cgroups/host enforcement |
| Persistence and migrations | `store.py`, migration tests | IMPLEMENTED_UNVERIFIED | Fresh/legacy/concurrent migration, disk-full, read-only, corruption and compatibility runs |
| Backup and restore | Store backup/restore primitives | IMPLEMENTED_UNVERIFIED | Restore drill, protected backup handling, retention/rotation and audit verification |
| Audit and event journal | hash-linked SQLite audit and event records | IMPLEMENTED_UNVERIFIED | Tamper/failure tests, external checkpoint policy and documented threat-model boundary |
| Health and Self-Doctor | `health.py`, `self_doctor.py` | IMPLEMENTED_UNVERIFIED | API access control, redaction, health-failure and readiness tests |
| Kernel API authorization | All `/kernel/` routes now require an account session and persisted jurisdiction role; reads allow global_admin/reviewer/auditor and mutations require global_admin | IMPLEMENTED_UNVERIFIED | `tests/test_kernel_api.py` covers unauthenticated, non-admin and admin access; run the suite on a frozen commit |
| Finding prioritization | `prioritization.py` | IMPLEMENTED_UNVERIFIED | Deterministic ordering and malformed/unknown severity regression tests |
| Repair Planner | `repair_planner.py` | IMPLEMENTED_UNVERIFIED | Persistent plans/snapshots, adapter safety, approval separation and real rollback drills |
| Kernel Control Center | `KernelRuntimePanel.tsx` | IMPLEMENTED_UNVERIFIED | Frontend build, API contract tests, browser smoke/accessibility and visual regression |
| Offline license verification | `licensing.py`, schema and tests | IMPLEMENTED_UNVERIFIED | Run verifier and issuer tests; clock rollback and entitlement enforcement remain open |
| Offline license issuance | `tools/kernel_license_issuer.py` creates encrypted PKCS8 Ed25519 keys and signs claims; tool tests and key-custody guide added | IMPLEMENTED_UNVERIFIED | Run issuer tests; independent key-custody review, rotation and operator controls remain open |
| License revocation | revocation.py, runtime installation/persistence, entitlement check, schema and runtime tests | IMPLEMENTED_UNVERIFIED | Execute signature/tamper/replay/restart tests; protect against full-database rollback with trusted monotonic state; provision keys and test distribution. Offline updates are not immediate |
| Commercial feature enforcement | `Kernel.install_license` and `Kernel.require_license_feature` persist and re-check signed entitlements | IMPLEMENTED_UNVERIFIED | Run runtime integration tests and wire every paid service/API operation to the correct feature key; edition matrix remains open |
| Packaging | Python project metadata and installer foundations | IMPLEMENTED_UNVERIFIED | Reproducible wheel/sdist, package-content audit and clean install/uninstall/upgrade |
| Release provenance and SBOM | No complete Kernel release manifest/SBOM evidence identified | NOT_IMPLEMENTED | Reproducible build, hashes, signed manifest, dependency and license inventory |
| Git release controls | Working branch is currently unprotected; latest observed commit is unsigned and has no reported status checks | BLOCKED | Establish reviewed branch/release controls and signed release provenance without enabling GitHub Actions |
| Documentation and SDK | Kernel completion chapters and public exports | IMPLEMENTED_UNVERIFIED | Replace remaining placeholders, publish supported API/version policy and run contract tests |
| Legal and ownership review | MIT source LICENSE present | BLOCKED | Confirm rights ownership, contributor provenance, dependency/data licenses, marks and commercial terms |

## Offline issuer evidence

The operator-side issuer is documented in `33_OFFLINE_KERNEL_LICENSE_ISSUER.md`. Runtime entitlement enforcement is documented in `34_KERNEL_LICENSE_ENTITLEMENT_ENFORCEMENT.md`. These components do not implement revocation, key rotation orchestration, payment processing, or anti-clock-rollback guarantees. Their source and tests are not accepted until the local pre-test runner has been executed on the frozen candidate.

## Non-negotiable security boundaries

- Free Core must start and remain useful offline without billing, cloud,
  external AI or a remote license server.
- Public-key verification is not authorization. A signed license cannot grant
  a module capability, tenant permission, administrator role or sandbox access.
- Private signing keys must remain outside source control and customer builds.
- A license feature must be enforced at the service/operation boundary.
- Unknown or invalid licenses fail closed for paid features; Free Core remains
  available.
- Plugin code remains inert unless the host OS sandbox is independently proven.
- An informational or configured-but-unverified sandbox state must never be
  described as enforced isolation.
- The approved first-run visual design is preserved; only behavior may change
  unless a separate visual change is explicitly authorized.
- No GitHub Actions are required or to be added for this release process.

## Required local acceptance sequence

1. Freeze the candidate commit and record its full SHA.
2. Create a clean isolated Python 3.11+ environment from declared project
   dependencies; prove that system site-packages are not inherited.
3. Build wheel and source distribution; inspect their file manifests.
4. Compile source; run Ruff and focused Kernel/security tests.
5. Run the full repository pytest suite.
6. Build the customer panel and run API contract/browser smoke tests.
7. Execute tenant authorization, audit failure, migration, backup/restore,
   process-restart, lease, cancellation and recovery fault-injection suites.
8. Execute sandbox adversarial tests on each claimed Linux host. Termux results
   cannot substitute for Linux isolation evidence.
9. Generate dependency/license inventory and SBOM; review source/data provenance.
10. Run install, upgrade, backup-before-upgrade, rollback and uninstall drills.
11. Review threat model, supported-platform matrix, known limitations and
    commercial/legal terms.
12. Retain command, exit code, versions, pass/fail/skip counts and raw output.
    A skipped check is not a pass.

The existing `scripts/prepare_kernel_pretest.sh` is the starting local runner.
It must be executed by the owner in the target environment; GitHub repository
access cannot execute tests inside the user's Termux/Ubuntu installation.

## Definition of release status

- **Development complete:** required source and tests exist.
- **Pre-test assembled:** clean build/install instructions and test suites are
  ready, but no claim is made that they passed.
- **Technically accepted:** mandatory tests and security evidence pass on the
  declared supported platforms.
- **Licensable:** edition/feature enforcement, issuer/key custody, signed
  license lifecycle, packaging, SBOM, ownership and commercial terms are
  reviewed and accepted.
- **Certified:** only use this word when a named independent certification or
  audit has actually been completed.

Current disposition remains **NOT READY**. No customer license should be issued
from this branch until all BLOCKED and NOT_IMPLEMENTED rows are closed and all
mandatory IMPLEMENTED_UNVERIFIED rows have evidence.
