# GLOBALBROKERAI BUILD CONTROL & QUALITY STANDARD
Version: 1.0-draft
Status: Approved design baseline; enforcement software not yet implemented
Target branch: `feature/asia-world-core-x`
Owner requirement: no GitHub Actions; local-first verification only.

## 1. Mission

Build a local-first development control application, provisionally named **GLOBALBROKERAI BUILD & TEST STUDIO**, with a mandatory pre-commit gate. It will control changes to CORE 1 and later all project cores. It must not depend on GitHub Actions, paid CI minutes, a hosted build service, or an external proprietary testing platform.

Use established tools where their licenses and terms permit commercial redistribution or use. Build our own orchestration, policy engine, evidence/report format, development ladder, and GitHub integration. Do not copy third-party code or imply ownership of third-party tools.

## 2. Non-negotiable commit rule

A change may be written to the target GitHub branch only when:
1. the exact staged content has been identified;
2. all applicable mandatory checks have actually run;
3. all blocking checks have passed;
4. the evidence report has been generated and bound to the exact content hash;
5. the content about to be pushed is byte-for-byte identical to the content tested;
6. the user has authorized the write (unless a separately approved automation policy later says otherwise).

If a check is unavailable, skipped, inconclusive, or cannot run in the current environment, status is **NOT VERIFIED** and the gate blocks the write. No silent bypasses and no fabricated pass results.

Bootstrap exception: this initial governance document and the initial development-ladder register may be committed before the gate exists, because they define the gate. They are documentation-only bootstrap commits, explicitly recorded as not having been protected by the not-yet-built gate. All subsequent project changes must use the gate once it is implemented and independently validated.

## 3. Mandatory checks

The policy engine selects checks based on changed files, language, component criticality, and dependency impact. At minimum:

- Change integrity: clean diff, expected files only, no accidental generated files, no unexpected binary or oversized files.
- Formatting and static analysis: all configured formatters, linters, type checks, and compiler diagnostics.
- Build: reproducible local build for each affected package/application.
- Unit tests: all applicable required tests pass.
- Integration tests: all affected interfaces and contracts pass.
- Regression tests: existing relevant suites pass; no newly failing baseline test.
- UI tests: navigation, controls, accessibility basics, and key user flows for changed UI.
- Security: secret scanning, dependency vulnerability review, static security checks, unsafe execution review, permissions and tenant-boundary tests where relevant.
- Dependency and license: direct and transitive dependencies identified; versions, source, license expression, notices, known restrictions and vulnerability state recorded.
- Architecture and contracts: import/dependency boundaries, API schemas, data contracts, compatibility and forbidden coupling checked.
- Documentation: changed behavior and public interfaces documented; report and development ladder updated.
- Repository safety: target branch and expected head verified; no force push; no workflow files or Actions configuration changed without explicit approval.

## 4. Quality thresholds

- Required test suites: 100% of selected mandatory tests must execute and pass.
- Test coverage target for new production code: at least 90% line coverage, with branch coverage reported where supported. Coverage is a signal, not proof of correctness; exemptions require documented rationale and approval.
- Critical security and permission logic: all identified critical scenarios must have tests; coverage alone is insufficient.
- Critical/high vulnerabilities: block the write until fixed or formally assessed and explicitly accepted by the owner with a documented mitigation. A known exploitable critical issue cannot be waived for release.
- License uncertainty or prohibited terms: block inclusion until resolved.
- Any failing, skipped, flaky, or unavailable mandatory test: no PASS result. Flaky tests must be reported and stabilized; retries cannot conceal first-run failures.
- No arbitrary “100% bug-free” claim. The guarantee is 100% execution and passing of the defined mandatory checks, not mathematical proof that software has no defects.

## 5. Safe execution and repair

- Treat incoming code, archives, scripts, build steps, and dependencies as untrusted.
- Never execute an unknown artifact merely to inspect it.
- Run tests/builds in a disposable, least-privilege workspace with restricted filesystem and network access where feasible.
- Preserve the original working tree and create a recoverable snapshot before applying automated repairs.
- Automated repair is proposal-first. It may edit only an isolated working copy, must show a diff, and must rerun the full relevant checks.
- No automatic acceptance of a repair and no silent changes outside the requested scope.
- Do not expose secrets in logs or reports.

## 6. Required evidence report

Every protected write must have a machine-readable report (JSON) and a readable summary (Markdown), stored under `reports/quality/`. Each report records:

- unique report ID and timestamp (UTC);
- repository, branch, base commit and resulting commit;
- exact changed paths and content/tree hash;
- environment and tool versions;
- commands/check identifiers and exit codes;
- tests discovered, executed, passed, failed, skipped and not run;
- coverage metrics and limitations;
- security findings and severity;
- dependency inventory and license decisions;
- architecture/contract checks;
- warnings, exceptions, approvals and rationale;
- final status: PASS, WARNING, FAIL, or NOT VERIFIED.

The report must identify the exact tested tree. A report for a different tree or commit is invalid.

## 7. Commit gate states

- **PASS** — all mandatory checks executed and passed; write may proceed.
- **WARNING** — non-blocking findings exist; requires explicit owner acknowledgement before write.
- **FAIL** — a blocking check failed; write prohibited.
- **NOT VERIFIED** — required evidence is missing, a check did not run, or test-to-write identity cannot be proven; write prohibited.

No status is inferred from a green UI alone. The report is the evidence.

## 8. GitHub behavior and Actions protection

- All validation runs locally; do not invoke GitHub Actions.
- Do not add, enable, modify, or trigger Actions workflows as part of this system without separate explicit approval.
- Use the selected feature branch; never write directly to the default branch unless explicitly authorized.
- Before write, verify expected branch head to avoid overwriting concurrent work.
- Use non-force updates only. On a head mismatch, stop, fetch, reconcile and rerun checks.
- After write, fetch the exact commit and report, verify their contents and hashes, and update the development ladder.
- A post-write verification failure must be reported as a failed release/write verification; do not describe the change as fully accepted.

## 9. Development ladder requirement

Every project write also updates `docs/BUILD_CONTROL_DEVELOPMENT_LADDER.md`. The ladder must show:
- overall system stage;
- current core and exact module/level;
- design, specification, implementation, local test, integration test, security review, and verified status separately;
- completed, in-progress, blocked, and next items;
- evidence links (files, commits, reports);
- last verified commit and report ID.

Do not calculate a misleading single completion percentage by averaging unlike stages. If percentages are shown, state their denominator and evidence.

## 10. Implementation sequence

1. Inventory repository structure, languages, existing tests, and current branch protections without changing them.
2. Build the local command-line gate and configuration/policy schema.
3. Add deterministic change hashing and safe workspace snapshots.
4. Integrate language-aware lint, type, build and test commands.
5. Add security, secret, dependency and license checks.
6. Add architecture/contract and regression selection.
7. Generate JSON/Markdown evidence reports and update the development ladder.
8. Add a guarded GitHub writer with branch-head compare, non-force update, and post-write fetch verification.
9. Test the gate itself, including deliberate failures, skipped tests, altered-after-test content, branch races, secrets, and recovery.
10. Only after independent acceptance, make the gate mandatory for all future project writes.

## 11. Acceptance criteria

The gate is ready only when tests prove that it:
- blocks a change when any mandatory check fails or is skipped;
- blocks when content changes after testing;
- blocks when report hash and write hash differ;
- blocks unknown/unapproved dependencies and unresolved license states;
- does not execute untrusted files outside its isolation policy;
- does not invoke GitHub Actions;
- refuses force pushes and detects branch-head races;
- verifies the exact resulting commit and report after writing;
- preserves and restores the pre-change workspace;
- creates a truthful development-ladder update for every write.

**Current implementation status:** specification only. The gate is not yet installed, running, or enforcing repository writes. No source-code implementation or test execution is claimed by this document.


## 12. UNIQ-X originality and competitive advantage gate

All cores, modules, services and user-facing offers are also governed by `docs/UNIQ_X_STANDARD.md`. A component must document its distinct purpose, differentiation, architecture boundaries, provenance, competitive benchmark plan and evidence labels. A claim of superiority requires fair, reproducible, like-for-like measurements against named alternatives. Design goals and hypotheses are not achieved results. Missing mandatory evidence is NOT VERIFIED and blocks acceptance at the relevant stage. The benchmark record format and initial deferred entries are maintained in `docs/COMPETITIVE_BENCHMARK_REGISTER.md`.

**Current status:** governance documentation only; UNIQ-X enforcement is not implemented. This bootstrap write is not gate-verified and makes no claim that any component is currently the world's best.
