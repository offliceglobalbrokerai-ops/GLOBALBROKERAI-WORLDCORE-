"""Canonical identity validation for the kernel worker pool."""

import pytest

from worldcore.kernel.worker_pool import KernelWorkerPool


class Supervisor:
    def run(self, execution_id, request):
        return {"execution_id": execution_id}


class Request:
    def __init__(self, tenant_id):
        self.tenant_id = tenant_id


@pytest.mark.parametrize("tenant_id", [" tenant-a", "tenant-a ", " tenant-a "])
def test_worker_pool_rejects_tenant_ids_with_surrounding_whitespace(tenant_id):
    pool = KernelWorkerPool(Supervisor(), max_workers=1, max_pending=1)
    try:
        with pytest.raises(ValueError, match="tenant_id"):
            pool.submit("execution-1", Request(tenant_id))
    finally:
        pool.shutdown()


@pytest.mark.parametrize("execution_id", [" execution-1", "execution-1 ", " execution-1 "])
def test_worker_pool_rejects_execution_ids_with_surrounding_whitespace(execution_id):
    pool = KernelWorkerPool(Supervisor(), max_workers=1, max_pending=1)
    try:
        with pytest.raises(ValueError, match="execution_id"):
            pool.submit(execution_id, Request("tenant-a"))
    finally:
        pool.shutdown()
