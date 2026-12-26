# WORLD CORE X — Web Development & Engineering Engine

## Purpose

A local-first, read-only catalogue and capability-discovery layer for the web development stack. It is the first implementation layer for a future project builder and controlled build/test pipeline.

## Feature tree

- **01 Front End**
  - Languages: HTML5, CSS3, JavaScript, TypeScript
  - Frameworks: React, Vue, Next.js
  - UI and styling libraries: shadcn/ui, Tailwind CSS, Bootstrap
- **02 Back End**
  - Languages and runtimes: Node.js, Python, PHP, TypeScript, Java
  - Databases: MySQL, MongoDB, PostgreSQL
  - API interfaces: REST, GraphQL
- **03 Engineering and delivery**
  - Quality and security: automated testing, accessibility, application security, observability
  - Build and delivery: reproducible builds, deployment, technical documentation

Every catalogue item has a stable ID, category, implementation kind, local tool requirements and capability list.

## Current implementation

- `worldcore/web_development.py`: hierarchical catalogue, safe toolchain discovery and status snapshot.
- `GET /web-development/catalogue`: read-only JSON endpoint.
- `tests/test_web_development.py`: catalogue coverage, copy isolation, discovery behavior and safety tests.

## Safety boundary

Discovery calls `shutil.which` only. It does not execute a discovered binary, install packages, download runtimes, start databases, compile source code or execute user code. Absolute executable paths are never returned by the API.

This endpoint is informational. A future project generator, compiler runner, database connector or deployment service must be a separate capability with explicit identity, permissions, policy checks, resource limits, audit records and approval gates. The Kernel remains the enforcement boundary; OMEGA supervises but does not bypass Kernel policy.

## Local validation

Run from the repository root:

```bash
python -m pytest -q tests/test_web_development.py
python -m ruff check worldcore/web_development.py tests/test_web_development.py
```

No GitHub Actions workflow is required or added.
