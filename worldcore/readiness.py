"""Dependency-free liveness and SQLite readiness probes."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable


def sqlite_readiness(database_path: str | Path, *, timeout: float = 2.0) -> dict[str, object]:
    """Check that the configured SQLite database can be opened and passes checks.

    The in-memory mode validates SQLite availability only because a new connection
    cannot inspect another component's private in-memory connection.
    """
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    raw_path = str(database_path)
    connection: sqlite3.Connection | None = None
    try:
        if raw_path == ":memory:":
            connection = sqlite3.connect(":memory:", timeout=timeout)
        else:
            path = Path(raw_path).expanduser()
            if path.is_symlink() or not path.is_file():
                return {"ok": False, "component": "sqlite", "reason": "database_unavailable"}
            connection = sqlite3.connect(
                f"file:{path.resolve()}?mode=ro", uri=True, timeout=timeout
            )
        quick = tuple(str(row[0]) for row in connection.execute("PRAGMA quick_check(1)"))
        foreign_keys = tuple(connection.execute("PRAGMA foreign_key_check"))
        ok = quick == ("ok",) and not foreign_keys
        return {
            "ok": ok,
            "component": "sqlite",
            "integrity": "ok" if quick == ("ok",) else "failed",
            "foreign_key_violations": len(foreign_keys),
        }
    except (OSError, sqlite3.Error):
        return {"ok": False, "component": "sqlite", "reason": "database_check_failed"}
    finally:
        if connection is not None:
            connection.close()


def readiness_report(
    database_path: str | Path,
    *,
    required_components: Iterable[str] = (),
    available_components: Iterable[str] = (),
) -> dict[str, object]:
    """Return a sanitized readiness report; never disclose paths or exception text."""
    required = sorted(set(required_components))
    available = set(available_components)
    missing = sorted(set(required) - available)
    checks: dict[str, dict[str, object]] = {
        "sqlite": sqlite_readiness(database_path),
        "application_components": {
            "ok": not missing,
            "required": required,
            "missing": missing,
        },
    }
    ok = all(bool(check["ok"]) for check in checks.values())
    return {"status": "ready" if ok else "not_ready", "ok": ok, "checks": checks}
