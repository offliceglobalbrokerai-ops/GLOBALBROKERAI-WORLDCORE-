# CORE 0 — Repository and Environment Inventory

Status date: 2026-12-21
Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
Branch inspected: `feature/asia-world-core-x`
Inspection baseline: `5ea6fc26c9dbaef73dbf013c4fff9b362fcce67f` (previously recorded branch head; confirm current head before any write)
Classification: **BOOTSTRAP — NOT GATE-VERIFIED**
Purpose: record observed repository structure and validation gaps before implementing the CORE 0 Build & Test Studio.

## 1. Scope and evidence limits

This inventory is based on read-only inspection of repository files on the named branch. It does not claim that tests, builds, security scans, dependency audits, or license audits were executed. File contents and blob identifiers are recorded where fetched. Repository state may change after this inspection; the branch head must be re-read before any write.

No GitHub Actions workflow was triggered or modified during this inspection.

## 2. Observed project stack

| Area | Observed evidence | Boundary |
|---|---|---|
| Python package | Root `pyproject.toml`; package name `globalbrokerai-worldcore`, version `0.1.0`, Python `>=3.11` | Does not prove runtime compatibility on every supported environment |
| API/runtime | FastAPI and Uvicorn declared as runtime dependencies | Installed versions and deployed configuration not audited here |
| Python tests | pytest declared in the `dev` extra; pytest test path is `tests` | Test suite has not been run as part of this inventory |
| Python lint | Ruff declared in the `dev` extra; configuration sets line length 100 and target `py311` | Existing offline script treats Ruff as optional; CORE 0 must make required checks fail-closed |
| Frontend | React, React DOM, TypeScript and Vite declared in `frontend/package.json`; build is `tsc -b && vite build` | No frontend test or accessibility test script is declared in the inspected package file |
| Frontend strictness | `frontend/tsconfig.json` enables strict mode and unused-local/parameter checks | Type checking/build has not been executed here |
| Optional ingestion dependency | `requirements-legal-ingest.txt` declares optional `ijson` | This is not a complete dependency lock or license inventory |
| License declaration | Root project metadata declares MIT; README points to LICENSE | This alone does not establish licensing of all direct/transitive dependencies or assets |
| IDE | `docs/WORLDCORE_IDE.md` describes a React + TypeScript dashboard connected to the local FastAPI backend | It explicitly is not yet a full source editor, terminal, or file explorer |

## 3. Existing validation entry points

### 3.1 `scripts/validate_offline.sh`

Observed sequence:
1. Requires Python 3.11 or newer.
2. Runs `python -m compileall -q worldcore tests`.
3. Runs `python -m pytest -q`.
4. Runs Ruff only when the executable is present; otherwise prints SKIP.
5. Runs frontend production build only when both `frontend/package.json` and `frontend/node_modules` exist; otherwise prints SKIP.
6. Prints `LOCAL VALIDATION PASSED` after these conditional skips.

**Critical finding:** the final success message can be printed even when Ruff and/or the frontend build did not run. This script is therefore not a valid strict pre-write gate under the GLOBALBROKERAI BUILD QUALITY STANDARD. It must not be used as evidence that every required check passed.

Fetched file blob: `72060eb09c82fc9072232f6700905694bf66fdd7`.

### 3.2 `staging/sprint31/run_ubuntu_tests.sh`

Observed sequence:
1. Requires Python 3.11 or newer and pytest.
2. Compiles `worldcore` and `staging/sprint31`.
3. Runs the repository pytest suite.
4. Runs the Sprint 31 staging test suite.
5. Runs `pip check`.
6. Runs Ruff when installed; otherwise emits a warning that lint was NOT RUN.
7. Refers to manual acceptance checks documented in the Sprint 31 test plan.

The script does not itself enforce the complete CORE 0 policy: the missing-Ruff branch does not fail the script, and the script does not create a signed/hash-bound evidence report or guard a GitHub write. Its successful completion must not be interpreted as proof of the complete quality standard.

Fetched file blob: `357855494f8ac8d9aaeac6bdd000aa1300ba3f23`.

## 4. Dependency and reproducibility observations

The inspected root `pyproject.toml` declares version ranges rather than a fully pinned environment. The inspected frontend package file also uses version ranges for several packages. The inventory did not identify a complete Python or JavaScript lockfile among the inspected root/frontend manifests.

Consequences:
- Reproducibility across machines is not yet established.
- The complete transitive dependency graph is not yet recorded.
- License and vulnerability status of the resolved dependency graph is NOT VERIFIED.
- CORE 0 must capture exact resolved versions and hashes in each quality report.
- A dependency update must be treated as a material change and re-audited.

This section is an observation about the inspected manifests, not a claim that no lockfile exists anywhere in the repository.

## 5. IDE and workflow boundary

The IDE documentation describes a local dashboard for backend health, provider discovery, task creation/execution, task queue status, kernel module overview and plugin manifest overview.

The same documentation explicitly lists as not yet included:
- source-code editor;
- terminal emulator and file explorer;
- user authentication and role management for the IDE;
- remote access hardening;
- plugin package install/update controls;
- browser-based test suite and accessibility audit;
- production static hosting and release packaging.

The dashboard is not currently evidenced as the exclusive path for repository writes. Until a guarded writer is implemented and independently tested, direct GitHub writes can bypass the proposed gate.

The prior branch inspection found no files under `.github/workflows` on the inspected branch. Recheck the live branch tree before relying on this fact. No Actions workflows were enabled, changed, or triggered by this inventory.

## 6. CORE 0 gaps derived from the inventory

| ID | Gap | Required CORE 0 behavior |
|---|---|---|
| INV-01 | Optional checks can be skipped while script still prints success | Required check missing/not run => NOT VERIFIED or FAIL; block write |
| INV-02 | No evidence that tested bytes equal written bytes | Snapshot exact tree; hash every changed file and aggregate manifest; reject post-test mutation |
| INV-03 | No machine-readable quality report produced by the inspected scripts | Produce JSON and Markdown reports tied to exact tree, environment, commands and exit codes |
| INV-04 | Dependency versions are not fully locked by inspected manifests | Resolve, inventory, hash and record direct/transitive dependencies |
| INV-05 | No complete license/vulnerability decision in current validation scripts | Add license and security gates; unresolved material findings block |
| INV-06 | Frontend test/accessibility suite is not declared in inspected package scripts | Define and implement UI, accessibility and build checks appropriate to changed paths |
| INV-07 | No evidence the IDE is an exclusive GitHub write path | Implement guarded writer and verify no unapproved bypass is presented as protected |
| INV-08 | Manual acceptance checks are separate from automated script | Represent mandatory manual checks explicitly; NOT RUN blocks acceptance where required |
| INV-09 | Branch head can change between test and write | Re-read head and use expected-head compare-and-swap; reject race without force push |
| INV-10 | Post-write verification is not performed by the inspected validation scripts | Fetch resulting commit and report; verify exact content hashes and commit identity |

## 7. Required validation states

CORE 0 must distinguish:
- **PASS** — every required check ran against the exact candidate snapshot and passed.
- **WARNING** — non-blocking finding with explicit owner acknowledgement, where policy permits.
- **FAIL** — a required check failed; write blocked.
- **NOT VERIFIED** — required check was skipped, unavailable, inconclusive, lacked evidence, or did not run; write blocked.

A green process exit code is not sufficient if a required check was skipped or not represented in the evidence report.

## 8. Inventory execution record

- Read-only file inspection: completed for the paths cited in this document.
- Python tests: NOT RUN during this inventory.
- Python compilation: NOT RUN during this inventory.
- Ruff: NOT RUN during this inventory.
- Frontend build: NOT RUN during this inventory.
- Dependency resolution and `pip check`: NOT RUN during this inventory.
- Security and secret scan: NOT RUN during this inventory.
- License audit: NOT RUN during this inventory.
- UI/accessibility tests: NOT RUN during this inventory.
- GitHub Actions: NOT invoked.
- Repository writes during inspection: none before this inventory document.
- Gate status: CORE 0 is not implemented; this document is a bootstrap record, not gate-verified evidence.

## 9. Acceptance criteria for C0.1

C0.1 may be considered fully specified only when:
1. The inventory can be regenerated from a clean checkout and reports the exact repository and commit.
2. File discovery is complete and distinguishes source, tests, docs, scripts, manifests, lockfiles, generated files and workflows.
3. Every identified test/build entry point is recorded with its required tools and skip/fail behavior.
4. Dependency manifests and lockfiles are inventoried without claiming a full license audit prematurely.
5. Branch protection and repository rules are reported as verified, unverified, or unavailable with evidence.
6. No test or workflow is silently skipped.
7. Inventory generation is covered by tests, including missing files, malformed manifests and unavailable tools.

## 10. Next step

Proceed to C0.2 — policy/configuration schema, while preserving C0.1 as an inventory baseline. Before any future source-code write, implement strict local test orchestration and exact-content hashing; until the guarded writer is operational, all documentation writes remain explicitly classified as bootstrap exceptions and must not be represented as 100% gate-tested.
