# Storage object consistency and secrets boundary

## Storage consistency

`worldcore.storage_recovery.inspect_storage(storage)` scans a bounded number of metadata rows, verifies each active object's regular-file status, size and SHA-256, and reports non-active states and unreferenced files. The default is read-only. With `repair=True`, inconsistent active metadata is moved to `quarantined` and an audit event is written; files and rows are never deleted by the repair routine. Orphan files are reported for manual review only.

The scan is bounded by `max_objects`; it should be run as a maintenance operation, not on request paths. It is not a transactionally frozen snapshot while uploads or replacements are in progress. Schedule it during a maintenance window or coordinate it with application writes for authoritative results.

## Secrets boundary

`EnvironmentSecretProvider` resolves values only from `WORLDCORE_SECRET_*` process environment variables. Names are validated, missing required values fail explicitly, and `SecretValue` redacts string and representation output. The provider does not write secrets to SQLite, kernel configuration, logs or files. Callers must explicitly use `reveal()` only at the integration boundary that needs the credential.

Environment variables are a deployment injection mechanism, not a complete secrets vault: process environments may be visible to privileged operators or diagnostics. Production deployments should inject secrets from an OS secret manager and rotate them; never commit populated `.env` files.

## Tests

Focused tests cover healthy scans, quarantine without destructive deletion, orphan reporting and secret redaction/validation. They were added but not executed in the GitHub-only implementation session.
