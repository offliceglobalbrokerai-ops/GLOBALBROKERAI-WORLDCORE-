"""Local one-time Kernel operator bootstrap tests."""

import os
import runpy
import stat
import sys

import pytest

from worldcore.auth.service import AuthService


def test_bootstrap_creates_operator_and_private_allowlist(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_ADMINS", raising=False)
    database = tmp_path / "worldcore.sqlite3"
    env_file = tmp_path / "data" / "kernel-admin.env"
    answers = iter(["owner@example.test", "Local Owner"])
    passwords = iter(["correct-horse-battery-staple", "correct-horse-battery-staple"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    monkeypatch.setattr("getpass.getpass", lambda _prompt: next(passwords))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "bootstrap_kernel_admin.py",
            "--database",
            str(database),
            "--env-file",
            str(env_file),
        ],
    )

    with pytest.raises(SystemExit) as result:
        runpy.run_path("scripts/bootstrap_kernel_admin.py", run_name="__main__")
    assert result.value.code == 0

    user = AuthService(str(database)).store.get_user_by_email("owner@example.test")
    assert user is not None
    assert f"WORLDCORE_KERNEL_ADMINS='{user['user_id']}'" == env_file.read_text().strip()
    assert stat.S_IMODE(os.stat(env_file).st_mode) == 0o600


def test_bootstrap_refuses_to_overwrite_existing_allowlist(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_ADMINS", raising=False)
    env_file = tmp_path / "kernel-admin.env"
    env_file.write_text("WORLDCORE_KERNEL_ADMINS='existing-user'\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["bootstrap_kernel_admin.py", "--env-file", str(env_file)])
    with pytest.raises(SystemExit) as result:
        runpy.run_path("scripts/bootstrap_kernel_admin.py", run_name="__main__")
    assert result.value.code == 2
    assert env_file.read_text(encoding="utf-8") == "WORLDCORE_KERNEL_ADMINS='existing-user'\n"
