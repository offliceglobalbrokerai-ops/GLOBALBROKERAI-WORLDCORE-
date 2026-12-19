"""Public WORLDCORE kernel interfaces."""

from worldcore.kernel.self_repair import RepairPlan, SelfRepairEngine, SelfRepairError
from worldcore.kernel.self_repair_patch import PatchProposal, PatchProposalError, SelfRepairPatchBuilder
from worldcore.kernel.adversarial_case_generator import AdversarialCaseGenerationError, AdversarialCaseGenerator
from worldcore.kernel.worker_node_registry import WorkerNodeError, WorkerNodeRegistry
from worldcore.kernel.distributed_execution_queue import (
    DistributedExecutionQueue, DistributedQueueError, LeaseLostError,
)
from worldcore.kernel.autonomous_improvement_controller import (
    AutonomousImprovementController, ImprovementControllerError,
)
from worldcore.kernel.autonomous_research_loop import AutonomousResearchLoop, ResearchLoopError, STAGES, STAGE_CONTROLS
from worldcore.kernel.experimental_intelligence import (
    ExperimentCase, ExperimentalIntelligenceEngine, ExperimentalIntelligenceError,
)
from worldcore.kernel.algorithm_lab import AlgorithmLab, AlgorithmLabError, EvaluationCase
from worldcore.kernel.knowledge_discovery import (
    DiscoveryError, Hypothesis, KnowledgeDiscoveryRegistry, ResearchQuestion, TestPlan,
)
from worldcore.kernel.algorithm_evolution import (
    AlgorithmEvolutionEngine, EvolutionProposalError, ParameterMutation,
)

from worldcore.kernel.autonomous_core import (
    AutonomousAuthorizationError, AutonomousCore, AutonomousPlanError, WorkItem, WorkPlan,
)
from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.config import KernelConfigManager
from worldcore.kernel.health import KernelHealthMonitor
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.runtime import Kernel, ModuleDescriptor
from worldcore.kernel.store import KernelStore
from worldcore.kernel.resources import ResourceLimits, ResourceManager, ResourceReservation
from worldcore.kernel.worker_pool import KernelWorkerPool, WorkerPoolClosed, WorkerPoolFull
from worldcore.kernel.execution_trust_gate import (
    ExecutionContext, ExecutionPolicyError, ExecutionTrustGate,
)
from worldcore.kernel.execution_attestation import (
    ExecutionAttestationError, ExecutionAttestationSigner, ExecutionAttestationVerifier,
)
from worldcore.kernel.linux_runtime_verifier import (
    LinuxRuntimeVerificationError, LinuxRuntimeVerifier,
)
from worldcore.kernel.trusted_execution_pipeline import (
    LaunchReceipt, TrustedExecutionPipeline, TrustedExecutionPipelineError,
)
from worldcore.kernel.release_assurance import (
    KernelReleaseGate, ReleaseEvidence, ReleaseEvidenceError, TrustedEvidenceKey,
)

__all__ = [
    "FreeCoreAccessPolicy", "FreeCoreDecision", "FreeCorePolicyError",
    "RepairPlan", "SelfRepairEngine", "SelfRepairError",
    "PatchProposal", "PatchProposalError", "SelfRepairPatchBuilder",
    "AdversarialCaseGenerationError", "AdversarialCaseGenerator",
    "WorkerNodeError", "WorkerNodeRegistry",
    "DistributedExecutionQueue", "DistributedQueueError", "LeaseLostError",
    "AutonomousImprovementController", "ImprovementControllerError",
    "AutonomousResearchLoop", "ResearchLoopError", "STAGES", "STAGE_CONTROLS",
    "ExperimentCase", "ExperimentalIntelligenceEngine", "ExperimentalIntelligenceError",
    "AlgorithmEvolutionEngine", "AlgorithmLab", "AlgorithmLabError", "EvaluationCase",
    "DiscoveryError", "Hypothesis", "KnowledgeDiscoveryRegistry", "ResearchQuestion", "TestPlan",
    "EvolutionProposalError", "ParameterMutation",
    "LaunchReceipt", "TrustedExecutionPipeline", "TrustedExecutionPipelineError",
    "AutonomousAuthorizationError", "AutonomousCore", "AutonomousPlanError", "WorkItem", "WorkPlan",
    "CapabilityPolicy", "Event", "EventBus",
    "ExecutionAttestationError", "ExecutionAttestationSigner", "ExecutionAttestationVerifier",
    "ExecutionContext", "ExecutionPolicyError", "ExecutionTrustGate",
    "Kernel", "KernelConfigManager", "KernelHealthMonitor", "KernelStore",
    "KernelReleaseGate", "LinuxRuntimeVerificationError", "LinuxRuntimeVerifier",
    "ModuleDescriptor", "ModuleRegistry", "ModuleState", "RegisteredModule",
    "ResourceLimits", "ResourceManager", "ResourceReservation",
    "ReleaseEvidence", "ReleaseEvidenceError", "TrustedEvidenceKey",
]

from worldcore.free_core_policy import FreeCoreAccessPolicy, FreeCoreDecision, FreeCorePolicyError
