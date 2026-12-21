# CORE 0 — C0.2 Policy and Configuration Schema

Status date: 2026-12-21
Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
Branch: `feature/asia-world-core-x`
Classification: **BOOTSTRAP — NOT GATE-VERIFIED**
Status: architecture and schema specification only; no policy engine or validator is implemented by this document.

## 1. Purpose

C0.2 defines the machine-readable policy contract used by CORE 0 to decide:
- which checks are mandatory for a change;
- which checks apply to changed paths and risk classes;
- what constitutes PASS, WARNING, FAIL or NOT VERIFIED;
- which findings block a GitHub write;
- what evidence must be recorded;
- which approvals are valid and what they cannot waive.

The policy must be deterministic, versioned, reviewable and fail-closed. A missing, malformed, unknown or ambiguous mandatory policy value must never silently weaken a gate.

## 2. Non-negotiable invariants

1. A write is permitted only when every applicable mandatory check is PASS and every permitted warning has a recorded acknowledgement.
2. FAIL and NOT VERIFIED block the write.
3. A skipped, unavailable, timed-out, inconclusive or unparseable required check is NOT VERIFIED, not PASS.
4. The tested snapshot and write candidate must be byte-identical by file hashes and aggregate tree manifest.
5. The policy version and its hash are included in every report.
6. Unknown check identifiers, unknown severity values, unsupported policy versions and duplicate check IDs are rejected.
7. No policy can enable GitHub Actions, add or alter workflow files, force-push, or bypass the guarded writer without explicit separate authorization.
8. Automatic fixes run only in an isolated working copy; they produce a diff and require a complete new validation run.
9. No untrusted project code is executed outside the configured isolation boundary.
10. CORE 0 does not claim that passing checks proves the absence of all defects.

## 3. Policy document envelope

The canonical configuration is UTF-8 JSON. JSON is selected for strict parsing, schema validation and stable hashing. Human-readable policy documentation may be Markdown, but Markdown is not the runtime policy source.

Required top-level properties:

| Property | Type | Rule |
|---|---|---|
| schema_version | string | Exact supported version, initially `1.0.0` |
| policy_id | string | Stable identifier, e.g. `GLOBALBROKERAI_BUILD_QUALITY` |
| policy_version | string | Immutable semantic version |
| policy_hash | string | SHA-256 of canonicalized policy content excluding this field |
| repository | object | Owner/name and permitted repository identity |
| branch_policy | object | Allowed branches, expected-head behavior and protected paths |
| execution | object | Local-only execution, timeout, isolation and environment requirements |
| checks | array | Unique check definitions and applicability |
| risk_profiles | array | Named risk classes and required check sets |
| decision | object | Status precedence and write conditions |
| evidence | object | Required report fields and retention configuration |
| approvals | object | Permitted acknowledgement and exception roles |
| prohibited_actions | array | Actions the engine must reject |

The schema validator must reject additional properties unless a versioned extension namespace explicitly permits them. Defaults must be explicit in the normalized policy; implicit defaults must not change behavior between versions.

## 4. Check definition

Each check entry uses the following logical shape:

| Field | Type | Required | Meaning |
|---|---|---:|---|
| check_id | string | yes | Stable unique ID |
| name | string | yes | Human-readable title |
| category | enum | yes | integrity, format, lint, type, build, unit, integration, regression, ui, accessibility, security, secrets, dependency, license, architecture, docs, repository, manual |
| required | boolean | yes | If true, not run/unavailable blocks |
| applies_to | object | yes | Path globs, file classes, risk profiles and change types |
| command | array of strings | conditional | Exact executable and arguments; never shell-concatenated from untrusted input |
| executable | object | conditional | Required tool, version constraint, binary hash/provenance when configured |
| timeout_seconds | integer | yes | Positive bounded timeout |
| isolation_profile | string | yes | Named sandbox profile |
| expected_exit_codes | array of integers | yes | Usually `[0]`; empty or malformed is invalid |
| output_parser | string | conditional | Versioned parser ID |
| evidence_fields | array | yes | Required parsed evidence |
| on_missing | enum | yes | For mandatory checks, only `NOT_VERIFIED` or `FAIL` |
| on_timeout | enum | yes | For mandatory checks, only `NOT_VERIFIED` or `FAIL` |
| allow_warning | boolean | yes | Whether a warning state is allowed by policy |
| policy_owner | string | yes | Responsible policy authority |

A check cannot be marked required without a known runner, bounded timeout, output parser and evidence contract. A command must not be constructed by evaluating arbitrary project-provided strings as shell code.

## 5. Initial mandatory check catalogue

The following IDs are the proposed canonical baseline. Applicability is determined by the risk profile and changed paths; a check that is not applicable must have a recorded reason, not a silent skip.

| Check ID | Category | Baseline requirement |
|---|---|---|
| QI-001 | integrity | Validate changed paths, diff scope, file types, size limits and unexpected generated/binary files |
| QI-002 | integrity | Create immutable candidate snapshot and per-file plus aggregate SHA-256 manifest |
| QF-001 | format | Run configured format checks for affected languages |
| QL-001 | lint | Run Ruff for affected Python code; missing Ruff is NOT VERIFIED |
| QT-001 | type | Run configured Python type checks when enabled by project policy; absence must be explicit |
| QB-001 | build | Build affected packages and frontend artifacts |
| QU-001 | unit | Run affected unit tests and required repository unit suite |
| QI-INT-001 | integration | Run required integration tests for affected interfaces |
| QR-001 | regression | Run the regression suite for the impacted core and dependency closure |
| QUI-001 | ui | Run UI tests when frontend/UI code or contracts change |
| QAC-001 | accessibility | Run accessibility checks for affected user-facing screens |
| QS-001 | security | Run static security analysis for affected source and configuration |
| QS-002 | secrets | Scan candidate diff and relevant repository scope for secrets |
| QD-001 | dependency | Resolve and inventory direct/transitive dependencies and integrity hashes |
| QL-002 | license | Evaluate direct/transitive dependency licenses and declared notices |
| QA-001 | architecture | Validate module boundaries, API/data contracts and compatibility rules |
| QDOC-001 | docs | Verify required documentation updates and internal links |
| QGH-001 | repository | Verify branch head, allowed target, workflow safety and no force-push |
| QGH-002 | postwrite | Fetch commit and report; verify written bytes against tested manifest |

The catalogue is a policy specification. It does not claim that any listed scanner, parser, test or integration currently exists.

## 6. Risk profiles

At minimum, define these profiles:

- `DOCS_ONLY`: documentation-only change. Still requires diff integrity, Markdown/link validation, repository/branch safety, exact snapshot hash and post-write verification. No source test is implied, but docs validation is mandatory.
- `PYTHON_SOURCE`: Python source or Python configuration. Requires integrity, format/lint, syntax/type checks as configured, unit/regression tests, security scan, dependency/license impact analysis and relevant contract checks.
- `FRONTEND_SOURCE`: frontend source/configuration. Requires integrity, formatter/lint, TypeScript check, production build, UI and accessibility checks, security/dependency/license review and relevant API contract tests.
- `API_OR_DATA_CONTRACT`: API schemas, database models, migrations or shared data contracts. Requires backend and frontend compatibility checks, migration tests, integration/regression tests, tenant-boundary and permission tests where applicable.
- `SECURITY_OR_IDENTITY`: authentication, authorization, cryptography, secrets, sandboxing, tenant boundaries or permission code. Requires all applicable tests plus adversarial negative tests; critical scenarios must have explicit coverage evidence.
- `DEPENDENCY_CHANGE`: any manifest, lockfile, package, toolchain or build-system change. Requires full dependency resolution, integrity and license review, vulnerability analysis, build and relevant regression suite.
- `WORKFLOW_OR_GITHUB_CONTROL`: workflow files, repository policy, branch rules or guarded writer. Block by default pending explicit owner authorization; no workflow activation or Actions invocation is permitted by ordinary change policy.
- `MIXED_OR_UNKNOWN`: if more than one profile applies, combine required checks. If classification is ambiguous or unknown, choose the strictest applicable profile and mark unresolved applicability NOT VERIFIED.

## 7. Applicability and check selection

1. Determine changed paths from the candidate diff, not from user-supplied labels alone.
2. Classify each path by repository-owned rules.
3. Build the dependency closure of affected modules and contracts.
4. Select the union of checks for all applicable risk profiles.
5. Include required global checks even if no source file appears changed.
6. Unknown file types, generated artifacts, submodules, symlinks, LFS pointers or oversized files require explicit handling; otherwise block as NOT VERIFIED.
7. The user may request additional checks. A user request cannot remove policy-mandated checks.

## 8. Decision engine

Status precedence:

`FAIL` > `NOT VERIFIED` > `WARNING` > `PASS`.

Write decision:
- PASS: allowed only if all mandatory checks are PASS and snapshot hashes match.
- WARNING: allowed only if the policy explicitly allows that warning and an authorized owner acknowledgement is attached to the exact report and candidate hash.
- FAIL: always blocked.
- NOT VERIFIED: always blocked.

A check result is PASS only if:
- the expected executable/tool version was present and verified;
- the exact configured command completed within its timeout;
- the exit code is accepted;
- output parsing succeeded;
- all required evidence fields are present;
- no parser-detected failure or skipped subtest exists;
- the tested snapshot hash still matches.

An overall script exit code of zero cannot override an individual missing or skipped required check.

## 9. Exceptions and approvals

- Exceptions are narrowly scoped to a finding, check ID, candidate hash, policy version, approver, reason, timestamp and expiry.
- No self-approval for security, identity, cryptography, tenant isolation, secrets or guarded-writer exceptions.
- No exception may convert an unexecuted mandatory test into PASS.
- No exception may waive a known exploitable critical vulnerability for release.
- No exception may authorize force-push or silently enable GitHub Actions.
- Expired, mismatched or unverifiable approvals are invalid.
- The system records the original finding and the approval; it never deletes or rewrites evidence to make the result green.

## 10. Execution and command safety

- Use argv arrays, not shell interpolation.
- Resolve executables from an allowlisted tool registry.
- Pin or record tool versions and binary provenance.
- Set a clean, minimal environment and explicit working directory.
- Apply CPU, memory, process, file and time limits.
- Deny network access by default; allow only explicit, reviewed exceptions.
- Never pass credentials or tokens into test processes unless a specific isolated test requires a scoped fixture.
- Treat repository files, test output and scanner output as untrusted data.
- Do not automatically execute newly introduced scripts before review and isolation.
- Preserve logs with redaction of secrets.

## 11. Evidence report contract

Every candidate run produces a JSON report and a human-readable Markdown rendering. Required top-level fields:

- report_schema_version;
- report_id;
- policy_id, policy_version and policy_hash;
- repository, branch, base_commit and candidate_commit_or_tree;
- created_at_utc;
- candidate_manifest_hash and per-file hashes;
- changed_paths and risk_profiles;
- operating_system, architecture, runtime versions and tool versions;
- checks array with check_id, applicability, required, status, command, start/end, duration, exit code, parser status, output/log references and evidence;
- skipped_checks and reasons;
- findings with severity, location, evidence and remediation;
- approvals and exceptions;
- overall_status and write_allowed;
- post_write_commit and post_write_verification status, initially null before write.

Reports must not include secrets, raw credentials or unnecessary personal data. Report content itself is hashed and linked to the candidate manifest.

## 12. GitHub write contract

The policy engine authorizes but does not itself bypass the guarded writer.

1. Read the current branch head and record it as expected base.
2. Create an isolated candidate snapshot.
3. Run all applicable checks against that snapshot.
4. Recompute the manifest immediately before write.
5. Abort if any file or the branch head changed.
6. Write only to an allowed branch using a non-force, expected-head update.
7. Fetch the resulting commit and report.
8. Verify file contents and hashes against the tested candidate.
9. If post-write verification fails, mark the operation failed and prevent promotion/merge; do not rewrite history or force-push.
10. Record the report and ladder update with the resulting commit.

A direct GitHub API or UI write outside this path is not CORE 0 protected. The project must not claim universal enforcement until repository permissions/rules make the guarded path exclusive or an equivalent enforceable control is in place.

## 13. Configuration lifecycle

- Policy changes are versioned and reviewed as high-risk control-plane changes.
- A policy cannot weaken itself in the same candidate run without separate approval and a second run under the newly approved policy.
- Policy schema migration must be explicit and tested against prior supported versions.
- Unknown policy versions fail closed.
- The active policy hash is displayed in the Studio before validation and in every report.
- A policy rollback restores a previously approved immutable version and is itself audited.

## 14. C0.2 acceptance tests

The implementation must prove, with automated tests, at least these cases:

1. Missing mandatory Ruff executable => NOT VERIFIED and write blocked.
2. Missing frontend dependencies when frontend checks apply => NOT VERIFIED and write blocked.
3. Any failed unit/integration/regression test => FAIL and write blocked.
4. A skipped mandatory test => NOT VERIFIED and write blocked.
5. An unknown check ID or policy version => policy rejected.
6. Duplicate check IDs or malformed schema => policy rejected.
7. A warning without required acknowledgement => write blocked.
8. An expired or candidate-mismatched acknowledgement => write blocked.
9. Candidate file changed after test => hash mismatch and write blocked.
10. Candidate branch head changed before write => race detected; no force-push.
11. Report hash does not match stored report => verification fails.
12. An attempted workflow activation or Actions call => rejected by policy.
13. An unapproved executable or shell injection payload => rejected.
14. A mandatory output parser failure => NOT VERIFIED.
15. A required check that reports skipped subtests => NOT VERIFIED or FAIL.
16. A post-write file hash mismatch => post-write verification fails.
17. A security-critical change without the required negative tests => write blocked.
18. A dependency change with unresolved license => write blocked.
19. A policy edit attempting to disable its own mandatory gate => rejected pending separate approval and revalidation.
20. A clean, fully evidenced candidate produces a reproducible decision for the same policy and same evidence.

## 15. Current status and next work

- Policy and configuration schema: specified by this document.
- Runtime JSON Schema: NOT IMPLEMENTED.
- Policy parser/validator: NOT IMPLEMENTED.
- Risk classifier: NOT IMPLEMENTED.
- Check runner and result parser: NOT IMPLEMENTED.
- Report generator: NOT IMPLEMENTED.
- Guarded GitHub writer: NOT IMPLEMENTED.
- Acceptance tests: specified, NOT RUN.
- Security and license audit: NOT RUN.
- GitHub Actions: not invoked.

Next: implement C0.2 schema validation and policy loading as isolated local code, then add adversarial tests before integrating C0.3 snapshot hashing and C0.4 test orchestration.
