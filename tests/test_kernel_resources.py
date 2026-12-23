"""Resource manager quota and accounting tests."""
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


def test_resource_manager_enforces_aggregate_tenant_limits_across_modules():
    manager = ResourceManager(cpu_units=100, memory_mb=512)
    manager.set_tenant_limits("tenant.alpha", cpu_units=10, memory_mb=64)
    manager.set_tenant_limits("tenant.beta", cpu_units=10, memory_mb=64)
    manager.set_module_limits("plugin.one", cpu_units=10, memory_mb=64)
    manager.set_module_limits("plugin.two", cpu_units=10, memory_mb=64)

    first = manager.reserve(
        "plugin.one", cpu_units=7, memory_mb=32, tenant_id="tenant.alpha"
    )
    second = manager.reserve(
        "plugin.two", cpu_units=3, memory_mb=32, tenant_id="tenant.alpha"
    )
    with pytest.raises(ValueError, match="tenant CPU quota"):
        manager.reserve(
            "plugin.two", cpu_units=1, memory_mb=1, tenant_id="tenant.alpha"
        )
    other_tenant = manager.reserve(
        "plugin.one", cpu_units=10, memory_mb=64, tenant_id="tenant.beta"
    )

    assert manager.usage(tenant_id="tenant.alpha").cpu_units == 10
    assert manager.usage(tenant_id="tenant.beta").cpu_units == 10
    assert first.tenant_id == "tenant.alpha"
    assert second.tenant_id == "tenant.alpha"
    assert other_tenant.tenant_id == "tenant.beta"


def test_resource_manager_requires_explicit_tenant_limits_for_tenant_work():
    manager = ResourceManager()
    manager.set_module_limits("plugin.one", cpu_units=10, memory_mb=10)
    with pytest.raises(PermissionError, match="tenant has no explicit resource limits"):
        manager.reserve(
            "plugin.one", cpu_units=1, memory_mb=1, tenant_id="tenant.alpha"
        )


def test_resource_manager_cannot_lower_tenant_limits_below_usage():
    manager = ResourceManager()
    manager.set_tenant_limits("tenant.alpha", cpu_units=10, memory_mb=10)
    manager.set_module_limits("plugin.one", cpu_units=10, memory_mb=10)
    manager.reserve(
        "plugin.one", cpu_units=5, memory_mb=5, tenant_id="tenant.alpha"
    )
    with pytest.raises(ValueError, match="current reservations"):
        manager.set_tenant_limits("tenant.alpha", cpu_units=4, memory_mb=5)


def test_resource_snapshot_aggregates_tenant_usage_without_exposing_tenant_ids():
    manager = ResourceManager()
    manager.set_tenant_limits("tenant.private", cpu_units=10, memory_mb=10)
    manager.set_module_limits("plugin.one", cpu_units=10, memory_mb=10)
    manager.reserve(
        "plugin.one", cpu_units=2, memory_mb=3, tenant_id="tenant.private"
    )
    snapshot = manager.snapshot()
    assert snapshot["tenant_budgets"] == 1
    assert snapshot["tenant_reserved"] == {"cpu_units": 2, "memory_mb": 3}
    assert "tenant.private" not in repr(snapshot)
