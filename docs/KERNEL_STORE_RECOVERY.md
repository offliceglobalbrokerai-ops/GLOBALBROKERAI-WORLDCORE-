# Kernel database recovery and schema history

## Recovery checks

`KernelStore.recovery_check(path)` is a read-only preflight for a candidate SQLite backup. It checks SQLite integrity, foreign keys, the append-only audit chain and core record counts. A failed check returns a bounded error type and does not modify the source backup or the active database.

## Restore safety

`KernelStore.restore_from_backup(source, destination)`:

1. Refuses the source path as the destination.
2. Verifies the source before copying.
3. Copies into a temporary file in the destination directory.
4. Rechecks SQLite integrity, foreign keys and audit-chain integrity on the temporary copy.
5. Flushes the file to disk and atomically publishes it with a no-overwrite hard link.
6. Removes the temporary file on failure.

The restore operation always targets a new path. It does not replace a live database in place, remove WAL files, or attempt an automatic destructive repair. An operator must stop the service and perform a separately reviewed cutover after validating the restored database.

## Schema history

The kernel now records a checksummed baseline in `kernel_schema_migrations`. Existing databases receive baseline version 1 after the idempotent legacy schema initialization completes. Future kernel schema changes must use a new monotonically increasing version and immutable checksum; changing an already-applied migration is a startup error.

This baseline records the existing schema state; it does not claim that every historical inline DDL operation has been converted into a fully replayable migration chain.

## Verification boundary

Unit tests cover read-only recovery checks, tampered migration history, restore publication and no-overwrite behavior. They do not replace device-specific crash/power-loss drills, filesystem validation, backup retention policy or production restore exercises.
