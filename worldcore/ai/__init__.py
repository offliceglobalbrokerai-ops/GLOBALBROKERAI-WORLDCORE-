"""AI orchestration components; providers are opt-in and local-first."""

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest, GenerationResult

__all__ = ["AIOrchestrator", "GenerationRequest", "GenerationResult"]

from worldcore.ai.core_one import AICoreOne, DeviceProfile, detect_device_profile

__all__ += ["AICoreOne", "DeviceProfile", "detect_device_profile"]

from worldcore.ai.network_worker import (
    ComputeWorkerAgent,
    RemoteWorkerClient,
    build_client_ssl_context,
)

__all__ += ["ComputeWorkerAgent", "RemoteWorkerClient", "build_client_ssl_context"]

from worldcore.ai.compute_accelerator import (
    AccelerationPlan,
    AcceleratedBatchResult,
    AdaptiveComputeAccelerator,
)

__all__ += [
    "AccelerationPlan",
    "AcceleratedBatchResult",
    "AdaptiveComputeAccelerator",
]
