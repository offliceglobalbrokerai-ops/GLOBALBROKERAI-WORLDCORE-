"""Read-only integrity checks for local SQLite databases."""
from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class DatabaseIntegrityReport:
    database: str
    integrity_messages: tuple[str, ...]
    foreign_key_violations: tuple[tuple[object, ...], ...]
    checked: bool

    @property
    def healthy(self) -> bool:
        return (
            self.checked
            and self.integrity_messages == ("ok",)
            and not self.foreign_key_violations
        )

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["healthy"] = self.healthy
        return result


def inspect_database(database_path: str | Path, *, timeout: float = 10.0) -> DatabaseIntegrityReport:
    """Run SQLite integrity_check and foreign_key_check without modifying data."""
    path = Path(database_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {path}")
    if path.is_symlink():
        raise ValueError("Database path must not be a symbolic link")
    connection = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True, timeout=timeout)
    try:
        integrity = tuple(str(row[0]) for row in connection.execute("PRAGMA integrity_check"))
        foreign_keys = tuple(
            tuple(row) for row in connection.execute("PRAGMA foreign_key_check")
        )
    finally:
        connection.close()
    return DatabaseIntegrityReport(
        database=str(path.resolve()),
        integrity_messages=integrity,
        foreign_key_violations=foreign_keys,
        checked=True,
    )
