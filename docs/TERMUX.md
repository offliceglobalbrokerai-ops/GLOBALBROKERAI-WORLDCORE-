# Termux installation

This installer targets Android devices running the Termux app. It installs
Python, Git and Node.js LTS through Termux packages, clones the repository only when the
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

## Initial administrator

After installation and before starting the service, create the first local
Kernel operator:

```bash
cd "$HOME/GLOBALBROKERAI-WORLDCORE"
.venv/bin/python scripts/bootstrap_kernel_admin.py --database data/worldcore.sqlite3 --env-file data/kernel-admin.env
```

The command asks for an e-mail, display name and password without echoing the
password. It creates the account locally and writes the operator allowlist to
a private mode-0600 file. It refuses to overwrite an existing allowlist. Keep
the file private; it is loaded automatically by the start script.

## Start

The installer builds the production React interface into `frontend/dist`.
Start the complete local software (API and interface on one port) with:

```bash
bash "$HOME/GLOBALBROKERAI-WORLDCORE/scripts/termux/start.sh"
```

Open `http://127.0.0.1:8000/` in the Android browser. The API health check
is `http://127.0.0.1:8000/health`. Stop the service with Ctrl+C. Data is stored
locally in `data/worldcore.sqlite3`.

To rebuild only the interface after updating frontend source:

```bash
cd "$HOME/GLOBALBROKERAI-WORLDCORE/frontend"
npm install --no-audit --no-fund --package-lock=false
npm run build
```

## Constraints

- The API binds to loopback only; do not expose it to a public network.
- The installer installs Node.js LTS to build the local production interface. It does not install Ollama, remote AI APIs, Docker, or paid services.
- AI provider availability depends on an explicitly configured local provider.
- PostgreSQL, Android APK packaging, background service management, backups,
  and device-specific performance validation are not included yet.
- Keep the repository and Python virtual environment in app-private Termux
  storage rather than shared storage.

The script is idempotent with respect to an existing Git checkout and does not
overwrite project files. Package installation still requires network access
to Termux repositories and Python package indexes.
