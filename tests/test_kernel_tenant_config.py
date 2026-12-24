"""Tenant configuration isolation, validation and audit tests."""
import pytest

from worldcore.kernel import Kernel, KernelTenantConfigManager


def test_tenant_config_is_isolated_between_tenants(tmp_path):
    kernel = Kernel(tmp_path / "tenant-config.sqlite3")
    kernel.set_tenant_config("tenant-a", "ui.language", "cs")
    kernel.set_tenant_config("tenant-b", "ui.language", "en")

    assert kernel.get_tenant_config("tenant-a", "ui.language")["value"] == "cs"
    assert kernel.get_tenant_config("tenant-b", "ui.language")["value"] == "en"
    assert [item["key"] for item in kernel.list_tenant_config("tenant-a")] == [
        "ui.language"
    ]


def test_tenant_config_update_is_persisted_and_restored(tmp_path):
    database = tmp_path / "tenant-config-restart.sqlite3"
    first = Kernel(database)
    first.set_tenant_config("tenant-a", "limits.max_jobs", 12)

    second = Kernel(database)

    assert second.get_tenant_config("tenant-a", "limits.max_jobs")["value"] == 12


def test_tenant_config_writes_and_deletes_are_audited_without_values(tmp_path):
    kernel = Kernel(tmp_path / "tenant-config-audit.sqlite3")
    kernel.set_tenant_config(
        "tenant-a", "ui.theme", "dark", actor_id="operator-1",
    )
    assert kernel.delete_tenant_config(
        "tenant-a", "ui.theme", actor_id="operator-1",
    )

    entries = kernel.list_audit(limit=20)
    matching = [
        item for item in entries
        if item["action"] in {
            "kernel.tenant_config.updated", "kernel.tenant_config.deleted",
        }
    ]
    assert len(matching) == 2
    assert all(item["actor_id"] == "operator-1" for item in matching)
    assert all("dark" not in str(item["payload"]) for item in matching)
    assert kernel.audit_integrity()["ok"] is True


@pytest.mark.parametrize(
    ("tenant_id", "key", "value"),
    [
        ("../tenant", "ui.theme", "dark"),
        ("tenant-a", "api_token", "do-not-store"),
        ("tenant-a", "ui.theme", {"nested": {"password": "no"}}),
        ("tenant-a", "ui.theme", float("nan")),
        ("tenant-a", "ui.theme", "ghp_example"),
    ],
)
def test_tenant_config_rejects_invalid_or_secret_data(
    tmp_path, tenant_id, key, value,
):
    kernel = Kernel(tmp_path / "tenant-config-validation.sqlite3")
    with pytest.raises(ValueError):
        kernel.set_tenant_config(tenant_id, key, value)


def test_tenant_config_rejects_cross_tenant_reads_and_closed_kernel(tmp_path):
    kernel = Kernel(tmp_path / "tenant-config-boundary.sqlite3")
    kernel.set_tenant_config("tenant-a", "ui.language", "cs")

    assert kernel.get_tenant_config("tenant-b", "ui.language") is None
    kernel.close()
    with pytest.raises(RuntimeError, match="closed"):
        kernel.list_tenant_config("tenant-a")


def test_tenant_config_enforces_per_tenant_entry_limit(tmp_path):
    kernel = Kernel(tmp_path / "tenant-config-limit.sqlite3")
    for index in range(256):
        kernel.set_tenant_config("tenant-a", f"setting.item{index}", index)

    with pytest.raises(ValueError, match="entry limit"):
        kernel.set_tenant_config("tenant-a", "setting.overflow", True)
