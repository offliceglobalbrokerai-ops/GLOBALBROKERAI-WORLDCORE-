#!/usr/bin/env python3
"""Create the first local Kernel operator and a private environment allowlist.

This is an installation-time local command, not an HTTP endpoint. Passwords are
read without echo and are never written to the environment file or logs.
"""
from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import sys

from worldcore.auth.service import AuthService


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap a local WORLDCORE Kernel operator")
    parser.add_argument(
        "--database",
        default=os.environ.get("WORLDCORE_DATABASE_PATH", "data/worldcore.db"),
        help="WORLDCORE SQLite database path",
    )
    parser.add_argument(
        "--env-file",
        default="data/kernel-admin.env",
        help="Private shell environment file written with mode 0600",
    )
    args = parser.parse_args()

    env_file = Path(args.env_file).expanduser().resolve()
    if os.environ.get("WORLDCORE_KERNEL_ADMINS", "").strip():
        print(
            "WORLDCORE_KERNEL_ADMINS is already set in this process; refusing to replace it.",
            file=sys.stderr,
        )
        return 2
    if env_file.exists():
        print(f"Refusing to overwrite existing operator file: {env_file}", file=sys.stderr)
        return 2

    email = input("Operator e-mail: ").strip()
    display_name = input("Operator display name: ").strip()
    password = getpass.getpass("Password (minimum 12 characters): ")
    confirmation = getpass.getpass("Repeat password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    if len(password) < 12:
        print("Password must contain at least 12 characters.", file=sys.stderr)
        return 2

    try:
        user = AuthService(str(Path(args.database).expanduser())).register(
            email=email,
            display_name=display_name,
            password=password,
        )
    except (ValueError, OSError) as exc:
        print(f"Account creation failed: {exc}", file=sys.stderr)
        return 1

    user_id = str(user["user_id"])
    env_file.parent.mkdir(parents=True, exist_ok=True)
    payload = f"WORLDCORE_KERNEL_ADMINS='{user_id}'\n"
    try:
        descriptor = os.open(
            env_file,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(env_file, 0o600)
    except OSError as exc:
        print(
            f"Account {user_id} was created, but the operator file could not be written: {exc}",
            file=sys.stderr,
        )
        print(f"Set WORLDCORE_KERNEL_ADMINS='{user_id}' in a protected service environment.", file=sys.stderr)
        return 1

    print("Initial Kernel operator created.")
    print(f"Operator ID: {user_id}")
    print(f"Private allowlist: {env_file}")
    print("Restart WORLDCORE after provisioning so the allowlist is loaded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
