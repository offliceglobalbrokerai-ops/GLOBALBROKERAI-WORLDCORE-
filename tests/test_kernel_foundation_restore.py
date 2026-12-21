"""Kernel startup restoration tests for persisted dependency graphs."""

import pytest

from worldcore.kernel.runtime import Kernel
from worldcore.kernel.store import KernelStore


def test_kernel_restores_modules_in_dependency_order(tmp_path):
    database = tmp_path / "kernel.sqlite3"
    store = KernelStore(database)

    # Alphabetical persistence order puts the dependent before its dependency.
    store.save_module("a.dependent", "1.0.0", "enabled", ("z.base",))
    store.save_module("z.base", "1.0.0", "enabled", ())

    kernel = Kernel(database)

    modules = {item.module_id: item for item in kernel.list_modules()}
    assert modules["z.base"].state.value == "enabled"
    assert modules["a.dependent"].state.value == "enabled"
    assert modules["a.dependent"].dependencies == ("z.base",)


def test_kernel_reports_missing_persisted_dependency(tmp_path):
    database = tmp_path / "kernel.sqlite3"
    store = KernelStore(database)
    store.save_module("a.module", "1.0.0", "registered", ("missing.module",))

    with pytest.raises(RuntimeError, match="unknown dependencies"):
        Kernel(database)


def test_kernel_reports_persisted_dependency_cycle(tmp_path):
    database = tmp_path / "kernel.sqlite3"
    store = KernelStore(database)
    store.save_module("a.module", "1.0.0", "registered", ("b.module",))
    store.save_module("b.module", "1.0.0", "registered", ("a.module",))

    with pytest.raises(RuntimeError, match="dependency.*cycle"):
        Kernel(database)
