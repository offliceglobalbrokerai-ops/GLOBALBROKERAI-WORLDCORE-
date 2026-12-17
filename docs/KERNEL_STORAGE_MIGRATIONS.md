# Kernel Storage Schema Versioning

## Current baseline

`KernelStore` uses SQLite for local kernel metadata. The store now creates a
`kernel_schema_migrations` ledger and records schema version **1**. Initialization
runs under a SQLite `BEGIN IMMEDIATE` transaction so a failed initialization
rolls back its DDL and migration record.

Existing unversioned WORLDCORE databases are adopted as baseline version 1.
Their module metadata is preserved. A database carrying a schema version newer
than the running code supports is rejected before the remaining tables are
modified.

## Scope and limits

Version 1 is a baseline marker, not a claim that a complete multi-release
migration framework already exists. Future schema changes must:

1. increment `KernelStore.SCHEMA_VERSION`;
2. add an explicit, ordered migration from the preceding version;
3. apply each migration and its ledger entry in the same transaction;
4. preserve existing rows and define a rollback/recovery strategy;
5. add tests for fresh databases, each supported prior version, interrupted
   migrations, and unsupported future versions.

Do not edit production database tables manually as a substitute for migrations.
Back up persistent databases before applying future structural changes.

## Storage boundary

The store persists module metadata, grants, audit events, plugin manifests,
and schema migration metadata. It does not persist executable plugin code.
SQLite is the local-development backend; PostgreSQL production support requires
a separate adapter and migration strategy.
