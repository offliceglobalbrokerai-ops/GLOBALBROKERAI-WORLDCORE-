"""Command-line operations for the local WORLDCORE kernel.

The CLI manages kernel metadata and diagnostics only. It never imports or
executes registered module code.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Sequence

from worldcore.kernel import Kernel


def _database_default() -> str:
    return os.environ.get("WORLDCORE_DATABASE_PATH", "data/worldcore.db")


def _emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2))


def _module_payload(kernel: Kernel) -> list[dict[str, object]]:
    return [
        {
            "module_id": module.module_id,
            "version": module.version,
            "state": module.state.value,
            "dependencies": list(module.dependencies),
            "dependency_constraints": dict(module.dependency_constraints),
            "capabilities": kernel.list_capabilities(module.module_id).get(
                module.module_id, []
            ),
        }
        for module in kernel.list_modules()
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="worldcore-kernel",
        description="Initialize and inspect the local-first WORLDCORE kernel.",
    )
    parser.add_argument(
        "--database",
        default=_database_default(),
        help="SQLite database path (default: WORLDCORE_DATABASE_PATH or data/worldcore.db)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init", help="initialize the kernel database")
    subparsers.add_parser("status", help="show kernel health and execution readiness")
    subparsers.add_parser("modules", help="list registered module metadata")
    audit_parser = subparsers.add_parser("audit", help="inspect the tamper-evident audit journal")
    audit_subparsers = audit_parser.add_subparsers(dest="audit_command", required=True)
    audit_subparsers.add_parser("verify", help="verify the complete audit hash chain")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    database = args.database
    database_exists = database == ":memory:" or Path(database).expanduser().is_file()
    if args.command != "init" and not database_exists:
        _emit({
            "ok": False,
            "error": "kernel_not_initialized",
            "database": database,
            "hint": "Run: worldcore-kernel init",
        })
        return 2

    try:
        kernel = Kernel(database)
        if args.command == "init":
            report = kernel.health.report()
            _emit({
                "ok": bool(report["ok"]),
                "initialized": True,
                "database": database,
                "health": report,
            })
            return 0 if report["ok"] else 2
        if args.command == "status":
            report = kernel.health.report()
            _emit({
                "ok": bool(report["ok"]),
                "database": database,
                "health": report,
            })
            return 0 if report["ok"] else 2
        if args.command == "modules":
            modules = _module_payload(kernel)
            _emit({"ok": True, "database": database, "count": len(modules), "modules": modules})
            return 0
        if args.command == "audit" and args.audit_command == "verify":
            report = kernel.audit_integrity()
            _emit({"ok": bool(report["ok"]), "database": database, "audit": report})
            return 0 if report["ok"] else 3
    except (OSError, RuntimeError, ValueError) as exc:
        _emit({
            "ok": False,
            "error": type(exc).__name__,
            "message": str(exc),
            "database": database,
        })
        return 3
    return 2


if __name__ == "__main__":
    sys.exit(main())
