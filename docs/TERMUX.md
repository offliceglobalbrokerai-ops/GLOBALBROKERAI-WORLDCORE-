# Termux installation

This installer targets Android devices running the Termux app. It installs
Python and Git through Termux packages, clones the repository only when the
destination does not already exist, creates an isolated Python virtual
environment, and installs the local WORLDCORE package.

## Install

From the repository root in Termux:

```bash
bash scripts/termux/install.sh
```

The default installation directory is
`$HOME/GLOBALBROKERAI-WORLDCORE`. To choose another directory:

```bash
WORLDCORE_HOME="$HOME/apps/worldcore" bash scripts/termux/install.sh
```

The installer refuses to overwrite an existing non-Git directory. It does not
silently pull or replace an existing checkout.

## Start

```bash
bash "$HOME/GLOBALBROKERAI-WORLDCORE/scripts/termux/start.sh"
```

Open `http://127.0.0.1:8000/health` on the same device to check the API. The launcher uses the guarded `worldcore-serve` command and binds to loopback. Stop the service with Ctrl+C. Data is stored locally in the repository's `data/` directory.

## Start the visual interface

Keep the API running in the first Termux session. Open a second Termux session and run:

```bash
bash "$HOME/GLOBALBROKERAI-WORLDCORE/scripts/termux/start-frontend.sh"
```

The first run installs Node.js LTS if npm is unavailable and downloads the frontend packages. Then open `http://127.0.0.1:5173` in the browser on the same Android device. The interface and API both remain bound to loopback; they are not published to the internet. Stop the frontend with Ctrl+C.

## Constraints

- The API binds to loopback only; do not expose it to a public network.
- The installer does not install Ollama, remote AI APIs, Docker, or paid services.
- AI provider availability depends on an explicitly configured local provider.
- PostgreSQL, Android APK packaging, background service management, backups,
  and device-specific performance validation are not included yet.
- Keep the repository and Python virtual environment in app-private Termux
  storage rather than shared storage.

The script is idempotent with respect to an existing Git checkout and does not
overwrite project files. Package installation still requires network access
to Termux repositories and Python package indexes.
