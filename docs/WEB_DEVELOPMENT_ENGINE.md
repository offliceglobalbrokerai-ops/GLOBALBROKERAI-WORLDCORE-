# WORLD CORE X — Web Development & Engineering Engine

## Purpose

A local-first catalogue and read-only capability-discovery layer for the web development stack. It provides the stable inventory consumed by WORLDCORE IDE and is the first implementation layer for a future project builder and controlled build/test pipeline.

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

- `worldcore/web_development.py`: hierarchical catalogue, safe toolchain discovery and snapshot.
- `worldcore/web_development_integration.py`: read-only adapter connected to the existing AI Orchestrator, OMEGA control plane and Kernel.
- `GET /web-development/catalogue`: read-only JSON endpoint for the catalogue, local toolchain status and integration status.
- `frontend/src/WebDevelopmentPanel.tsx`: interactive, read-only WORLDCORE IDE panel for the technology tree, toolchain state and platform integration status.
- `frontend/src/api.ts` and `frontend/src/App.tsx`: typed endpoint client and IDE panel registration.
- `application.state.web_development`: application-level integration instance.
- OMEGA service binding: the adapter is registered under `web_development`.
- `tests/test_web_development.py`: catalogue coverage, copy isolation, discovery behavior, endpoint and safety tests.
- `tests/test_web_development_integration.py`: regression coverage for platform service bindings, accurate IDE connection status, read-only HTTP behavior and explicit safety state.

## API contract

The endpoint returns:

- `service`, `version`, and the hierarchical `catalogue`.
- `summary`: section, group and item counts plus local toolchain availability totals.
- `toolchains`: one status record per catalogue item. Status is `available`, `not_installed`, or `not_applicable`; only command names are returned, never executable paths.
- `integrations`: explicit connection state for AI Orchestrator, OMEGA, Kernel and WORLDCORE IDE. The IDE entry reports `connected: false` and `surface_available: true` until an IDE client actually connects; the endpoint alone is not evidence of a live client connection.
- `safety`: explicit false values for package installation, runtime downloads, compiler execution, user-code execution, database startup, absolute-path exposure, automatic provider fallback, Kernel execution capability grants and external dispatch.

The AI Orchestrator reports available providers, but provider routing remains explicit. The endpoint does not submit work to an AI provider.

## Safety boundary

Toolchain discovery calls `shutil.which` only. It does not execute a discovered binary, install packages, download runtimes, start databases, compile source code or execute user code. Absolute executable paths are never returned by the API.

The adapter observes existing platform services; it does not grant capabilities or bypass their policies. OMEGA supervises and the Kernel remains the enforcement boundary. External dispatch is disabled and no automatic or paid AI-provider fallback is performed.

This endpoint is informational. A future project generator, compiler runner, database connector or deployment service must be a separate capability with explicit identity, permissions, policy checks, resource limits, audit records and approval gates. Discovery status must never be interpreted as permission to execute a tool.

## Local validation

Run from the repository root in the target Termux environment:

```bash
python -m pytest -q tests/test_web_development.py tests/test_web_development_integration.py tests/test_ide_projects.py
python -m ruff check worldcore/web_development.py worldcore/web_development_integration.py worldcore/project_store.py worldcore/app.py tests/test_web_development.py tests/test_web_development_integration.py tests/test_ide_projects.py
```

These commands are required local validation, not a claim that the tests have already passed. Keep the stacked pull request in Draft until PR #84 and its upstream dependencies are reviewed, these checks pass locally, and the integration is independently reviewed.

Frontend validation from `frontend/`: `npm run build`. The technology panel consumes the read-only catalogue. Project Builder creates metadata records only; controlled file creation, compilation and execution remain future capabilities.

No GitHub Actions workflow is required or added.


## WORLDCORE IDE Project Builder

The local IDE now exposes a metadata-only project registry:

- `GET /projects`: list projects in the authenticated account's private workspace.
- `POST /projects`: create a project record with name, description, language and framework in the authenticated account's workspace.
- `GET /projects/{project_id}`: read one project record only when it belongs to the authenticated account.
- All project routes require a valid account bearer session; project ownership is derived from the authenticated user ID, never from a caller-supplied workspace ID.
- WORLDCORE IDE includes account registration/sign-in and keeps the account token in session-scoped browser storage; it sends that token only to account-session and project endpoints.
- `worldcore/project_store.py`: SQLite-backed registry with case-insensitive unique names per workspace.
- `frontend/src/ProjectBuilderPanel.tsx`: project creation form, project list and metadata detail view.

Project creation does not create project directories, write source files, install dependencies, invoke compilers, start services or execute code. Unauthenticated requests are rejected and one account cannot list or open another account's project records. Records are stored in the same local SQLite database configured for WORLDCORE. Workspace identifiers are isolated at the store and API layers. Authenticated ownership is enforced for project endpoints. Controlled file-system workspaces remain future work.

Focused regression coverage is in `tests/test_ide_projects.py`. Run it with `pytest tests/test_ide_projects.py` from the repository root.
