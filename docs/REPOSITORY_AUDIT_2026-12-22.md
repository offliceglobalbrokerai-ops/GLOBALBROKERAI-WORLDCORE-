# Repository-wide audit — 2026-12-22

## Scope and method

This is a phased audit of the repository, not a certification or a claim that every file has already been reviewed. The primary working branch for this audit is `integration/worldcore-unification-20261222`; findings from other branches are explicitly labelled. Each component is checked against its implementation, tests, configuration, dependency metadata, and current primary-source engineering guidance. Findings must be reproduced before being marked fixed.

Reference baselines:
- OWASP Application Security Verification Standard (ASVS) 5.0.0: https://asvs.owasp.org/
- NIST SP 800-218 Secure Software Development Framework: https://csrc.nist.gov/pubs/sp/800/218/final
- Python Packaging User Guide, pyproject.toml: https://packaging.python.org/en/latest/guides/writing-pyproject-toml/

## Initial verified findings

| ID | Area | Finding | Priority | Status |
|---|---|---|---|---|
| AUD-001 | Branch governance | GitHub reports the default branch `main` as unprotected. The branch listing also reports the reviewed branches as unprotected. This leaves important review/merge safeguards unenforced at repository level. | High | Confirmed; configuration change not made |
| AUD-002 | Workflow policy | `main` and `feature/asia-world-core-x` have no `.github` directory. A separate branch `audit/whole-repository-free-core-safe` contains `.github/workflows/ci.yml` with `workflow_dispatch`. Do not merge that branch or enable the workflow without explicit approval. | High | Confirmed |
| AUD-003 | Licensing / IP | The repository is public and contains an MIT LICENSE; `pyproject.toml` also declares MIT. GitHub repository metadata currently reports `Other / NOASSERTION`. MIT permits broad reuse, modification and redistribution subject to its notice conditions; it is not an exclusive/proprietary license. Resolve the intended licensing model before commercial distribution. No license files changed. | Critical decision | Confirmed; owner decision required |
| AUD-004 | API authentication | On the primary integration branch, `worldcore/app.py` distinguishes account-session credentials from deployment API tokens. Global control-plane routes (`/kernel`, `/plugins`, `/intelligence`, `/tasks`) require a global-admin role for account sessions; public routes are explicitly listed; organization, commerce and jurisdiction handlers retain their own account/role checks. New regression tests cover denial to an ordinary account and access for a bootstrapped global administrator. Route-by-route resource/tenant authorization remains in progress. | High | Middleware verified by source review; tests added, execution pending |
| AUD-005 | Architecture | `worldcore/app.py` is a 3,067-line application composition module. This increases review and regression cost; split boundaries should be assessed after endpoint/auth mapping. | Medium | Confirmed |
| AUD-006 | Plugin execution | `worldcore/plugins/sandbox.py` explicitly fails closed when no operator-configured external sandbox launcher exists and documents that the module itself is not an OS sandbox. This is a sound safety boundary, but actual isolation depends on a separately reviewed launcher/runtime. | High | Boundary confirmed; runtime deployment unverified |
| AUD-007 | Reproducible builds | Root Python dependencies are expressed as broad version ranges; frontend dependencies use semver ranges and no package lockfile was present in the inspected frontend directory. Reproducibility and dependency update policy need review. | Medium | Confirmed; full dependency audit pending |
| AUD-008 | Integration scope | PR #11 is a draft from `integration/worldcore-unification-20261222` into `security/p0-hardening-20261221`, not directly into `main`. Its target and ancestry must be checked before any merge decision. | High | Confirmed |
| AUD-009 | Branch divergence | `feature/asia-world-core-x` and `integration/worldcore-unification-20261222` have diverged (57 commits ahead on the feature side and 112 on the integration side relative to their merge base). Do not bulk-merge or assume fixes on one branch are present on the other; reconcile by file and test evidence. | High | Confirmed; no merge performed |
| AUD-010 | Plugin archive paths | `PurePosixPath` normalizes `.` and repeated `/` components before exposing `parts`, so checking only normalized parts allowed non-canonical ZIP entry aliases. The inspector now validates raw path components before extraction; regression tests cover dot segments, repeated separators and valid directory entries. | Medium | Patched; tests added, execution pending |
| AUD-011 | Kernel database integrity | `KernelStore.integrity_check()` previously relied on SQLite `quick_check`, which does not report foreign-key violations. It now also runs `PRAGMA foreign_key_check` and returns the violations; overall health is false if any are present. A regression test creates a legacy orphan row with FK enforcement disabled and checks detection. | High | Patched; tests added, execution pending |
| AUD-012 | Kernel quota scope | `ResourceManager` and `KernelWorkerPool` keep reservations, limits and pending-task counters in process memory. Their locks/semaphores coordinate threads in one process, not multiple server processes or hosts; restarting also clears active accounting. They are useful local admission controls but are not durable/global quotas or OS resource enforcement. Multi-process deployment must remain disabled or use a shared atomic quota/dispatch service plus OS sandbox limits. | High for multi-process deployment | Limitation confirmed; no unsafe distributed claim made |

## Verified implementation notes

- The kernel execution gateway validates tenant identifiers, finite JSON payloads and positive resource limits, then refuses execution if the external sandbox supervisor is disabled.
- The plugin supervisor launches with an argv list, `shell=False`, a constrained environment and a new POSIX session. These controls do not replace OS-level isolation.
- Password hashing currently uses PBKDF2-HMAC-SHA256 with 600,000 iterations by default; session tokens are stored as SHA-256 digests. Account lifecycle, recovery, enumeration resistance and deployment rate limiting still require end-to-end verification.
- The local Test Engine exists on the PR #11 head branch; it was not present at the same path on `feature/asia-world-core-x`. Branch identity must therefore be recorded for every finding and test result.

## Audit work queue

1. Branch ancestry, protection, merge targets and workflow inventory.
2. API route inventory: authentication, authorization, tenant boundaries, CORS, error handling and rate limits.
3. Kernel: capability grants, resource accounting, lifecycle, leases, recovery, SQLite migrations and audit integrity.
4. Plugin supply chain: package format, signatures, publisher trust, integrity checks, archive traversal, sandbox launcher contract and resource enforcement.
5. Auth and identity: password policy, session revocation, MFA readiness, email verification, password reset and abuse controls.
6. AI orchestration: provider routing, prompt/data boundaries, consent, no-paid-fallback guarantees and failure behavior.
7. PICO and legal data: source provenance, temporal validity, schema versioning, rights/retention, deterministic analytics and jurisdiction scope.
8. Business, commerce and finance: tenant scoping, price/tax boundaries, payment-provider absence/presence and audit records.
9. Frontend: API authentication, XSS/CSRF, secret handling, build output, accessibility and UI/API contract drift.
10. Scripts, Termux installation, offline operation, packaging, dependency/SBOM and license notices.
11. Full test execution and targeted negative/security tests on a supported environment; no GitHub Actions required.

## Rules

- Do not enable, dispatch, add or modify GitHub Actions.
- Do not merge to `main` during the audit.
- Do not change the license without an explicit owner decision.
- Do not claim tests passed unless the exact branch, environment and command output are recorded.
- Mark findings fixed only after a regression test or reproducible verification.
