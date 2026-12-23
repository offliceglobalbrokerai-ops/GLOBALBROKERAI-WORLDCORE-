"""Resource manager tenant-scoped quota and accounting tests."""
import pytest

from worldcore.kernel.resources import ResourceManager


def test_resource_reservations_are_accounted_and_released():
    manager = ResourceManager(cpu_units=100, memory_mb=512)
    manager.set_module_limits("alpha", cpu_units=60, memory_mb=256)
    reservation = manager.reserve("alpha", cpu_units=20, memory_mb=64)
    assert manager.usage("alpha").cpu_units == 20
    assert manager.usage("alpha").memory_mb == 64
    assert manager.release(reservation.reservation_id)
    assert not manager.release(reservation.reservation_id)
    assert manager.usage("alpha").cpu_units == 0


def test_resource_manager_requires_explicit_module_limits():
    manager = ResourceManager()
    with pytest.raises(PermissionError, match="explicit resource limits"):
        manager.reserve("alpha", cpu_units=1, memory_mb=1)


def test_ensure_module_limits_adds_defaults_without_overwriting_operator_policy():
    manager = ResourceManager(cpu_units=100, memory_mb=512)
    defaults = manager.ensure_module_limits(
        "plugin.runtime", tenant_id="tenant-a", cpu_units=2, memory_mb=128,
    )
    assert defaults.cpu_units == 2
    assert defaults.memory_mb == 128
    manager.set_module_limits(
        "plugin.runtime", tenant_id="tenant-a", cpu_units=1, memory_mb=64,
    )
    existing = manager.ensure_module_limits(
        "plugin.runtime", tenant_id="tenant-a", cpu_units=2, memory_mb=128,
    )
    assert existing.cpu_units == 1
    assert existing.memory_mb == 64


def test_ensure_module_limits_is_scoped_and_validates_defaults():
    manager = ResourceManager(cpu_units=10, memory_mb=64)
    manager.ensure_module_limits(
        "plugin.runtime", tenant_id="tenant-a", cpu_units=2, memory_mb=32,
    )
    with pytest.raises(PermissionError, match="tenant/module"):
        manager.reserve(
            "plugin.runtime", tenant_id="tenant-b", cpu_units=1, memory_mb=1,
        )
    with pytest.raises(ValueError, match="global capacity"):
        manager.ensure_module_limits(
            "plugin.runtime", tenant_id="tenant-c", cpu_units=11, memory_mb=32,
        )


def test_resource_manager_enforces_module_and_global_quotas():
    manager = ResourceManager(cpu_units=100, memory_mb=100)
    manager.set_module_limits("alpha", cpu_units=30, memory_mb=40)
    manager.set_module_limits("beta", cpu_units=80, memory_mb=80)
    manager.reserve("alpha", cpu_units=30, memory_mb=40)
    with pytest.raises(ValueError, match="module CPU quota"):
        manager.reserve("alpha", cpu_units=1, memory_mb=1)
    manager.reserve("beta", cpu_units=70, memory_mb=60)
    with pytest.raises(ValueError, match="global CPU capacity"):
        manager.reserve("beta", cpu_units=1, memory_mb=1)


def test_resource_limits_cannot_be_reduced_below_current_usage():
    manager = ResourceManager()
    manager.set_module_limits("alpha", cpu_units=10, memory_mb=20)
    manager.reserve("alpha", cpu_units=5, memory_mb=10)
    with pytest.raises(ValueError, match="current reservations"):
        manager.set_module_limits("alpha", cpu_units=4, memory_mb=10)


@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_resource_amounts_must_be_positive_integers(value):
    manager = ResourceManager()
    with pytest.raises(ValueError):
        manager.set_module_limits("alpha", cpu_units=value, memory_mb=10)


def test_resource_snapshot_discloses_accounting_boundary():
    snapshot = ResourceManager().snapshot()
    assert snapshot["accounting_only"] is True
    assert snapshot["enforced_by_os"] is False


def test_resource_quotas_are_scoped_by_tenant_and_module():
    manager = ResourceManager(cpu_units=100, memory_mb=100)
    manager.set_module_limits("alpha", tenant_id="tenant-a", cpu_units=10, memory_mb=20)
    manager.set_module_limits("alpha", tenant_id="tenant-b", cpu_units=10, memory_mb=20)
    a = manager.reserve("alpha", tenant_id="tenant-a", cpu_units=10, memory_mb=20)
    b = manager.reserve("alpha", tenant_id="tenant-b", cpu_units=10, memory_mb=20)
    assert manager.usage("alpha", tenant_id="tenant-a") == type(manager.usage())(10, 20)
    assert manager.usage("alpha", tenant_id="tenant-b") == type(manager.usage())(10, 20)
    assert manager.usage("alpha").cpu_units == 20
    manager.release(a.reservation_id)
    manager.release(b.reservation_id)


def test_one_tenant_cannot_use_another_tenants_module_quota():
    manager = ResourceManager()
    manager.set_module_limits("alpha", tenant_id="tenant-a", cpu_units=10, memory_mb=20)
    with pytest.raises(PermissionError, match="tenant/module"):
        manager.reserve("alpha", tenant_id="tenant-b", cpu_units=1, memory_mb=1)
