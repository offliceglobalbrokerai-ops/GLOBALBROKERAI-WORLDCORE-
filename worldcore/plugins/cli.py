"""Command-line entry point for local plugin package management."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from worldcore.plugins.manager import PluginManager


def main() -> int:
    parser = argparse.ArgumentParser(prog="worldcore-plugins")
    parser.add_argument("--root", type=Path, default=Path.home() / ".worldcore" / "plugins")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    install = commands.add_parser("install")
    install.add_argument("package", type=Path)
    install.add_argument("--sha256")
    remove = commands.add_parser("uninstall")
    remove.add_argument("plugin_id")
    health = commands.add_parser("health")
    health.add_argument("plugin_id")
    args = parser.parse_args()
    manager = PluginManager(args.root)
    if args.command == "list":
        result = manager.list_installed()
    elif args.command == "install":
        result = manager.install(args.package, expected_sha256=args.sha256)
    elif args.command == "uninstall":
        result = {"removed": manager.uninstall(args.plugin_id)}
    else:
        result = manager.health(args.plugin_id)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
