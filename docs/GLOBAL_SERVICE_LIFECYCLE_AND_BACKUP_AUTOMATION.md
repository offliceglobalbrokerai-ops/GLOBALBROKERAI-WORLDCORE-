# Global Service Lifecycle Governance X and Backup Restore Automation X

## Global Service Lifecycle Governance X

`worldcore.lifecycle.ServiceLifecycle` provides deterministic service startup and shutdown:

- Services are registered with trusted start/stop callbacks and explicit dependencies.
- Startup uses dependency-first topological ordering.
- Shutdown runs in reverse order.
- A startup failure marks the failing service and rolls back only services that completed startup.
- Duplicate registrations, unknown dependencies, dependency cycles, late registration and invalid transitions are rejected.
- Snapshot output exposes state names and ordering only; it does not expose callback objects or exception text.
- Repeated start while running and repeated shutdown after stop are idempotent.

The FastAPI application now registers AI CORE ONE and the kernel worker pool with this lifecycle. The worker pool depends on AI CORE ONE, so shutdown drains/cancels the worker pool before shutting down the compute core. Startup validates that both constructed services are not already closed. `GET /system/lifecycle` exposes the sanitized lifecycle snapshot.

The lifecycle manager does not supervise arbitrary processes, restart crashed services, or make synchronous callbacks asynchronous. It coordinates the in-process service objects explicitly registered by the application.

## Backup Restore Automation X

`worldcore.backup_automation.BackupRestoreAutomation` composes the existing online SQLite backup manager into an explicit operational workflow:

1. Validate an existing regular source database and a non-symlink backup directory.
2. Create a unique UTC timestamped backup using SQLite's online backup API.
3. Verify the manifest, SHA-256, byte size, SQLite integrity and foreign-key constraints.
4. Only after the new backup verifies, rotate older backups according to the configured retention count.
5. Delete only old backups that still verify successfully; corrupted or unverifiable backups are preserved for manual investigation.
6. Restore only after verification, and only to a destination path that does not already exist. The original source database is never overwritten by this automation API.

Example:

```python
from worldcore.backup_automation import BackupRestoreAutomation

backup_service = BackupRestoreAutomation("backups/worldcore", retain=7)
created = backup_service.create_verified_backup("data/worldcore.db")
restored = backup_service.restore_to_new_file(
    created["backup_path"],
    "recovery/worldcore-recovered.db",
)
```

This API is callable by an operator or an external scheduler. It deliberately does not create a background scheduler or hidden recurring task. Scheduling, off-device replication, encryption, key management, and restore cutover remain deployment-level controls.

## Scope and limitations

- SQLite database backup does not include the separate LocalObjectStorage object directory, uploaded files, environment secrets, model files or external services. Those require coordinated backup policies of their own.
- Retention is serialized within one automation instance. Multiple independent processes writing to the same backup directory require an external single-writer lock.
- A restore should target a new path; application cutover and validation before switching production traffic remain operator-controlled.
- A checksum manifest stored beside the backup is not independent tamper protection. Copy or sign manifests in a separately controlled location for stronger assurance.
- These operations are not proof of disaster-recovery readiness until a full restore drill has been completed on the deployment's complete data set.

## Focused tests

- `tests/test_lifecycle.py`
- `tests/test_backup_automation.py`
- Additional ASGI lifecycle wiring test in `tests/test_service_readiness.py`

Tests were added but not executed in this GitHub-only session. No GitHub Actions were used.
