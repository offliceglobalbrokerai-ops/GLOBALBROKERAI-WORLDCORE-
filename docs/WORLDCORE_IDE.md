# WORLDCORE IDE

The first WORLDCORE IDE increment is a React + TypeScript dashboard built with
Vite. It is a control surface for the existing local FastAPI backend, not yet
a full source-code editor or terminal environment.

## Start locally

From the repository root, install the Python package and development tools:

```bash
pip install -e ".[dev]"
worldcore-serve
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local Vite address printed by the dev server. The development and
production-preview proxies forward API requests to `http://127.0.0.1:8000`.
Use the supported `worldcore-serve` launcher so the backend network-binding
safeguards remain active.

For a separately hosted backend, set `VITE_API_BASE_URL` to its explicit URL
at build time. Do not expose the local API to an untrusted network without
its required authentication and network-binding protections.

## One-command local startup

From the repository root, run:

```bash
bash scripts/start-local-platform.sh
```

The script checks Node.js, npm and curl. If the backend launcher is not
installed, it creates the repository-local `.venv`, installs the Python
package, starts the API on loopback, installs frontend dependencies when
needed, runs the TypeScript/Vite production build, and starts the production
preview at `http://127.0.0.1:4173`. Press Ctrl+C to stop the processes started
by the script. An API that was already running is left untouched.

The script does not use GitHub Actions. Node.js, npm and Python 3 must be
installed. Set `WORLDCORE_PYTHON_BIN` or `WORLDCORE_SERVE_BIN` only when the
automatic executable discovery is unsuitable. The first run needs network
access to install the declared Python and npm packages.

## Included

- Backend health and connection state.
- Provider discovery from `GET /ai/providers`.
- Task creation and explicit execution through the task API.
- Persistent task queue status and manual run for queued tasks, scoped to the signed-in account.
- Persistent PICO metric history, summaries and deletion scoped to the signed-in account.
- Personal Intelligence records with selectable detail view, knowledge graph, discovery, matching, metadata-only agent registry, approval request and decision history, audit events, consent-gated CSV import/export and import history.
 Approval requester and decision-maker identities are derived from the authenticated account session; clients cannot choose the audit actor.
- Kernel module and plugin manifest overview.
- Typed API client and responsive dashboard layout.
- Czech GLOBALBROKERAI public landing page with customer profiles, module
  search, module details and navigation to the existing dashboard.

## Not included yet

- Monaco/CodeMirror source editor, terminal emulator or file explorer.
- Plugin package install/update controls.
- Browser-based test suite and accessibility audit.
- Production static hosting and release packaging.

The dashboard never selects a paid provider automatically. The provider and
model are explicitly displayed and submitted with each task. Personal task API
routes require an authenticated account; each personal task is stored with its
owner ID, and list/read/run operations are restricted to that owner. Existing
legacy tasks without an owner remain in the local database but are not exposed
through a personal account's task list. PICO observations created before account scoping remain
unassigned and are not exposed through personal account metrics. Personal Intelligence records, agents, approvals, events and imports use an account-specific scope; legacy unassigned records remain outside personal account views.

## GLOBALBROKERAI public landing page

The frontend opens on the Czech GLOBALBROKERAI – WORLD CORE X landing page.
It introduces the platform, lets visitors choose a customer profile, search and
inspect the platform areas, and links into the existing WORLDCORE IDE dashboard.
The dashboard remains available through the “Pracovní prostor” action and its
“Hlavní stránka” return control. The landing page is a frontend presentation
layer; it does not imply that planned marketplace, payments, cloud, or account
services are already implemented in the backend.


## Browser account sessions

The account API supports registration, login, profile lookup and logout. On
login it issues a same-site, HttpOnly cookie named `worldcore_session`, so
browser JavaScript does not need to store the bearer credential. Existing API
clients may continue using the Authorization bearer header. For HTTPS
deployments set `WORLDCORE_COOKIE_SECURE=true`; the local loopback setup keeps
the Secure flag disabled so the cookie works over local HTTP. The cookie uses
`SameSite=Strict` and is cleared on logout.
