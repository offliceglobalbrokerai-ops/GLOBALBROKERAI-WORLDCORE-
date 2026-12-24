# Installing a WORLD CORE X release bundle

## Supported target

The current release bundle targets Linux with Python 3.11 or newer. It is a
local, single-instance deployment. The API binds to 127.0.0.1 by default and
the React production UI is served from the same origin.

## Install

Extract the timestamped archive, enter its root directory and run:

```bash
bash scripts/release/install.sh
```

The installer creates a private virtual environment and installs the backend
wheel and its declared Python dependencies. Package-index access is required
unless those dependencies are already available to pip.

## Initial administrator

Before the first start, create the initial local Kernel operator:

```bash
.venv/bin/python scripts/bootstrap_kernel_admin.py --database data/worldcore.sqlite3 --env-file data/kernel-admin.env
```

The command prompts for account details, reads the password without echo,
creates the account in the local database, and writes the operator allowlist
to a private mode-0600 file. It refuses to overwrite an existing allowlist.
The launcher loads this file automatically. Do not share or commit it.

## Start

```bash
bash scripts/release/start.sh
```

Open `http://127.0.0.1:8000/`. The API health endpoint is
`http://127.0.0.1:8000/health`. Stop the process with Ctrl+C.

The persistent SQLite database is stored at `data/worldcore.sqlite3`.
Override `WORLDCORE_DATABASE_PATH`, `WORLDCORE_HOST` or `WORLDCORE_PORT`
before starting if required. Do not expose the API to a public network without
a separately reviewed TLS reverse proxy, strong operator authentication and
network policy.

## Operator access

The bootstrap command creates a local account and writes its user ID to the
private `WORLDCORE_KERNEL_ADMINS` allowlist file. The launcher loads that file
at startup. Kernel administration still requires a valid account session and
the explicit allowlist; no demo credentials or public admin-registration
endpoint are added.

## Scope and limitations

This is an installable local Linux bundle, not a signed Windows/macOS/Android
installer. The release builder runs the backend verification script before
packaging by default and the frontend production build. A successful build
does not by itself certify the plugin sandbox, host isolation, backup restore,
multi-tenant security or production readiness. See
[RELEASE_AND_SECURITY_GATES.md](RELEASE_AND_SECURITY_GATES.md).
