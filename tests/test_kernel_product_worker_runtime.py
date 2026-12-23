import pytest
from cryptography.fernet import Fernet

from worldcore.kernel.runtime import Kernel
from worldcore.kernel_product.identity import IdentityStore
from worldcore.kernel_product.worker_runtime import build_worker_runtime
from worldcore.plugins.sandbox import PluginProcessSupervisor


def test_worker_runtime_connects_identity_membership_to_existing_kernel_supervisor(
    tmp_path, monkeypatch
):
    secret = "runtime-bootstrap-secret-" + "x" * 40
    monkeypatch.setenv("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", secret)
    identity = IdentityStore(
        tmp_path / "identity.sqlite3",
        encryption_key=Fernet.generate_key().decode(),
    )
    identity.bootstrap_owner(
        "runtime-owner@example.com",
        "owner password sufficiently long",
        secret,
    )
    owner_token = identity.login(
        "runtime-owner@example.com", "owner password sufficiently long"
    )["access_token"]
    member = identity.register(
        "runtime-member@example.com", "member password sufficiently long"
    )
    workspace = identity.create_tenant(owner_token, "Runtime Workspace")
    identity.assign_user_tenant(
        owner_token, member["user_id"], workspace["tenant_id"]
    )

    kernel = Kernel(tmp_path / "kernel.sqlite3")
    runtime = build_worker_runtime(
        kernel=kernel,
        sandbox_supervisor=PluginProcessSupervisor(),
        identity_store=identity,
        max_workers=1,
        max_pending=2,
        max_pending_per_tenant=1,
    )
    try:
        assert runtime.kernel is kernel
        assert runtime.supervisor.gateway is runtime.gateway
        assert runtime.pool.supervisor is runtime.supervisor
        assert runtime.gateway.supervisor.enabled is False
        context = runtime.supervisor.tenant_access.resolve(
            workspace["tenant_id"], member["user_id"], "member"
        )
        assert context["role"] == "viewer"
        with pytest.raises(PermissionError):
            runtime.supervisor.tenant_access.resolve(
                "tenant-not-assigned", member["user_id"], "member"
            )
        assert runtime.pool.tenant_snapshot(workspace["tenant_id"])["pending"] == 0
    finally:
        runtime.shutdown()
        assert runtime.pool.snapshot()["closed"] is True


def test_worker_runtime_rejects_invalid_explicit_capacity(tmp_path):
    with pytest.raises(ValueError, match="max_workers"):
        build_worker_runtime(
            kernel=Kernel(tmp_path / "kernel.sqlite3"),
            sandbox_supervisor=PluginProcessSupervisor(),
            identity_store=IdentityStore(
                tmp_path / "identity.sqlite3",
                encryption_key=Fernet.generate_key().decode(),
            ),
            max_workers=0,
        )
