"""Additive, checksummed SQLite schema migrations shared by WORLDCORE stores."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Callable

Migration = tuple[int, str, str, Callable[[sqlite3.Connection], bool]]


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def _ensure_columns(
    connection: sqlite3.Connection, table: str, columns: tuple[tuple[str, str], ...]
) -> bool:
    if not _table_exists(connection, table):
        return False
    existing = {
        row[1] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }
    for name, declaration in columns:
        if name not in existing:
            connection.execute(
                f"ALTER TABLE {table} ADD COLUMN {name} {declaration}"
            )
    return True


def _task_owner_scope(connection: sqlite3.Connection) -> bool:
    return _ensure_columns(
        connection,
        "tasks",
        (
            ("result", "TEXT"),
            ("error", "TEXT"),
            ("updated_at", "TEXT"),
            ("tenant_id", "TEXT"),
            ("owner_id", "TEXT"),
        ),
    )


def _session_mfa_state(connection: sqlite3.Connection) -> bool:
    return _ensure_columns(
        connection, "auth_sessions", (("mfa_verified", "INTEGER NOT NULL DEFAULT 0"),)
    )


def _account_preferences(connection: sqlite3.Connection) -> bool:
    if not _table_exists(connection, "users"):
        return False
    connection.execute("""
        CREATE TABLE IF NOT EXISTS account_preferences (
            user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
            language TEXT NOT NULL DEFAULT 'en',
            country_code TEXT,
            currency_code TEXT,
            time_zone TEXT NOT NULL DEFAULT 'UTC',
            customer_type TEXT NOT NULL DEFAULT 'consumer',
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )
    """)
    return True


def _personal_integration_consent(connection: sqlite3.Connection) -> bool:
    if not _table_exists(connection, "users"):
        return False
    connection.execute("""
        CREATE TABLE IF NOT EXISTS personal_integration_grants (
            user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            provider_id TEXT NOT NULL,
            scopes_json TEXT NOT NULL,
            consented_at INTEGER NOT NULL,
            revoked_at INTEGER,
            PRIMARY KEY(user_id,provider_id)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS personal_action_confirmations (
            confirmation_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            provider_id TEXT NOT NULL,
            command_text TEXT NOT NULL,
            command_hash TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            consumed_at INTEGER
        )
    """)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_personal_confirmations_user "
        "ON personal_action_confirmations(user_id,expires_at)"
    )
    return True


def _task_worker_leases(connection: sqlite3.Connection) -> bool:
    return _ensure_columns(
        connection,
        "tasks",
        (
            ("lease_token", "TEXT"),
            ("lease_expires_at", "INTEGER"),
            ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
        ),
    )


def _task_priority_queue(connection: sqlite3.Connection) -> bool:
    if not _ensure_columns(connection, "tasks", (("priority", "INTEGER NOT NULL DEFAULT 0"),)):
        return False
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_queue_priority "
        "ON tasks(status, priority DESC, created_at, task_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_expired_lease "
        "ON tasks(status, lease_expires_at, attempt_count)"
    )
    return True


def _task_fair_scheduler(connection: sqlite3.Connection) -> bool:
    if not _table_exists(connection, "tasks"):
        return False
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_scope_status "
        "ON tasks(tenant_id, owner_id, status, lease_expires_at)"
    )
    connection.execute("""
        CREATE TABLE IF NOT EXISTS task_scheduler_state (
            singleton_id INTEGER PRIMARY KEY CHECK(singleton_id = 1),
            last_scope_key TEXT
        )
    """)
    connection.execute(
        "INSERT OR IGNORE INTO task_scheduler_state(singleton_id, last_scope_key) "
        "VALUES (1, NULL)"
    )
    return True


def _task_scope_active_index(connection: sqlite3.Connection) -> bool:
    if not _table_exists(connection, "tasks"):
        return False
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_tasks_scope_active
        ON tasks(
            CASE
                WHEN tenant_id IS NOT NULL THEN 'tenant:' || tenant_id
                WHEN owner_id IS NOT NULL THEN 'owner:' || owner_id
                ELSE 'global'
            END,
            status,
            lease_expires_at
        )
    """)
    return True


def _task_reliability_state(connection: sqlite3.Connection) -> bool:
    if not _ensure_columns(
        connection,
        "tasks",
        (
            ("next_attempt_at", "INTEGER"),
            ("cancel_requested_at", "INTEGER"),
            ("heartbeat_at", "INTEGER"),
        ),
    ):
        return False
    connection.execute("""
        CREATE TABLE IF NOT EXISTS task_dead_letters (
            task_id TEXT PRIMARY KEY,
            scope_key TEXT NOT NULL,
            attempt_count INTEGER NOT NULL,
            error_code TEXT NOT NULL,
            failed_at INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT
                (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )
    """)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_due_retries "
        "ON tasks(status,next_attempt_at,priority DESC,created_at)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_cancel_requests "
        "ON tasks(status,cancel_requested_at)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_task_dead_letters_scope_failed "
        "ON task_dead_letters(scope_key,failed_at DESC,task_id)"
    )
    return True


_MIGRATIONS: tuple[Migration, ...] = (
    (
        1,
        "task_owner_and_tenant_scope",
        "tasks:result,error,updated_at,tenant_id,owner_id",
        _task_owner_scope,
    ),
    (
        2,
        "authenticated_session_mfa_state",
        "auth_sessions:mfa_verified",
        _session_mfa_state,
    ),
    (
        3,
        "per_account_locale_and_market_preferences",
        "account_preferences:user_id,language,country_code,currency_code,time_zone,customer_type",
        _account_preferences,
    ),
    (
        4,
        "personal_integration_consent_and_action_confirmations",
        "personal_integration_grants+personal_action_confirmations",
        _personal_integration_consent,
    ),
    (
        5,
        "durable_task_worker_leases",
        "tasks:lease_token,lease_expires_at,attempt_count",
        _task_worker_leases,
    ),
    (
        6,
        "bounded_priority_task_queue",
        "tasks:priority;indexes:status-priority-created,expired-lease-attempts",
        _task_priority_queue,
    ),
    (
        7,
        "fair_scope_aware_task_scheduler",
        "task_scheduler_state:singleton,last_scope_key;index:tenant-owner-status-lease",
        _task_fair_scheduler,
    ),
    (
        8,
        "indexed_scope_capacity_checks",
        "expression-index:scope-key,status,lease-expiry",
        _task_scope_active_index,
    ),
    (
        9,
        "task_retry_cancellation_and_dead_letters",
        "tasks:retry_due,cancel_request,heartbeat;dead-letter-metadata;"
        "scope-failure-retry-cancel-indexes",
        _task_reliability_state,
    ),
)


def run_migrations(database_path: str | Path) -> list[int]:
    """Apply pending additive migrations atomically; safe to call on every startup."""
    path = str(database_path)
    if path != ":memory:":
        Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    applied: list[int] = []
    connection = sqlite3.connect(path, timeout=15, isolation_level=None)
    try:
        connection.execute("PRAGMA busy_timeout=15000")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS worldcore_schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT
                    (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )
        """)
        for version, name, definition, operation in _MIGRATIONS:
            checksum = hashlib.sha256(definition.encode("utf-8")).hexdigest()
            connection.execute("BEGIN EXCLUSIVE")
            existing = connection.execute(
                "SELECT name,checksum FROM worldcore_schema_migrations WHERE version=?",
                (version,),
            ).fetchone()
            if existing is not None:
                if existing[0] != name or existing[1] != checksum:
                    connection.rollback()
                    raise RuntimeError(
                        f"Applied schema migration {version} does not match this build"
                    )
                connection.commit()
                continue
            if not operation(connection):
                connection.commit()
                continue
            connection.execute(
                "INSERT INTO worldcore_schema_migrations(version,name,checksum) "
                "VALUES(?,?,?)",
                (version, name, checksum),
            )
            connection.commit()
            applied.append(version)
    except Exception:
        if connection.in_transaction:
            connection.rollback()
        raise
    finally:
        connection.close()
    return applied
