"""Lifecycle contract tests for the public Kernel façade."""

import pytest

from worldcore.kernel import Kernel


def test_kernel_close_is_idempotent_and_rejects_public_operations(tmp_path):
    kernel = Kernel(tmp_path / "kernel-close.sqlite3")

    assert kernel.is_closed is False
    kernel.close()
    kernel.close()

    assert kernel.is_closed is True
    with pytest.raises(RuntimeError, match="kernel instance is closed"):
        kernel.list_modules()
    with pytest.raises(RuntimeError, match="kernel instance is closed"):
        kernel.record_event("test.after_close", {})


def test_kernel_context_manager_closes_instance(tmp_path):
    database = tmp_path / "kernel-context.sqlite3"

    with Kernel(database) as kernel:
        assert kernel.is_closed is False
        kernel.record_event("test.inside_context", {"ok": True})

    assert kernel.is_closed is True
    with pytest.raises(RuntimeError, match="kernel instance is closed"):
        kernel.list_events()


def test_closed_kernel_cannot_be_reentered(tmp_path):
    kernel = Kernel(tmp_path / "kernel-reenter.sqlite3")
    kernel.close()

    with pytest.raises(RuntimeError, match="kernel instance is closed"):
        kernel.__enter__()
