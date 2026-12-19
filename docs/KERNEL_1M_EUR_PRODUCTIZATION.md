# WORLDCORE Kernel — €1M Productization and Release Assurance

**Status:** implementation roadmap and release-control specification  
**Working branch:** `feature/kernel-release-assurance`  
**Base:** `worldcore-development`

## Objective

Turn the existing Kernel into a separately deployable, supportable and independently
reviewable infrastructure product. A €1,000,000 valuation is an ambition, not a
guaranteed market price. It must be supported by functioning software, defensible
intellectual-property ownership, independent evidence, customer adoption and
repeatable revenue.

## Existing foundations inspected

The development branch already contains:

- module lifecycle, dependency handling, capability policy and SQLite persistence;
- append-only, hash-linked audit events;
- an execution gateway and durable supervisor with owner leases and recovery;
- bounded worker dispatch with tenant queue limits;
- a plugin process supervisor with timeouts, bounded input/output and cancellation;
- Linux cgroup v2 controls for CPU, memory and process count;
- Linux namespace and Bubblewrap command builders;
- a libseccomp installer and OCI seccomp profile builder;
- package integrity checks and tenant-aware runtime authorization.

These are valuable foundations, but several components build launch commands rather
than proving the operating system enforced the requested controls. The repository's
own health report correctly keeps sandbox readiness false until independent runtime
verification exists.

## New implementation in this branch

### Kernel Release Assurance X

`worldcore.kernel.release_assurance` adds a fail-closed release evidence gate.
It accepts evidence only when:

1. each required production control has one unambiguous record;
2. the record is bound to the exact release and environment;
3. the artifact digest is a SHA-256 value;
4. timestamps are timezone-aware and the evidence is current;
5. the issuer key is explicitly trusted;
6. an Ed25519 signature verifies over a canonical payload;
7. sandbox, tenant-isolation and independent-security evidence is signed by a
   key designated as belonging to an independent issuer.

The production controls are:

- unit and integration test results;
- sandbox isolation;
- tenant isolation;
- dependency/SBOM audit;
- reproducible signed build;
- backup and restore drill;
- load and recovery test;
- license and intellectual-property review;
- independent security assessment.

The gate verifies attestations; it does not run tests, inspect artifacts, or
independently prove the truth of an issuer's statement. The trusted-key registry
must be provisioned and governed outside the release being evaluated.

## Remaining engineering work before a production claim

### P0 — Security and isolation

- Implement and independently test a complete Linux launch path.
- Verify namespaces, read-only filesystem, network isolation, seccomp state,
  cgroup membership and configured resource limits from inside the actual
  execution boundary.
- Add a Windows Job Object adapter that assigns the trusted launcher before
  untrusted code can spawn descendants.
- Prove tenant boundary enforcement across package storage, runtime, events,
  audit, database queries and resource admission.
- Commission independent threat modelling and penetration testing.

### P1 — Runtime reliability

- Add deterministic restart, lease-expiry, cancellation and retry integration tests.
- Test SQLite concurrency and document the supported single-node deployment
  boundary; introduce a reviewed PostgreSQL coordination backend before
  multi-node scheduling claims.
- Add process-level resource accounting, admission control and starvation tests.
- Add backup/restore drills and audit-chain export with protected off-host
  retention.
- Define compatibility and migration guarantees for Kernel APIs and persisted
  schemas.

### P2 — Enterprise productization

- Produce signed, reproducible release artifacts and a software bill of materials.
- Complete license and third-party intellectual-property review.
- Publish SDKs, operator documentation, upgrade/rollback procedures and an
  offline installation path.
- Establish support, vulnerability disclosure, patch and security advisory
  processes.
- Benchmark throughput, tail latency, memory overhead and recovery time on
  reproducible hardware.

## Acceptance rules

- Missing or invalid release evidence blocks production approval.
- A configured launcher is not proof of isolation.
- Application-level quotas are not OS-enforced resource limits.
- A test file is not a test result; only recorded execution output counts.
- No production, certification or valuation claim is made solely from design
  documents or static inspection.
- No paid infrastructure or mandatory hosted AI provider is introduced by this
  work package.

## Valuation evidence required

A credible €1M valuation case should include:

- verified source ownership, contributor assignments and license inventory;
- independently reviewed security and isolation evidence;
- reproducible builds, signed releases and SBOMs;
- complete automated and integration test records;
- documented installation, operation, upgrade and recovery;
- benchmarks and customer-relevant reliability metrics;
- paying customers, contracts or independently supportable revenue projections;
- defensible differentiation and a clear commercial license/support model.

The release gate is a governance mechanism that improves evidence quality. It does
not itself create a €1M valuation and does not guarantee revenue or safety.
