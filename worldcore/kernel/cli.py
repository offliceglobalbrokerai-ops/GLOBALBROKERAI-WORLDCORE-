"""Standalone command-line control surface for the local WORLDCORE kernel."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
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
    commands.add_parser("init", help="initialize the kernel database")
    commands.add_parser("status", help="show kernel health and storage integrity")
    commands.add_parser("modules", help="list registered kernel modules")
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
            if args.command == "modules":
                _emit([asdict(module) for module in kernel.list_modules()])
                return 0
            if args.command == "audit":
                report = kernel.audit_integrity()
                _emit(report)
                return 0 if report["ok"] else 1
            if args.command == "backup":
                report = kernel.store.backup_to(args.destination)
                _emit(report)
                return 0 if report["ok"] else 1
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        print(f"worldcore-kernel: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
