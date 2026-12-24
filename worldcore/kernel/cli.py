"""Standalone command-line control surface for the local WORLDCORE kernel."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Sequence

from worldcore.kernel.runtime import Kernel
from worldcore.kernel.store import KernelStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="worldcore-kernel",
        description="Operate a local, persistent WORLDCORE kernel instance.",
    )
    parser.add_argument("--database", default="data/worldcore-kernel.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("install", help="create a private, verified kernel installation")
    commands.add_parser("init", help="initialize the kernel database")
    commands.add_parser("status", help="show kernel health and storage integrity")
    commands.add_parser("doctor", help="run a complete read-only installation diagnostic")
    commands.add_parser(
        "upgrade", help="apply pending schema migration and verify the upgraded database"
    )
    commands.add_parser("modules", help="list registered kernel modules")
    register = commands.add_parser("register", help="register a declarative module")
    register.add_argument("module_id")
    register.add_argument("version")
    register.add_argument("--depends", action="append", default=[])
    enable = commands.add_parser("enable", help="enable a registered module")
    enable.add_argument("module_id")
    disable = commands.add_parser("disable", help="disable an enabled module")
    disable.add_argument("module_id")
    unregister = commands.add_parser("unregister", help="remove a registered module")
    unregister.add_argument("module_id")
    capability_commands = (
        ("grant", "grant a module capability"),
        ("revoke", "revoke a module capability"),
    )
    for action, help_text in capability_commands:
        capability = commands.add_parser(action, help=help_text)
        capability.add_argument("module_id")
        capability.add_argument("capability")
    commands.add_parser("audit", help="verify the append-only audit chain")
    backup = commands.add_parser("backup", help="create and verify a new database backup")
    backup.add_argument("destination", type=Path)
    restore = commands.add_parser("restore", help="restore a verified backup to a new database")
    restore.add_argument("source", type=Path)
    restore.add_argument("--destination", required=True, type=Path)
    return parser


def _emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    database = Path(args.database).expanduser()
    try:
        if args.command == "install":
            parent = database.parent
            if database.is_symlink():
                raise ValueError("installation database must not be a symbolic link")
            cursor = parent
            while True:
                if cursor.is_symlink():
                    raise ValueError("installation path must not contain symbolic links")
                if cursor.parent == cursor:
                    break
                cursor = cursor.parent
            if database.exists():
                raise FileExistsError(f"database already exists: {database}")
            if not cursor.is_dir():
                raise NotADirectoryError(f"installation ancestor is not a directory: {cursor}")
            missing_directories = []
            cursor = parent
            while not cursor.exists():
                missing_directories.append(cursor)
                cursor = cursor.parent
            for directory in reversed(missing_directories):
                directory.mkdir(mode=0o700)
                if sys.platform != "win32":
                    directory.chmod(0o700)
            if sys.platform != "win32" and parent.stat().st_mode & 0o077:
                raise PermissionError("installation directory permissions are too broad")
            # Reserve the database path exclusively and apply its private
            # mode before SQLite opens it or writes any page/journal data.
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
            flags |= getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(database, flags, 0o600)
            try:
                if sys.platform != "win32":
                    os.fchmod(descriptor, 0o600)
            finally:
                os.close(descriptor)
            with KernelStore(database) as store:
                report = store.integrity_check()
            _emit({
                "installed": bool(report["ok"]),
                "database": str(database),
                "directory_mode": "0700" if sys.platform != "win32" else "platform-default",
                "database_mode": "0600" if sys.platform != "win32" else "platform-default",
                **report,
            })
            return 0 if report["ok"] else 1
        if args.command == "restore":
            result = KernelStore.restore_from_backup(args.source, args.destination)
            _emit({"restored": True, "destination": str(args.destination), **result})
            return 0
        with Kernel(database) as kernel:
            if args.command == "init":
                result = kernel.store.integrity_check()
                _emit({"initialized": True, "database": str(database), **result})
                return 0 if result["ok"] else 1
            if args.command == "status":
                report = kernel.health.report()
                _emit({"database": str(database), **report})
                return 0 if report["ok"] else 1
            if args.command == "upgrade":
                database_integrity = kernel.store.integrity_check()
                audit_integrity = kernel.audit_integrity()
                ok = (
                    database_integrity.get("ok") is True
                    and audit_integrity.get("ok") is True
                )
                _emit({
                    "upgraded": ok,
                    "database": str(database),
                    "schema_version": database_integrity.get("schema_version"),
                    "migration_backup": database_integrity.get("last_migration_backup"),
                    "database_integrity": database_integrity,
                    "audit_integrity": audit_integrity,
                })
                return 0 if ok else 1
            if args.command == "doctor":
                health = kernel.health.report()
                database_integrity = kernel.store.integrity_check()
                audit_integrity = kernel.audit_integrity()
                ok = (
                    health.get("ok") is True
                    and database_integrity.get("ok") is True
                    and audit_integrity.get("ok") is True
                )
                _emit({
                    "ok": ok,
                    "database": str(database),
                    "health": health,
                    "database_integrity": database_integrity,
                    "audit_integrity": audit_integrity,
                })
                return 0 if ok else 1
            if args.command == "modules":
                _emit([asdict(module) for module in kernel.list_modules()])
                return 0
            if args.command == "register":
                module = kernel.register_module(args.module_id, args.version, tuple(args.depends))
                _emit(asdict(module))
                return 0
            if args.command == "enable":
                _emit(asdict(kernel.enable_module(args.module_id)))
                return 0
            if args.command == "disable":
                _emit(asdict(kernel.disable_module(args.module_id)))
                return 0
            if args.command == "unregister":
                _emit(asdict(kernel.unregister_module(args.module_id)))
                return 0
            if args.command == "grant":
                _emit({"changed": kernel.grant_capability(args.module_id, args.capability)})
                return 0
            if args.command == "revoke":
                _emit({"changed": kernel.revoke_capability(args.module_id, args.capability)})
                return 0
            if args.command == "audit":
                report = kernel.audit_integrity()
                _emit(report)
                return 0 if report["ok"] else 1
            if args.command == "backup":
                report = kernel.store.backup_to(args.destination)
                _emit(report)
                return 0 if report["ok"] else 1
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f"worldcore-kernel: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
