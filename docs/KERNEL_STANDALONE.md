# Standalone WORLDCORE Kernel

## Scope

The kernel is a local metadata and governance service. It persists module
registry state, capability grants, lifecycle events, execution records and an
integrity-checked audit chain in SQLite. It can be operated without starting
the wider WORLDCORE API server.

The command-line interface does not execute plugin code itself. Plugin
execution remains a separate opt-in boundary and requires a separately
reviewed OS sandbox launcher. A healthy metadata kernel is not a claim that
plugin execution isolation is ready.

## Install

Use Python 3.11 or newer and install the repository package:

```bash
python -m pip install -e .
```

This installs the `worldcore-kernel` command.

Create a new, private standalone installation with:

```bash
worldcore-kernel --database ./var/worldcore/kernel.sqlite3 install
```

`install` refuses an existing database and symbolic-link path components. On
POSIX systems it creates missing installation directories with mode `0700`
and reserves the database file exclusively with mode `0600` before SQLite
opens it or writes database/journal data. Windows uses the current account and
parent-directory ACLs; this command does not create or validate Windows ACLs.
The command verifies SQLite integrity before reporting installation success. The
schema version is stored in SQLite `PRAGMA user_version` and updated in the same
transaction as schema initialization. Schema version 2 adds persisted module-to-Kernel-API compatibility constraints; existing module rows migrate with the legacy wildcard (`*`) policy. A database created by a newer WORLDCORE
release is refused before schema changes are attempted; install the matching or
newer software release rather than opening it with an older kernel. Before upgrading
an existing file-backed database, the kernel creates a private, timestamped SQLite
backup beside it and verifies database integrity and the audit chain when present.
A failed schema transaction rolls back while the pre-migration backup is retained
for operator-led recovery. In-memory stores do not create filesystem backups.
Use a directory reserved for this one installation; do not share its database
between unrelated deployments.

## Commands

Select a database for every operation. The default is
`data/worldcore-kernel.sqlite3`.

```bash
worldcore-kernel --database ./data/kernel.sqlite3 init
worldcore-kernel --database ./data/kernel.sqlite3 status
worldcore-kernel --database ./data/kernel.sqlite3 doctor
worldcore-kernel --database ./data/kernel.sqlite3 upgrade
worldcore-kernel --database ./data/kernel.sqlite3 modules
worldcore-kernel --database ./data/kernel.sqlite3 register example.module 1.0.0
worldcore-kernel --database ./data/kernel.sqlite3 grant example.module example.read
worldcore-kernel --database ./data/kernel.sqlite3 enable example.module
worldcore-kernel --database ./data/kernel.sqlite3 disable example.module
worldcore-kernel --database ./data/kernel.sqlite3 revoke example.module example.read
worldcore-kernel --database ./data/kernel.sqlite3 unregister example.module
worldcore-kernel --database ./data/kernel.sqlite3 audit
worldcore-kernel --database ./data/kernel.sqlite3 backup ./backups/kernel.sqlite3
worldcore-kernel restore ./backups/kernel.sqlite3 --destination ./data/restored.sqlite3
```

- `init` creates the database and verifies SQLite integrity.
- `status` reports storage, module dependency, capability, event-bus,
  resource-accounting and audit health.
- `upgrade` opens the database and applies any pending schema migration. It reports the resulting schema version, pre-migration backup path (if needed), SQLite integrity and audit-chain integrity. Other commands also migrate older databases when they first open them.
- `doctor` performs a read-only installation diagnostic and reports the kernel
  health summary, SQLite integrity and foreign-key check, schema version, and
  audit-chain integrity together. It exits 1 if any of these checks fails.
- `modules` prints the persisted module registry as JSON.
- `register`, `enable`, `disable` and `unregister` manage declarative module lifecycle.
- `grant` and `revoke` manage explicit module capability grants.
- `audit` verifies the audit hash chain and event linkage.
- `backup` creates a new consistent backup and verifies SQLite, foreign keys
  and audit integrity before reporting success.
- `restore` verifies the source backup and restores it to a new destination.
  Existing files and symbolic links are refused; restore never overwrites.

All commands emit JSON. A successful command exits with status 0. A failed
health or integrity check exits with status 1. Invalid operations and
operational failures are reported to stderr and exit with status 2.


## API server startup

The repository installs a separate `worldcore-serve` entry point for the
HTTP API. Start it in the foreground under an operating-system service
manager rather than using a custom PID-file daemon:

```bash
worldcore-serve --host 127.0.0.1 --port 8000
```

The default bind is loopback-only. A non-loopback literal IP address requires
`WORLDCORE_API_TOKEN` to contain at least 32 non-whitespace characters.
Use a secret manager or protected service environment; do not put the token
on the command line or in source control. The server validates TCP port
bounds before startup and is explicitly configured for one worker process.
For remote access, place a separately configured TLS reverse proxy in front
of the loopback service and restrict network access at the host firewall.

Run the server under a dedicated unprivileged OS account with a private
working directory, explicit environment file permissions, restart policy and
logs managed by systemd, launchd or Windows Service Control Manager. Service
unit files must be reviewed and customized for the target host before use;
the repository does not silently install or enable operating-system services.

## Linux systemd service template

The repository includes `deploy/systemd/worldcore.service` as a reviewable
starting point for a single-instance Linux deployment. It runs the API as the
unprivileged `worldcore` account, uses systemd's private `/var/lib/worldcore`
state directory, restricts writes to that state directory, and lets systemd
manage the process group and restart policy. The API database path is selected
at process startup with `WORLDCORE_DATABASE_PATH`; the default remains
`data/worldcore.db` for local development.

Before enabling the unit, an administrator must create the `worldcore` user
and group, install the package and virtual environment under `/opt/worldcore`,
create `/etc/worldcore/worldcore.env` with mode `0600`, and review the paths,
Python environment, environment variables, network policy and filesystem
permissions for the host. The environment file should contain secrets such as
`WORLDCORE_API_TOKEN` and `WORLDCORE_KERNEL_ADMINS`; do not commit it. The
service binds to loopback by default. Configure a separately managed TLS
reverse proxy if remote access is required.

Review and validate the customized unit before activation:

```bash
sudo systemd-analyze verify deploy/systemd/worldcore.service
sudo systemctl daemon-reload
sudo systemctl enable --now worldcore.service
sudo systemctl status worldcore.service
```

These are operator instructions, not evidence that the unit has been installed
or validated on a target machine. The template does not configure a reverse
proxy, firewall, TLS certificates, OS account, package installation or secret
provisioning.

## First local operator bootstrap

For a single local application installation, the repository includes
`scripts/bootstrap_kernel_admin.py`. Run it once from the repository root
after installing the package:

```bash
python scripts/bootstrap_kernel_admin.py --database data/worldcore.db --env-file data/kernel-admin.env
```

It creates an account locally, prompts for the password without echo, and
writes that account's ID to a private mode-0600 allowlist file. The command
refuses to overwrite an existing allowlist. The service launcher must load
that file before starting. This is a trusted local installation command, not
an API endpoint; do not expose bootstrap functionality to remote users.

## Kernel operator access

Kernel administration endpoints require a valid account bearer session and an
explicit user-ID allowlist. Configure the local operator IDs in the backend
environment before opening the control center:

```bash
export WORLDCORE_KERNEL_ADMINS="user-id-1,user-id-2"
```

Create the operator account through the account registration flow, then
authenticate and read its `user_id` from `GET /auth/me`. Add that exact ID
to `WORLDCORE_KERNEL_ADMINS` and restart the backend service. The operator
signs in through the Kernel Control Center; MFA login challenges are supported
by the interface. An authenticated account that is not in the allowlist
receives HTTP 403. Missing or invalid sessions receive HTTP 401. Successful
module, capability and configuration mutations add a separate audit event
attributed to the operator's account ID.

Do not put passwords, bearer tokens or API credentials in kernel configuration.

## Multiple independent installations

The Kernel Control Center frontend is a shared software interface distributed
with the repository. It does not create a shared control plane or shared
customer database. Each deployment must use its own protected Kernel SQLite
database, operator account configuration, backup location and service
credentials. Never point unrelated customer deployments at the same writable
Kernel database.

The Control Center's **Installation** tab stores a display name and environment
label under the `control_center.installation` key in that installation's own
Kernel configuration store. The existing authenticated, operator-only
configuration endpoint writes this profile and records the mutation in that
installation's audit chain. The profile is operational metadata, not a tenant
isolation mechanism; isolation depends on separate databases, service
processes, filesystem permissions and secrets for each deployment.

Updating the shared frontend code changes the interface delivered by the next
software release. It does not merge or overwrite the independent installation
profiles or customer data.

## Operational boundaries

- Keep the database and backup directories writable only by the service
  operator.
- Store backups on a separate protected volume for disaster recovery.
- Do not copy a live SQLite database file as a substitute for the online
  `backup` command.
- Restore into a new path, verify it with `status` and `audit`, then switch
  application configuration during a controlled maintenance window.
- The CLI does not manage operating-system service registration, automatic
  upgrades, GUI administration, key rotation or remote fleet management.
- The built-in plugin sandbox remains opt-in and host-dependent. Review
  [Linux sandbox operations](LINUX_SANDBOX.md) before enabling execution.

## Verification

Run the focused CLI and store lifecycle tests locally:

```bash
pytest -q tests/test_kernel_cli.py tests/test_kernel_store_lifecycle.py
ruff check worldcore/kernel/cli.py tests/test_kernel_cli.py
```

These commands are instructions for a local operator; committing tests does
not mean they have already been executed.
