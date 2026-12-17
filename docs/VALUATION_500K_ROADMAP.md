# WORLD CORE — Roadmap to a defensible 500,000 CZK technical value

## Objective

Target a minimum 500,000 CZK (approximately 20,000 EUR) reproduction-cost benchmark for the WORLD CORE technical asset. This is an engineering target, not a current appraisal, offer, revenue forecast, or guaranteed sale price.

A reproduction-cost estimate must be supported by defined scope, inspectable source and architecture, automated test results, installation and recovery documentation, security controls, a working demonstration, measurable performance evidence, a software bill of materials, and a reviewed rights/licensing position.

## Current baseline — verified repository scope

- Declarative module registry and dependency-aware lifecycle.
- Deny-by-default application-level capability policy.
- Synchronous in-process event bus and persisted audit journal.
- SQLite metadata store with schema baseline versioning.
- Controlled runtime for explicitly supplied trusted Python objects.
- Spawn-based worker process with health/shutdown-only IPC.
- Pull-driven worker supervision with bounded restart attempts and exponential backoff.
- Initial typed module SDK and focused tests/documentation.

### Current limitations

- Capability policy is not an operating-system sandbox.
- Worker processes do not execute arbitrary plugin code and are not a security sandbox.
- Worker supervision is pull-driven, not a background monitoring service.
- SQLite is the current kernel store; a production PostgreSQL adapter is not established.
- Schema version 1 is baseline tracking, not a complete multi-version migration framework.
- Test files are not proof that tests passed.
- Production deployment, independent security review, customer adoption, and revenue are not established by this code alone.

## Work required before the 500,000 CZK target can be defended

### Gate 1 — Reliable kernel lifecycle
- Persist worker ownership and lifecycle transitions transactionally.
- Recover conservatively after host restart: persisted workers become unknown until positively reconciled; never assume a previous PID is still the same process.
- Add crash-consistency and failure-injection tests.
- Define safe shutdown and orphan-process handling.
Acceptance evidence: reproducible restart/recovery tests, documented state machine, and no automatic attachment to an unverified process.

### Gate 2 — Storage and data integrity
- Introduce an ordered migration framework beyond schema baseline 1.
- Add a storage interface and separately tested PostgreSQL adapter.
- Add backup/restore drills, integrity checks, and concurrency tests.
- Document transaction boundaries and retention policies.
Acceptance evidence: clean install, upgrade from every supported schema, PostgreSQL integration tests, and a successful restore drill.

### Gate 3 — Security and trust boundaries
- Produce a threat model and trust classification for modules.
- Enforce least privilege for workers, with OS/container isolation before third-party code execution.
- Add filesystem/network allowlists, resource limits, bounded authenticated IPC, secret handling, and adversarial tests.
- Review API authentication, authorization, tenant isolation, and audit integrity.
Acceptance evidence: security test suite, documented threat model, deployment hardening guide, and independent review findings with remediation status.

### Gate 4 — Developer product
- Stabilize and version the public SDK.
- Add module manifests, compatibility rules, lifecycle contracts, sample modules, and reproducible packaging/install.
- Publish API contracts and a supported integration surface.
- Add structured logs, metrics, health/readiness, and audit export.
Acceptance evidence: a clean-machine walkthrough that installs, registers, configures, operates, upgrades, and removes a sample module.

### Gate 5 — Demonstrable commercial use
- Deliver at least one complete end-to-end use case on top of the kernel.
- Measure latency, throughput, resource use, recovery behavior, and operating cost.
- Produce a live demo, architecture pack, operator manual, and customer-facing technical specification.
- Validate a real buyer/user problem and willingness to pay.
Acceptance evidence: repeatable demo, benchmark report, pilot feedback, and documented operating economics.

## Illustrative reproduction-cost allocation

The following is a planning allocation for the finished target scope, not a claim that these amounts have already been earned or that the current repository has this value.

| Deliverable | Target reproduction-cost allocation |
|---|---:|
| Hardened modular kernel, lifecycle and policy | 85,000 CZK |
| Durable worker control plane and recovery | 65,000 CZK |
| Versioned storage, PostgreSQL adapter, backup/restore | 70,000 CZK |
| Security architecture, isolation and adversarial tests | 100,000 CZK |
| Stable SDK, packaging and integration contracts | 55,000 CZK |
| Observability, operations and deployment tooling | 45,000 CZK |
| End-to-end demonstrator, benchmarks and technical documentation | 50,000 CZK |
| Rights review, SBOM and release evidence preparation | 30,000 CZK |
| **Target total** | **500,000 CZK** |

This is a scope and budgeting target. Each line becomes countable only when the deliverable exists and its acceptance evidence is available. Avoid double-counting shared infrastructure or documentation.

## Valuation rules

Keep these figures separate:
1. Reproduction cost: estimated cost to recreate the documented, completed technical scope.
2. Market value: what an informed buyer is willing to pay, supported by comparable transactions, strategic fit, and due diligence.
3. License value: price for precisely defined rights, support, territory, users, and term.
4. Enterprise/business value: may include customers, recurring revenue, retention, contracts, and defensible distribution; none should be assumed without evidence.

The repository currently declares an MIT license. Existing MIT grants cannot simply be withdrawn, and exclusive rights must not be promised for code already distributed under MIT. Confirm contributor ownership, third-party notices, and dependency licenses before any commercial or exclusive licensing offer.

## Reporting format

For each milestone, record implementation status, exact files and commit, tests added and actually run, open security limitations, evidence links, and the conservative reproduction-cost amount added with its calculation.

Do not report the 500,000 CZK target as the current value until the deliverables and evidence justify it.
