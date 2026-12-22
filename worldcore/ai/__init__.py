"""AI orchestration and local-first distributed compute components."""

from worldcore.ai.meta_core import (
    AIMetaCore, MetaCoreStatus, CandidateVerificationBlocked, VerifiedCandidate,
)
from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest, GenerationResult
from worldcore.ai.core_one import AICoreOne, DeviceProfile, detect_device_profile
from worldcore.ai.remote_worker_registry import (
    RemoteWorkerRegistry, RemoteWorkerRegistryError, RemoteWorkerStatus,
)
from worldcore.ai.network_worker import (
    ComputeWorkerAgent, RemoteWorkerClient, build_client_ssl_context,
)
from worldcore.ai.result_verifier import (
    AgentReview, AgentResultVerifier, VerificationError,
    VerificationReport, canonical_result_digest,
)
from worldcore.ai.compute_accelerator import (
    AccelerationPlan, AcceleratedBatchResult, AdaptiveComputeAccelerator,
)
from worldcore.ai.resource_governor import (
    DeviceResourceGovernor, ResourceBudget, ResourceSample,
)
from worldcore.ai.evolution_ledger import EvolutionLedger, Experiment, Measurement
from worldcore.ai.benchmark_harness import BenchmarkError, BenchmarkHarness, BenchmarkResult
from worldcore.ai.evolution_runner import EvolutionRunReceipt, run_and_record_measurement
from worldcore.ai.evolution_coordinator import (
    EvolutionCoordinator, EvolutionPlan, EvolutionTask, ScheduledEvolutionTask,
)
from worldcore.ai.evolution_task_journal import EvolutionTaskJournal, JournalTask
from worldcore.ai.evolution_intelligence_analyzer import (
    EvolutionAnalysis, EvolutionInsight, EvolutionIntelligenceAnalyzer,
    FollowUpHypothesis, MetricComparison,
)
from worldcore.ai.evolution_knowledge_engine import (
    EvolutionKnowledgeEngine, EvolutionKnowledgeRecord,
)

from worldcore.ai.evolution_experiment_generator import (
    EvolutionExperimentGenerator, EvolutionExperimentProposal,
)

__all__ = [
    "AIMetaCore", "MetaCoreStatus", "CandidateVerificationBlocked", "VerifiedCandidate",
    "AIOrchestrator", "GenerationRequest", "GenerationResult",
    "AICoreOne", "DeviceProfile", "detect_device_profile",
    "ComputeWorkerAgent", "RemoteWorkerClient", "build_client_ssl_context",
    "RemoteWorkerRegistry", "RemoteWorkerRegistryError", "RemoteWorkerStatus",
    "AccelerationPlan", "AcceleratedBatchResult", "AdaptiveComputeAccelerator",
    "AgentReview", "AgentResultVerifier", "VerificationError",
    "VerificationReport", "canonical_result_digest",
    "DeviceResourceGovernor", "ResourceBudget", "ResourceSample",
    "EvolutionLedger", "Experiment", "Measurement",
    "BenchmarkError", "BenchmarkHarness", "BenchmarkResult",
    "EvolutionRunReceipt", "run_and_record_measurement",
    "EvolutionCoordinator", "EvolutionPlan", "EvolutionTask", "ScheduledEvolutionTask",
    "EvolutionTaskJournal", "JournalTask",
    "EvolutionAnalysis", "EvolutionInsight", "EvolutionIntelligenceAnalyzer",
    "FollowUpHypothesis", "MetricComparison",
    "EvolutionKnowledgeEngine", "EvolutionKnowledgeRecord",
    "EvolutionExperimentGenerator", "EvolutionExperimentProposal",
]
