"""Concurrency regression test for tenant-scoped Kernel capability changes."""

from worldcore.kernel import Kernel


def test_kernel_serializes_concurrent_tenant_capability_changes(tmp_path, monkeypatch):
    from threading import Event, Thread

    kernel = Kernel(tmp_path / "serialized-tenant-capabilities.sqlite3")
    kernel.register_module("tenant-serialized", "1.0.0")
    entered_store = Event()
    allow_store = Event()
    original_mutate = kernel.store.mutate_tenant_grant_with_event

    def delayed_mutate(*args, **kwargs):
        entered_store.set()
        assert allow_store.wait(timeout=2)
        return original_mutate(*args, **kwargs)

    monkeypatch.setattr(kernel.store, "mutate_tenant_grant_with_event", delayed_mutate)
    errors = []

    def grant():
        try:
            kernel.grant_tenant_capability(
                "tenant.alpha", "tenant-serialized", "storage.read"
            )
        except Exception as exc:
            errors.append(exc)

    def revoke():
        try:
            kernel.revoke_tenant_capability(
                "tenant.alpha", "tenant-serialized", "storage.read"
            )
        except Exception as exc:
            errors.append(exc)

    grant_thread = Thread(target=grant)
    grant_thread.start()
    assert entered_store.wait(timeout=2)
    revoke_thread = Thread(target=revoke)
    revoke_thread.start()
    allow_store.set()
    grant_thread.join(timeout=2)
    revoke_thread.join(timeout=2)

    assert not grant_thread.is_alive()
    assert not revoke_thread.is_alive()
    assert errors == []
    assert not kernel.store.has_tenant_grant(
        "tenant.alpha", "tenant-serialized", "storage.read"
    )
    actions = [
        item["action"] for item in kernel.list_audit()
        if item["action"].startswith("kernel.tenant_capability.")
    ]
    assert actions == [
        "kernel.tenant_capability.granted",
        "kernel.tenant_capability.revoked",
    ]
    assert kernel.audit_integrity()["ok"] is True
