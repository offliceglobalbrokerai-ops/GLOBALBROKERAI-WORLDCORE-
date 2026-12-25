# WORLD CORE AUTO BUILDER X

## Purpose

The builder is the local-first project coordinator for inspecting and validating a checked-out GLOBALBROKERAI-WORLDCORE repository. It turns a repository checkout into a reproducible build-and-test sequence. It does not pretend that missing business capabilities can be generated from names or inventory metadata.

## Safety model

- Default invocation is **plan-only** and does not change project files.
- `--execute` runs only explicit, allow-listed local commands: Python compile checks, pytest, Ruff and the declared frontend build script.
- `--install-deps` is a separate opt-in and requires `--execute`. It uses the Python project metadata and, when available, the frontend lockfile.
- A failed step stops the pipeline. The report records passed, failed, skipped and unavailable checks.
- It never runs GitHub Actions, fetches or merges branches, pushes commits, resets or cleans a worktree, deletes source data, or executes plugin archives.
- Git branches and submodules are inventoried locally. Their code is not automatically merged or trusted.
- The builder does not create credentials, configure payment providers, certify legal compliance, or claim production readiness.

## Run

From the repository root:

```bash
python scripts/worldcore_builder.py
```

Run local checks and available builds:

```bash
python scripts/worldcore_builder.py --execute --report build/worldcore-builder-report.json
```

On a trusted network, explicitly install declared development dependencies and build:

```bash
python scripts/worldcore_builder.py --execute --install-deps --report build/worldcore-builder-report.json
```

The Python project supports Python 3.11+. The frontend requires Node.js/npm and a valid lockfile for reproducible `npm ci`. If a toolchain is missing, the builder reports the missing capability instead of silently installing software.

## What "build the whole platform" means

This first release coordinates the build of components already present in the checkout. It is not an autonomous feature developer and cannot safely turn every planned module, unmerged branch, or external integration into a working production service by itself.

The next controlled stages are:
1. Generate a machine-readable component manifest with source branch, owner, dependencies, tests and maturity state.
2. Resolve integration candidates in isolated worktrees and produce reviewable patches.
3. Add contract tests and integration tests for real module connections.
4. Produce platform packages and deployment manifests for supported targets.
5. Require explicit human review before merging integration changes or enabling external services.

A component is complete only when its implementation and acceptance tests exist and pass. An inventory entry, generated scaffold, successful import, or UI card is not proof of working functionality.
