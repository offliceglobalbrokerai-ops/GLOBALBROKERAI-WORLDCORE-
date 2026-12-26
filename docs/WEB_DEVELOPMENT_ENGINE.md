# WORLD CORE X — Web Development & Engineering Engine

## Purpose

A local-first catalogue and read-only capability-discovery layer for the web development stack. It provides the stable inventory consumed by WORLDCORE IDE and includes an account-isolated project registry and bounded text-file workspace.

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
python -m pytest -q tests/test_web_development.py tests/test_web_development_integration.py tests/test_ide_projects.py tests/test_ide_project_workspace.py
python -m ruff check worldcore/web_development.py worldcore/web_development_integration.py worldcore/project_store.py worldcore/project_workspace.py worldcore/app.py tests/test_web_development.py tests/test_web_development_integration.py tests/test_ide_projects.py tests/test_ide_project_workspace.py
```

These commands are required local validation, not a claim that the tests have already passed. Keep the stacked pull request in Draft until PR #84 and its upstream dependencies are reviewed, these checks pass locally, and the integration is independently reviewed.

Frontend validation from `frontend/`: `npm run build`. The technology panel consumes the read-only catalogue. Project Builder creates account-owned metadata and supports bounded UTF-8 text-file editing, renaming, deletion and revision restore. Binary files, compilation, test execution and deployment remain future capabilities.

No GitHub Actions workflow is required or added.


## WORLDCORE IDE Project Builder

The local IDE now exposes a metadata-only project registry:

- `GET /projects`: list projects in the authenticated account's private workspace.
- `POST /projects`: create a project record with name, description, language and framework in the authenticated account's workspace.
- `GET /projects/{project_id}`: read one project record only when it belongs to the authenticated account.
- `POST /projects/{project_id}/workspace`: explicitly initialize the account-isolated project directory.
- `GET /projects/{project_id}/files`: list up to 500 relative file paths and sizes.
- `GET /projects/{project_id}/files/content?path=...`: read one UTF-8 text file.
- `PUT /projects/{project_id}/files/content`: create or replace one UTF-8 text file.
- `POST /projects/{project_id}/files/rename`: rename one regular file without replacing an existing destination.
- `DELETE /projects/{project_id}/files/content?path=...`: delete one regular file; directory deletion is not supported.
- `GET /projects/{project_id}/files/history?path=...`: list up to 50 previous UTF-8 revisions for one file (retention is capped at 50 per file).
- `POST /projects/{project_id}/files/restore`: restore a selected revision while preserving the current content as another revision.
- All project routes require a valid account bearer session; project ownership is derived from the authenticated user ID, never from a caller-supplied workspace ID.
- WORLDCORE IDE includes account registration/sign-in and keeps the account token in session-scoped browser storage; it sends that token only to account-session and project endpoints.
- `worldcore/project_store.py`: SQLite-backed registry with case-insensitive unique names per workspace.
- OMEGA service bindings expose the project registry and workspace service for supervisory visibility; this does not grant execution permissions.
- `worldcore/project_workspace.py`: account-hashed workspace roots, relative-path validation, symlink rejection, bounded file listing, UTF-8 text read/write, no-overwrite rename, regular-file deletion and per-file revision history with a 50-version retention cap.
- `frontend/src/ProjectBuilderPanel.tsx`: account sign-in, project creation, private project list, file explorer and text editor.
- The editor adds line numbers, case-insensitive in-file search, Tab/Enter editing shortcuts, escaped lightweight syntax coloring, and offline keyword suggestions for Python, JavaScript, TypeScript, React JSX/TSX, CSS and HTML. Tab accepts the first available completion; otherwise it inserts two spaces. Suggestions are static local vocabulary, not AI-generated or provider-backed.
- JSON files can be formatted locally with the built-in JSON parser/stringifier. Invalid JSON is left unchanged and an error is shown. No project source is executed.

Project creation stores metadata only. A separate explicit workspace-initialization action creates the project directory. File operations accept relative paths only, reject traversal and symlinks, list at most 500 files, and limit individual UTF-8 text files to 1 MB. Unauthenticated requests are rejected and one account cannot list or open another account's project records. No dependencies are installed, compilers invoked, services started or project code executed. Records are stored in the same local SQLite database configured for WORLDCORE. Workspace identifiers are isolated at the store and API layers. Authenticated ownership is enforced for project endpoints. The current workspace supports bounded UTF-8 text-file creation, reading, updating, renaming, deletion and restoration of saved revisions (up to 50 retained revisions per file). Binary files, directory deletion, Git operations, compilation, test execution and deployment remain future capabilities.

Focused regression coverage is in `tests/test_ide_projects.py` and `tests/test_ide_project_workspace.py`. Run both with `pytest tests/test_ide_projects.py tests/test_ide_project_workspace.py` from the repository root.
