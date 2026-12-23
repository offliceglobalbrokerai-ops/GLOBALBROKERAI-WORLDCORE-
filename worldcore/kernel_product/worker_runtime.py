"""Composition root for the standalone Kernel Core worker runtime.

This module connects the existing kernel, fail-closed execution gateway,
durable supervisor, local identity membership, and bounded worker pool. It
never creates an OS sandbox; the process supervisor must be supplied by an
operator or loaded from the explicit sandbox launcher environment setting.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from worldcore.kernel.execution import KernelExecutionGateway
from worldcore.kernel.runtime import Kernel
from worldcore.kernel.supervisor import ExecutionSupervisor
from worldcore.kernel.worker_pool import KernelWorkerPool
from worldcore.kernel_product.identity import IdentityStore
from worldcore.plugins.sandbox import PluginProcessSupervisor


class IdentityTenantAccess:
    """Adapt local identity workspace membership to the kernel supervisor."""

    def __init__(self, identity: IdentityStore) -> None:
        self.identity = identity

    def resolve(self, tenant_id: str, user_id: str, minimum_role: str = "member") -> dict:
        return self.identity.require_tenant_membership(
            tenant_id, user_id, minimum_role
        )


@dataclass(frozen=True)
class WorkerRuntime:
    """The single connected worker execution stack used by the product."""

    kernel: Kernel
    gateway: KernelExecutionGateway
    supervisor: ExecutionSupervisor
    pool: KernelWorkerPool

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = True) -> None:
        """Gracefully stop accepting work and release the bounded worker executor."""
        self.pool.shutdown(wait=wait, cancel_pending=cancel_pending)


def _positive_env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def build_worker_runtime(
    *,
    kernel: Kernel | None = None,
    sandbox_supervisor: PluginProcessSupervisor | None = None,
    identity_store: IdentityStore | None = None,
    database_path: str | None = None,
    max_workers: int | None = None,
    max_pending: int | None = None,
    max_pending_per_tenant: int | None = None,
    lease_seconds: float = 60.0,
    heartbeat_interval_seconds: float = 15.0,
) -> WorkerRuntime:
    """Build the existing execution stack without enabling an unreviewed sandbox."""
    if kernel is None:
        kernel = Kernel(
            database_path
            or os.environ.get("WORLDCORE_KERNEL_DB", "data/worldcore.db")
        )
    if sandbox_supervisor is None:
        sandbox_supervisor = PluginProcessSupervisor.from_environment()
    if identity_store is None:
        identity_store = IdentityStore()

    worker_count = (
        max_workers if max_workers is not None
        else _positive_env_int("WORLDCORE_KERNEL_MAX_WORKERS", 4)
    )
    pending_count = (
        max_pending if max_pending is not None
        else _positive_env_int("WORLDCORE_KERNEL_MAX_PENDING", 16)
    )
    tenant_pending_count = max_pending_per_tenant
    if tenant_pending_count is None:
        tenant_pending_count = _positive_env_int(
            "WORLDCORE_KERNEL_MAX_PENDING_PER_TENANT", min(8, pending_count)
        )

    gateway = KernelExecutionGateway(kernel, sandbox_supervisor)
    supervisor = ExecutionSupervisor(
        kernel,
        gateway,
        lease_seconds=lease_seconds,
        heartbeat_interval_seconds=heartbeat_interval_seconds,
        tenant_access=IdentityTenantAccess(identity_store),
    )
    pool = KernelWorkerPool(
        supervisor,
        max_workers=worker_count,
        max_pending=pending_count,
        max_pending_per_tenant=tenant_pending_count,
    )
    return WorkerRuntime(
        kernel=kernel,
        gateway=gateway,
        supervisor=supervisor,
        pool=pool,
    )
