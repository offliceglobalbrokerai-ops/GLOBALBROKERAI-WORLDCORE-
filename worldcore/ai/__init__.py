"""AI orchestration components; providers are opt-in and local-first."""

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest, GenerationResult
from worldcore.ai.core_one import (
    AICoreOne, AICoreOneError, CapabilityDenied, CapacityError, CoreClosed,
    DeviceProfile, NodeNotFound, TaskReceipt, VirtualNode, detect_device_profile,
)
from worldcore.ai.compute_accelerator import (
    AccelerationPlan, AcceleratedBatchResult, AdaptiveComputeAccelerator,
)

__all__ = [
    "AIOrchestrator", "GenerationRequest", "GenerationResult",
    "AICoreOne", "AICoreOneError", "CapabilityDenied", "CapacityError",
    "CoreClosed", "DeviceProfile", "NodeNotFound", "TaskReceipt", "VirtualNode",
    "detect_device_profile", "AccelerationPlan", "AcceleratedBatchResult",
    "AdaptiveComputeAccelerator",
]
