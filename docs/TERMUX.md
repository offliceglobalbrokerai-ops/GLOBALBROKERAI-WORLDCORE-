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

Open `http://127.0.0.1:8000/health` on the same device. The launcher uses the guarded `worldcore-serve` command and binds to loopback. Stop the service with
Ctrl+C. Data is stored locally in the repository's `data/` directory.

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


## OMEGA runtime diagnostics

After updating the checkout to the `feature/omega-central-brain` branch and
reinstalling the editable package in its virtual environment, inspect the
device-adaptive runtime profile:

```bash
worldcore-omega-runtime inspect
worldcore-omega-runtime profile
```

When the local API is running, the read-only runtime status is available at
`http://127.0.0.1:8000/omega/runtime`. If API bearer authentication is
configured, send the configured authorization header.

The runtime detects the host and selects a bounded resource profile. API
startup initializes it and validates OMEGA authority. This first increment
does not start autonomous workers or claim that all OMEGA subfunctions execute.
