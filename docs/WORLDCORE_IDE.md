# WORLDCORE IDE

The first WORLDCORE IDE increment is a React + TypeScript dashboard built with
Vite. It is a control surface for the existing local FastAPI backend, not yet
a full source-code editor or terminal environment.

## Start locally

Terminal 1, from the repository root:

```bash
pip install -e ".[dev]"
uvicorn worldcore.app:app --host 127.0.0.1 --port 8000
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

## Included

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
