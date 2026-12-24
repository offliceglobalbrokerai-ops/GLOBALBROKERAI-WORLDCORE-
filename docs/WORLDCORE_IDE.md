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

Open `http://127.0.0.1:5173` on the same device. The development proxy
forwards API calls, including `/kernel`, to `http://127.0.0.1:8000`.

### Android / Termux

Start the API in one Termux session with `scripts/termux/start.sh`. In a second
session, start the frontend with:

```bash
bash "$HOME/GLOBALBROKERAI-WORLDCORE/scripts/termux/start-frontend.sh"
```

The frontend launcher installs Node.js LTS through Termux when npm is missing,
installs frontend dependencies on first run, and binds Vite to `127.0.0.1`.
Open `http://127.0.0.1:5173` in the browser on the same Android device.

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
