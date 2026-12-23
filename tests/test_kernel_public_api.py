"""Public kernel package exports."""

from worldcore.kernel import KernelWorkerPool, WorkerPoolClosed, WorkerPoolFull


def test_worker_pool_types_are_public_kernel_exports():
    assert KernelWorkerPool.__name__ == "KernelWorkerPool"
    assert issubclass(WorkerPoolClosed, RuntimeError)
    assert issubclass(WorkerPoolFull, RuntimeError)
