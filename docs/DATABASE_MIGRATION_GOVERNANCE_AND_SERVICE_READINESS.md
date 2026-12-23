# Database Migration Governance X and Service Health & Readiness X

## Database Migration Governance X

`worldcore.migrations.SQLiteMigrationRunner` provides an opt-in migration mechanism for SQLite-backed modules.

- Migration IDs use a sortable numeric prefix and a lowercase identifier, for example `0001_create_records`.
- SQL is the only migration payload. No arbitrary Python callback or shell command is executed.
- Each migration is identified by SHA-256 over its exact UTF-8 SQL.
- The runner creates `worldcore_schema_migrations`, obtains a SQLite `BEGIN IMMEDIATE` write lock, applies pending statements and records their checksum and UTC timestamp in the same transaction.
- Re-running the same manifest is idempotent.
- Editing an applied migration raises `MigrationDriftError`.
- Omitting a migration already recorded in the database raises `MigrationError`; this prevents an incomplete manifest from silently appearing authoritative.
- Failed DDL/DML rolls back together with the version record.
- There is no automatic downgrade. Recovery is a separately reviewed forward migration or a verified backup restore.

Example:

```python
from worldcore.migrations import Migration, SQLiteMigrationRunner

runner = SQLiteMigrationRunner("data/worldcore.db")
manifest = [
    Migration("0001_create_records", """
        CREATE TABLE records (
            record_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL
        );
    """),
]
result = runner.apply(manifest)
```

Migration IDs are unique and sorted lexically, which is numeric order because the prefix is fixed-width within the accepted format. SQL is split using SQLite's complete-statement parser, preserving trigger bodies. Migrations should be small, deterministic, reviewed, and tested against both an empty database and the previous released schema.

**Adoption boundary:** this runner is not automatically invoked by existing stores. The repository currently contains store-specific initialization and legacy migration logic. Each store must be migrated deliberately with an explicit manifest and compatibility tests before its schema ownership is transferred. Do not run two schema authorities against the same tables.

## Service Health & Readiness X

Three system endpoints have distinct contracts:

| Endpoint | Meaning | Dependency checks |
|---|---|---|
| `GET /health` | Backward-compatible legacy health response | None |
| `GET /live` | HTTP process is alive | None |
| `GET /ready` | Process can accept local application traffic | SQLite + required initialized services |

`GET /ready` checks the configured SQLite database using a read-only connection, `PRAGMA quick_check(1)`, and `PRAGMA foreign_key_check`. It also confirms initialization of the authentication service, kernel, task store, object storage and AI orchestrator.

- Ready: HTTP 200 and `status=ready`.
- Not ready: HTTP 503 with a structured, sanitized report.
- Reports do not expose database paths, SQL, exception messages, tokens or secrets.
- The liveness route deliberately avoids dependency checks so a database outage does not cause a healthy process to be restarted in a loop.
- The legacy `/health` response is unchanged for existing callers.

For `:memory:`, the probe validates SQLite availability only; a new in-memory connection cannot inspect another component's private in-memory database.

## Verification

Focused tests:
- `tests/test_database_migrations_governance.py`
- `tests/test_service_readiness.py`

Tests are committed as test code but were not executed in this GitHub-only session. Run locally with:

```bash
pytest -q tests/test_database_migrations_governance.py tests/test_service_readiness.py
```

No GitHub Actions are required or configured by this change. The change is confined to the integration branch; `main` is unchanged.

## Operational limitations

Migration backup, restore, release sequencing and multi-process deployment orchestration remain deployment responsibilities. The runner does not infer schema compatibility or generate downgrade scripts. Readiness is a local dependency gate, not a complete synthetic transaction and not proof of external AI provider availability, network reachability, filesystem durability, fresh backups, distributed coordination or OS sandbox enforcement.
