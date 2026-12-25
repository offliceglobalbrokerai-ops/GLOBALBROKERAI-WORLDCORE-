# WORLDCORE IDE

The first WORLDCORE IDE increment is a React + TypeScript dashboard built with
Vite. It is a control surface for the existing local FastAPI backend, not yet
a full source-code editor or terminal environment.

## Start locally

Terminal 1, from the repository root:

```bash
pip install -e ".[dev]"
worldcore-serve
```

Terminal 2:

```bash
cd frontend
npm install
npm run dev
```

Open the local Vite address printed by the dev server. The development proxy
forwards `/health`, `/tasks`, `/ai`, `/kernel`, and `/plugins` to
`http://127.0.0.1:8000`.

For a separately hosted backend, copy `.env.example` to `.env.local` and set
`VITE_API_BASE_URL` to its explicit URL. Do not expose the unauthenticated API
to an untrusted network.

## One-command local startup\n\nFrom the repository root, run:\n\n```bash\nbash scripts/start-local-platform.sh\n```\n\nThe script checks Node.js, npm and the local API launcher, starts the API on\nloopback when it is not already running, installs frontend dependencies when\nneeded, runs the TypeScript/Vite production build, and starts the production\npreview at `http://127.0.0.1:4173`. Press Ctrl+C to stop the processes started\nby the script. An API that was already running is left untouched.\n\nThe script does not use GitHub Actions. Node.js and npm must be installed. If\n`worldcore-serve` is not on PATH and is outside the repository `.venv`, set\n`WORLDCORE_SERVE_BIN` to its executable path.\n\n## Included

- Backend health and connection state.
- Provider discovery from `GET /ai/providers`.
- Task creation and explicit execution through the task API.
- Persistent task queue status and manual run for queued tasks.
- Kernel module and plugin manifest overview.
- Typed API client and responsive dashboard layout.

## Not included yet

- Monaco/CodeMirror source editor, terminal emulator or file explorer.
- User authentication, role management or remote access hardening.
- Plugin package install/update controls.
- Browser-based test suite and accessibility audit.
- Production static hosting and release packaging.

The dashboard never selects a paid provider automatically. The provider and
model are explicitly displayed and submitted with each task.

## GLOBALBROKERAI public landing page

The frontend now opens on the Czech GLOBALBROKERAI – WORLD CORE X landing page.
It introduces the platform, lets visitors choose a customer profile, search and
inspect the platform areas, and links into the existing WORLDCORE IDE dashboard.
The dashboard remains available through the “Pracovní prostor” action and its
“Hlavní stránka” return control. The landing page is a frontend presentation
layer; it does not imply that planned marketplace, payments, cloud, or account
services are already implemented in the backend.
