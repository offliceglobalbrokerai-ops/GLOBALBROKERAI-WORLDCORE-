# Database integrity, backup and recovery

## Database integrity

`worldcore.database_integrity.inspect_database(path)` opens an existing SQLite file read-only and runs both `PRAGMA integrity_check` and `PRAGMA foreign_key_check`. The report is healthy only when SQLite returns exactly `ok` and no foreign-key violations exist. It never repairs or mutates a database.

## SQLite backup and restore

`SQLiteBackupManager.create(source, backup)` uses SQLite's online backup API, so committed data is copied consistently while the source may be in use. It verifies the staged copy before atomically publishing the backup and a JSON SHA-256/size manifest. `verify()` checks the manifest, bytes and SQLite integrity. `restore()` verifies before staging a new database and atomically replacing the destination; an invalid backup leaves an existing destination untouched.

## Scope and operational limits

- This chapter backs up one SQLite database file only. It does not back up LocalObjectStorage's separate object directory, arbitrary application files, secrets, or external services. A complete deployment backup must coordinate every database and object-store root.
- SHA-256 detects accidental or uncoordinated modification only when the manifest is protected separately. Store manifests off-device or sign them for stronger tamper evidence.
- Atomic rename is guaranteed only within the same filesystem; the temporary file is deliberately created beside the destination.
- Restore requires the destination database to be closed by the application operator. Do not overwrite a live database or restore over a path used by active connections.
- These primitives do not encrypt backups. Use encrypted, access-controlled storage and tested off-device copies for production.

## Tests

Focused tests cover read-only integrity inspection, backup/verify/restore, checksum tampering and preserving an existing destination after verification failure. Tests were added but not executed in the GitHub-only implementation session.
