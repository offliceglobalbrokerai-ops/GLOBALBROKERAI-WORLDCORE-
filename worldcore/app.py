"""Local-first WORLDCORE HTTP API."""

import hmac
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from worldcore.auth import AuthService
from worldcore.auth.rate_limit import AuthRateLimiter

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.central_coordination import CentralCoordinationRuntime, UnknownSubfunction
from worldcore.ai.providers import OllamaProvider
from worldcore.ai.worker import TaskWorker
from worldcore.agent_adapter import register_ai_agent_handlers
from worldcore.database import TaskStore
from worldcore.project_store import ProjectConflictError, ProjectStore
from worldcore.project_workspace import ProjectWorkspaceError, ProjectWorkspaceStore
from worldcore.entitlements import feature_catalogue, trusted_premium_grants
from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO
from worldcore.kernel import Kernel, ModuleState
from worldcore.language_ecosystem_integration import LanguageEcosystemIntegration
from worldcore.web_development_integration import WebDevelopmentIntegration
from worldcore.omega import OmegaControlPlane
from worldcore.pico import MetricSeries, analyze_series
from worldcore.pico.store import PicoStore
from worldcore.plugins import PluginEngine, PluginManifest
from worldcore.plugins.tenant_store import TenantPluginStore
from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.sandbox import PluginProcessSupervisor
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy
from worldcore.organizations import OrganizationStore
from worldcore.commerce_accounts import CommerceAccountStore
from worldcore.organization_access import OrganizationAccessService
from worldcore.tenant_access import TenantAccessService
from worldcore.jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry
from worldcore.jurisdiction_governance import JurisdictionRuleGovernance
from worldcore.jurisdiction_access import JurisdictionAccessControl


class OmegaBrainPlanRequest(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)

class OmegaWorkflowCreate(BaseModel):
    objective: str = Field(min_length=1, max_length=4000)
    max_attempts: int = Field(default=3, ge=1, le=5)


class OmegaWorkflowApproval(BaseModel):
    approved_by: str = Field(min_length=1, max_length=128)


class OmegaWorkflowPause(BaseModel):
    description: str = Field(min_length=1, max_length=5000)
    severity: str = Field(default="high", pattern="^(low|medium|high|critical)$")


class OmegaWorkflowReview(BaseModel):
    outcome: str = Field(pattern="^(accepted|rejected|needs_revision)$")
    findings: str = Field(default="", max_length=5000)
    reviewer: str = Field(default="operator", min_length=1, max_length=128)



class OmegaDecisionRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    decision: str = Field(min_length=1, max_length=2000)
    rationale: str = Field(default="", max_length=4000)
    evidence: list[dict[str, object]] = Field(default_factory=list, max_items=50)
    actor: str = Field(default="operator", min_length=1, max_length=128)


class OmegaDecisionOption(BaseModel):
    option_id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=200)
    impact: int = Field(ge=1, le=5)
    confidence: float = Field(ge=0, le=1)
    reversibility: int = Field(ge=1, le=5)
    risk: int = Field(ge=1, le=5)
    cost: float = Field(default=0, ge=0)
    evidence_refs: list[str] = Field(default_factory=list, max_items=30)
    external_effect: bool = False


class OmegaTaskPriorityItem(BaseModel):
    task_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    state: str = Field(default="ready")
    impact: int = Field(ge=1, le=5)
    urgency: int = Field(ge=1, le=5)
    risk: int = Field(ge=1, le=5)
    dependency_count: int = Field(default=0, ge=0, le=100)
    blocking_others: bool = False


class OmegaTaskPrioritizeRequest(BaseModel):
    tasks: list[OmegaTaskPriorityItem] = Field(min_items=1, max_items=100)


class OmegaDecisionEvaluateRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    options: list[OmegaDecisionOption] = Field(min_items=2, max_items=10)
    budget: float | None = Field(default=None, ge=0)
    actor: str = Field(default="operator", min_length=1, max_length=128)


class OmegaModuleRelationRequest(BaseModel):
    source_module: str = Field(min_length=1, max_length=200)
    target_module: str = Field(min_length=1, max_length=200)
    relation: str = Field(min_length=1, max_length=100)
    rationale: str = Field(default="", max_length=2000)


class OmegaAgentReviewRequest(BaseModel):
    outcome: str = Field(pattern="^(accepted|rejected|needs_revision|pending)$")
    findings: str = Field(default="", max_length=5000)
    evidence: list[dict[str, object]] = Field(default_factory=list, max_items=50)
    reviewer: str = Field(default="operator", min_length=1, max_length=128)


class OmegaConflictRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=5000)
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    source_type: str = Field(default="manual", min_length=1, max_length=100)
    source_id: str = Field(default="operator", min_length=1, max_length=200)


class OmegaConflictResolution(BaseModel):
    resolution: str = Field(min_length=1, max_length=5000)
    status: str = Field(default="resolved", pattern="^(resolved|dismissed)$")


class TaskCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)


class IDEProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    language: str = Field(min_length=1, max_length=80)
    framework: str = Field(default="", max_length=80)


class IDEProjectFileWrite(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(max_length=1_000_000)


class IDEProjectFileRename(BaseModel):
    source_path: str = Field(min_length=1, max_length=512)
    destination_path: str = Field(min_length=1, max_length=512)


class IDEProjectFileRestore(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    version_id: str = Field(min_length=36, max_length=36)


class AuthRegister(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=1024)


class AuthLogin(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class AuthProfileUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)


class CommerceAccountCreate(BaseModel):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    preferred_locale: str | None = Field(default=None, min_length=2, max_length=35)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    billing_email: str | None = Field(default=None, min_length=3, max_length=254)
    billing_name: str | None = Field(default=None, min_length=1, max_length=200)


class CommerceAccountUpdate(BaseModel):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    preferred_locale: str | None = Field(default=None, min_length=2, max_length=35)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    billing_email: str | None = Field(default=None, min_length=3, max_length=254)
    billing_name: str | None = Field(default=None, min_length=1, max_length=200)


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)

class OrganizationInvite(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")

class OrganizationRoleUpdate(BaseModel):
    role: str = Field(pattern="^(owner|admin|member|viewer)$")

class InvitationAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)

class PluginCreate(BaseModel):
    plugin_id: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(default_factory=list, max_items=50)


class PluginPermission(BaseModel):
    permission: str = Field(min_length=1, max_length=100)


class TenantPluginPackageInstall(BaseModel):
    package_base64: str = Field(min_length=1, max_length=7_000_000)
    expected_sha256: str = Field(min_length=64, max_length=64)


class PicoAnalyzeRequest(BaseModel):
    metric_id: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    values: list[float] = Field(min_items=1, max_items=10_000)


class IntelligenceCSVImport(BaseModel):
    source_id: str = Field(min_length=1, max_length=200)
    csv_text: str = Field(min_length=1, max_length=1_000_000)
    consent_confirmed: bool = False


class IntelligenceRecordCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=10_000)
    attributes: dict[str, object] = Field(default_factory=dict)
    source: str = Field(default="manual", min_length=1, max_length=200)


class IntelligenceLinkCreate(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    target_id: str = Field(min_length=1, max_length=100)
    relation: str = Field(min_length=1, max_length=100)


class IntelligenceAgentCreate(BaseModel):
    agent_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    purpose: str = Field(default="", max_length=2000)
    capabilities: list[str] = Field(default_factory=list, max_items=50)


class ApprovalCreate(BaseModel):
    action: str = Field(min_length=1, max_length=200)
    payload: dict[str, object] = Field(default_factory=dict)
    requested_by: str = Field(min_length=1, max_length=200)


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    decided_by: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=2000)


class IntelligenceEventCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=300)
    details: dict[str, object] = Field(default_factory=dict)


class KernelModuleCreate(BaseModel):
    module_id: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=100)
    dependencies: list[str] = Field(default_factory=list, max_items=50)


class KernelCapabilityRequest(BaseModel):
    capability: str = Field(min_length=1, max_length=100)


class KernelConfigUpdate(BaseModel):
    value: object


class JurisdictionRulePayload(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    jurisdiction_code: str = Field(min_length=1, max_length=20)
    rule_type: str = Field(min_length=1, max_length=40)
    rule_id: str = Field(min_length=1, max_length=160)
    version: int = Field(ge=1)
    status: str = "unverified"
    decision: str = "manual_review_required"
    parameters: dict[str, object] = Field(default_factory=dict)
    effective_from: str | None = None
    effective_until: str | None = None
    source_reference: str | None = None
    source_publisher: str | None = None
    reviewed_at: str | None = None
    review_due_at: str | None = None
    reviewer: str | None = None
    owner: str | None = None
    notes: str | None = None


class JurisdictionReviewDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    comment: str | None = Field(default=None, max_length=2000)


class JurisdictionRoleGrant(BaseModel):
    user_id: str = Field(min_length=1, max_length=200)
    role: str = Field(pattern="^(global_admin|reviewer|auditor)$")


def create_app(
    database_path: str | Path = "data/worldcore.db",
    ai_orchestrator: AIOrchestrator | None = None,
) -> FastAPI:
    """Create an API instance with local SQLite and explicit AI provider routing."""
    application = FastAPI(
        title="GLOBALBROKERAI WORLDCORE",
        version="0.4.0",
        description="Local-first modular intelligence platform",
    )
    admin_token = os.environ.get("WORLDCORE_API_TOKEN", "").strip()
    read_token = os.environ.get("WORLDCORE_READ_TOKEN", "").strip()
    application.state.api_auth_enabled = bool(admin_token or read_token)

    @application.middleware("http")
    async def enforce_api_token(request: Request, call_next):
        if (admin_token or read_token) and request.url.path != "/health" and request.url.path != "/organizations" and request.url.path != "/language-ecosystem/status" and request.url.path != "/web-development/catalogue" and request.url.path != "/projects" and not request.url.path.startswith(("/auth/", "/projects/", "/organizations/", "/commerce/", "/jurisdiction/")):
            supplied = request.headers.get("authorization", "")
            admin_match = bool(admin_token) and hmac.compare_digest(
                supplied, f"Bearer {admin_token}"
            )
            read_match = bool(read_token) and hmac.compare_digest(
                supplied, f"Bearer {read_token}"
            )
            if not admin_match and not read_match:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Valid bearer token required"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            if read_match and (
                request.url.path == "/tasks" or request.url.path.startswith("/tasks/")
            ):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Read-only token cannot access task content"},
                )
            if read_match and request.method not in {"GET", "HEAD", "OPTIONS"}:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Read-only token cannot modify resources"},
                )
        return await call_next(request)
    orchestrator = ai_orchestrator or AIOrchestrator()
    if ai_orchestrator is None:
        orchestrator.register_provider(OllamaProvider())
    application.state.auth_service = AuthService(str(database_path))
    application.state.jurisdiction_access = JurisdictionAccessControl(
        database_path, application.state.auth_service.store
    )
    application.state.jurisdiction_access.seed_from_environment(
        admins=os.environ.get("WORLDCORE_JURISDICTION_ADMINS", ""),
        reviewers=os.environ.get("WORLDCORE_JURISDICTION_REVIEWERS", ""),
    )
    application.state.organization_store = OrganizationStore(database_path)
    application.state.commerce_account_store = CommerceAccountStore(database_path)
    application.state.organization_access = OrganizationAccessService(database_path, application.state.organization_store)
    application.state.tenant_access = TenantAccessService(application.state.organization_access)
    application.state.auth_rate_limiter = AuthRateLimiter(limit=10, window_seconds=60)
    application.state.task_store = TaskStore(database_path)
    application.state.project_store = ProjectStore(database_path)
    application.state.project_workspace = ProjectWorkspaceStore(
        Path(database_path).expanduser().parent / "ide_workspaces"
    )
    application.state.task_worker = TaskWorker(application.state.task_store, orchestrator)
    application.state.pico_store = PicoStore(database_path)
    application.state.intelligence_store = IntelligenceStore(database_path)
    application.state.intelligence_io = IntelligenceIO(database_path)
    application.state.ai_orchestrator = orchestrator
    application.state.ai_central_coordination = CentralCoordinationRuntime(
        orchestrator, application.state.task_store
    )
    kernel = Kernel(database_path)
    omega = OmegaControlPlane(kernel)
    application.state.ai_central_coordination.agent_fleet = omega.agent_fleet
    application.state.ai_central_coordination.omega_control_plane = omega
    application.state.ai_central_coordination.task_worker = application.state.task_worker
    agent_provider = os.environ.get("WORLDCORE_AGENT_PROVIDER", "").strip()
    agent_model = os.environ.get("WORLDCORE_AGENT_MODEL", "").strip()
    if bool(agent_provider) != bool(agent_model):
        raise RuntimeError(
            "Configure both WORLDCORE_AGENT_PROVIDER and WORLDCORE_AGENT_MODEL, or neither"
        )
    if agent_provider and agent_model:
        register_ai_agent_handlers(
            omega.agent_fleet,
            orchestrator,
            provider=agent_provider,
            model=agent_model,
        )
    runtime_module_id = "worldcore.ai-runtime"
    runtime_capability = "ai.execute"
    if kernel.registry.get(runtime_module_id) is None:
        omega.register_module(runtime_module_id, "1.0.0")
    runtime_entry = kernel.registry.get(runtime_module_id)
    if runtime_entry is not None and runtime_entry.state is not ModuleState.ENABLED:
        omega.enable_module(runtime_module_id)
    if runtime_capability not in kernel.list_capabilities(runtime_module_id).get(runtime_module_id, []):
        omega.grant_capability(runtime_module_id, runtime_capability)
    application.state.ai_runtime_module_id = runtime_module_id
    application.state.ai_runtime_capability = runtime_capability
    application.state.kernel = kernel
    application.state.omega = omega
    application.state.jurisdiction_rule_registry = JurisdictionRuleRegistry(database_path)
    application.state.jurisdiction_rule_governance = JurisdictionRuleGovernance(database_path)
    application.state.module_registry = kernel.registry
    application.state.capability_policy = kernel.policy
    application.state.event_bus = kernel.events
    plugin_engine = PluginEngine(kernel.registry, kernel.policy)
    for saved_manifest in kernel.store.list_plugin_manifests():
        plugin_engine.restore_manifest(
            PluginManifest(
                plugin_id=str(saved_manifest["plugin_id"]),
                version=str(saved_manifest["version"]),
                description=str(saved_manifest["description"]),
                permissions=tuple(saved_manifest["permissions"]),
            )
        )
    application.state.plugin_engine = plugin_engine
    application.state.tenant_plugin_store = TenantPluginStore(database_path)
    application.state.tenant_plugin_packages = TenantPluginPackageManager(database_path, application.state.tenant_plugin_store)
    application.state.plugin_process_supervisor = PluginProcessSupervisor.from_environment()
    application.state.tenant_plugin_runtime_policy = TenantPluginRuntimePolicy(
        application.state.tenant_plugin_store,
        application.state.tenant_plugin_packages,
        application.state.plugin_process_supervisor,
    )

    application.state.language_ecosystem = LanguageEcosystemIntegration(orchestrator, omega, kernel)
    application.state.web_development = WebDevelopmentIntegration(orchestrator, omega, kernel)

    omega.bind_services({
        "authentication": application.state.auth_service,
        "authentication_rate_limit": application.state.auth_rate_limiter,
        "jurisdiction_access": application.state.jurisdiction_access,
        "jurisdiction_rules": application.state.jurisdiction_rule_registry,
        "jurisdiction_governance": application.state.jurisdiction_rule_governance,
        "organization_store": application.state.organization_store,
        "organization_access": application.state.organization_access,
        "tenant_access": application.state.tenant_access,
        "commerce_accounts": application.state.commerce_account_store,
        "task_store": application.state.task_store,
        "project_store": application.state.project_store,
        "project_workspace": application.state.project_workspace,
        "task_worker": application.state.task_worker,
        "pico_store": application.state.pico_store,
        "intelligence_store": application.state.intelligence_store,
        "intelligence_io": application.state.intelligence_io,
        "ai_orchestrator": application.state.ai_orchestrator,
        "language_ecosystem": application.state.language_ecosystem,
        "web_development": application.state.web_development,
        "kernel": kernel,
        "plugin_engine": application.state.plugin_engine,
        "tenant_plugin_store": application.state.tenant_plugin_store,
        "tenant_plugin_packages": application.state.tenant_plugin_packages,
        "plugin_process_supervisor": application.state.plugin_process_supervisor,
        "tenant_plugin_runtime_policy": application.state.tenant_plugin_runtime_policy,
    })

    @application.get("/entitlements", tags=["system"])
    def get_entitlements() -> dict[str, object]:
        """Expose the permanent Free Core and optional Premium feature catalogue."""
        return feature_catalogue(trusted_premium_grants())

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Return process health without contacting external services."""
        return {"status": "ok", "service": "worldcore"}

    @application.get("/language-ecosystem/status", tags=["development"])
    def language_ecosystem_status() -> dict[str, object]:
        """Expose the read-only catalogue and local toolchain status to WORLDCORE IDE."""
        return application.state.language_ecosystem.snapshot()

    @application.get("/web-development/catalogue", tags=["development"])
    def web_development_catalogue() -> dict[str, object]:
        """Expose the read-only Web Development Engine tree and local toolchain status."""
        return application.state.web_development.snapshot()

    @application.get("/projects", tags=["ide-projects"])
    def list_ide_projects(request: Request, limit: int = Query(default=100, ge=1, le=200)) -> dict[str, object]:
        """List only the authenticated account's local IDE projects."""
        user, _ = require_account(request)
        return {
            "projects": application.state.project_store.list_projects(
                workspace_id=str(user["user_id"]), limit=limit
            )
        }

    @application.post("/projects", status_code=201, tags=["ide-projects"])
    def create_ide_project(payload: IDEProjectCreate, request: Request) -> dict[str, object]:
        """Create metadata in the authenticated account's workspace only."""
        user, _ = require_account(request)
        try:
            return application.state.project_store.create_project(
                name=payload.name,
                description=payload.description,
                language=payload.language,
                framework=payload.framework,
                workspace_id=str(user["user_id"]),
            )
        except ProjectConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/projects/{project_id}", tags=["ide-projects"])
    def get_ide_project(project_id: str, request: Request) -> dict[str, object]:
        """Return one project record only when it belongs to the authenticated account."""
        user, _ = require_account(request)
        try:
            project = application.state.project_store.get_project(
                project_id, workspace_id=str(user["user_id"])
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Project not found") from exc
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    @application.post("/projects/{project_id}/workspace", tags=["ide-projects"])
    def initialize_ide_project_workspace(project_id: str, request: Request) -> dict[str, object]:
        """Initialize an isolated file workspace for an owned project."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.initialize(
                str(user["user_id"]), project_id
            )
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/projects/{project_id}/files", tags=["ide-projects"])
    def list_ide_project_files(project_id: str, request: Request) -> dict[str, object]:
        """List bounded text-workspace files without exposing absolute paths."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.list_files(
                str(user["user_id"]), project_id
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project workspace is not initialized") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/projects/{project_id}/files/content", tags=["ide-projects"])
    def read_ide_project_file(
        project_id: str, request: Request, path: str = Query(min_length=1, max_length=512)
    ) -> dict[str, object]:
        """Read one UTF-8 text file from an owned project workspace."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.read_text(
                str(user["user_id"]), project_id, path
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File not found") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.put("/projects/{project_id}/files/content", tags=["ide-projects"])
    def write_ide_project_file(
        project_id: str, payload: IDEProjectFileWrite, request: Request
    ) -> dict[str, object]:
        """Create or replace one bounded UTF-8 text file in an owned project workspace."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.write_text(
                str(user["user_id"]), project_id, payload.path, payload.content
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project workspace is not initialized") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/projects/{project_id}/files/history", tags=["ide-projects"])
    def list_ide_project_file_history(
        project_id: str, request: Request, path: str = Query(min_length=1, max_length=512)
    ) -> dict[str, object]:
        """List saved text revisions for one file owned by the account."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.list_versions(
                str(user["user_id"]), project_id, path
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File history not found") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/projects/{project_id}/files/restore", tags=["ide-projects"])
    def restore_ide_project_file_version(
        project_id: str, request: Request, payload: IDEProjectFileRestore
    ) -> dict[str, object]:
        """Restore one previously saved revision of a text file."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.restore_version(
                str(user["user_id"]), project_id, payload.path, payload.version_id
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File version not found") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/projects/{project_id}/files/rename", tags=["ide-projects"])
    def rename_ide_project_file(
        project_id: str, payload: IDEProjectFileRename, request: Request
    ) -> dict[str, object]:
        """Rename one file in an owned project without replacing a destination."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.rename_file(
                str(user["user_id"]),
                project_id,
                payload.source_path,
                payload.destination_path,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Source file not found") from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/projects/{project_id}/files/content", tags=["ide-projects"])
    def delete_ide_project_file(
        project_id: str, request: Request, path: str = Query(min_length=1, max_length=512)
    ) -> dict[str, object]:
        """Delete one regular file from an owned project workspace."""
        user, _ = require_account(request)
        project = application.state.project_store.get_project(
            project_id, workspace_id=str(user["user_id"])
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        try:
            return application.state.project_workspace.delete_file(
                str(user["user_id"]), project_id, path
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="File not found") from exc
        except ProjectWorkspaceError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/kernel/health", tags=["kernel"])
    def kernel_health() -> dict[str, object]:
        return kernel.health.report()

    @application.post("/omega/brain/plan", tags=["omega"])
    def omega_brain_plan(request: Request, payload: OmegaBrainPlanRequest) -> dict[str, object]:
        require_admin(request)
        try:
            return omega.plan_objective(payload.objective)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/decisions/prioritize", tags=["omega"])
    def omega_prioritize_tasks(request: Request, payload: OmegaTaskPrioritizeRequest) -> dict[str, object]:
        require_admin(request)
        try:
            return omega.prioritize_tasks([item.model_dump() for item in payload.tasks])
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/decisions/evaluate", tags=["omega"])
    def omega_evaluate_decision(request: Request, payload: OmegaDecisionEvaluateRequest) -> dict[str, object]:
        require_admin(request)
        try:
            return omega.evaluate_decision(
                payload.subject,
                [item.model_dump() for item in payload.options],
                budget=payload.budget,
                actor="worldcore-admin",
            )
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/context/decisions", status_code=201, tags=["omega"])
    def omega_record_decision(request: Request, payload: OmegaDecisionRequest):
        require_admin(request)
        try:
            decision_data = payload.model_dump()
            decision_data["actor"] = "worldcore-admin"
            return omega.record_decision(**decision_data)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/omega/context/decisions", tags=["omega"])
    def omega_list_decisions(request: Request, subject: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        require_admin(request)
        return {"decisions": omega.list_decisions(subject, limit)}

    @application.post("/omega/context/module-relations", status_code=201, tags=["omega"])
    def omega_link_modules(request: Request, payload: OmegaModuleRelationRequest):
        require_admin(request)
        try:
            return omega.link_modules(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/omega/context/module-relations", tags=["omega"])
    def omega_list_module_relations(request: Request, module_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        require_admin(request)
        return {"relations": omega.list_module_relations(module_id, limit)}

    @application.get("/omega/context/module-graph", tags=["omega"])
    def omega_module_dependency_graph(request: Request):
        require_admin(request)
        return omega.module_dependency_graph()

    @application.post("/omega/context/agent-tasks/{task_id}/review", tags=["omega"])
    def omega_review_agent_task(
        task_id: str, payload: OmegaAgentReviewRequest, request: Request
    ):
        user, _ = require_account(request)
        try:
            return omega.review_agent_task(
                task_id, **{**payload.model_dump(), "reviewer": str(user["user_id"])},
                tenant_id=str(user["user_id"]),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/omega/context/agent-reviews", tags=["omega"])
    def omega_list_agent_reviews(
        request: Request, task_id: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ):
        user, _ = require_account(request)
        try:
            return {
                "reviews": omega.list_agent_reviews(
                    task_id, limit, tenant_id=str(user["user_id"])
                )
            }
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/omega/context/conflicts", status_code=201, tags=["omega"])
    def omega_create_context_conflict(request: Request, payload: OmegaConflictRequest):
        require_admin(request)
        try:
            conflict_data = payload.model_dump()
            conflict_data["source_id"] = "worldcore-admin"
            return omega.create_context_conflict(**conflict_data)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/omega/context/conflicts", tags=["omega"])
    def omega_list_context_conflicts(request: Request, status: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        require_admin(request)
        try:
            return {"conflicts": omega.list_context_conflicts(status, limit)}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/omega/context/conflicts/{conflict_id}/resolve", tags=["omega"])
    def omega_resolve_context_conflict(conflict_id: str, payload: OmegaConflictResolution, request: Request):
        require_admin(request)
        try:
            return omega.resolve_context_conflict(conflict_id, **payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/omega/audit/history", tags=["omega"])
    def omega_audit_history(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        action: str | None = Query(default=None, max_length=160),
        actor: str | None = Query(default=None, max_length=128),
        search: str | None = Query(default=None, max_length=300),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            return omega.audit_history(limit, action, actor, search)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/omega/audit/integrity", tags=["omega"])
    def omega_audit_integrity(request: Request) -> dict[str, object]:
        require_admin(request)
        return omega.audit_integrity()

    @application.get("/omega/agents", tags=["omega"])
    def omega_agents(request: Request):
        require_admin(request)
        from worldcore.agents import list_agents
        return {"agents": list_agents()}

    @application.post("/omega/agents/run", tags=["omega"])
    async def omega_run_agent_batch(request: Request):
        user, _ = require_account(request)
        tenant_id = str(user["user_id"])
        try:
            completed = await omega.run_agent_tasks(tenant_id=tenant_id)
            return {
                "count": len(completed),
                "tasks": [
                    {"task_id": task.task_id, "agent_id": task.agent_id,
                     "state": task.state.value, "result": task.result, "error": task.error}
                    for task in completed
                ],
            }
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows", status_code=201, tags=["omega"])
    def omega_create_workflow(request: Request, payload: OmegaWorkflowCreate):
        user, _ = require_account(request)
        try:
            return omega.create_agent_workflow(
                payload.objective, payload.max_attempts,
                tenant_id=str(user["user_id"]),
            )
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/omega/workflows", tags=["omega"])
    def omega_list_workflows(
        request: Request, limit: int = Query(default=100, ge=1, le=500)
    ):
        user, _ = require_account(request)
        return {
            "workflows": omega.list_agent_workflows(
                limit, tenant_id=str(user["user_id"])
            )
        }

    @application.get("/omega/workflows/{workflow_id}", tags=["omega"])
    def omega_get_workflow(workflow_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return omega.get_agent_workflow(
                workflow_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/approve", tags=["omega"])
    def omega_approve_workflow(
        workflow_id: str, payload: OmegaWorkflowApproval, request: Request
    ):
        user, _ = require_account(request)
        try:
            # Audit identity must come from the authenticated session, not request JSON.
            return omega.approve_agent_workflow(
                workflow_id, str(user["user_id"]), tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/dispatch", tags=["omega"])
    async def omega_dispatch_workflow(workflow_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return await omega.dispatch_agent_workflow(
                workflow_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/reconcile", tags=["omega"])
    def omega_reconcile_workflow(workflow_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return omega.reconcile_agent_workflow(
                workflow_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/steps/{step_id}/review", tags=["omega"])
    def omega_review_workflow_step(
        workflow_id: str, step_id: str, payload: OmegaWorkflowReview,
        request: Request,
    ):
        user, _ = require_account(request)
        try:
            return omega.review_agent_workflow_step(
                workflow_id, step_id, **{**payload.model_dump(), "reviewer": str(user["user_id"])},
                tenant_id=str(user["user_id"]),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/steps/{step_id}/retry", tags=["omega"])
    def omega_retry_workflow_step(
        workflow_id: str, step_id: str, request: Request
    ):
        user, _ = require_account(request)
        try:
            return omega.retry_agent_workflow_step(
                workflow_id, step_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/pause", tags=["omega"])
    def omega_pause_workflow(
        workflow_id: str, payload: OmegaWorkflowPause, request: Request
    ):
        user, _ = require_account(request)
        try:
            return omega.pause_agent_workflow(
                workflow_id, payload.description, payload.severity,
                tenant_id=str(user["user_id"]),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/resume", tags=["omega"])
    def omega_resume_workflow(workflow_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return omega.resume_agent_workflow(
                workflow_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/omega/workflows/{workflow_id}/cancel", tags=["omega"])
    def omega_cancel_workflow(workflow_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return omega.cancel_agent_workflow(
                workflow_id, tenant_id=str(user["user_id"])
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/omega/status", tags=["omega"])
    def omega_status(request: Request) -> dict[str, object]:
        """Return the central OMEGA status scoped to the authenticated account."""
        user, _ = require_account(request)
        return omega.status(tenant_id=str(user["user_id"]))

    @application.post("/omega/modules/{module_id}/enable", tags=["omega"])
    def omega_enable_module(module_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.enable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"authority": "omega", "module_id": item.module_id, "state": item.state.value}

    @application.post("/omega/modules/{module_id}/disable", tags=["omega"])
    def omega_disable_module(module_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.disable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"authority": "omega", "module_id": item.module_id, "state": item.state.value}

    @application.get("/kernel/config", tags=["kernel"])
    def list_kernel_config(request: Request) -> dict[str, object]:
        require_admin(request)
        return {"settings": kernel.config.list()}

    @application.get("/kernel/config/{key}", tags=["kernel"])
    def get_kernel_config(key: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            setting = kernel.config.get(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if setting is None:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return setting

    @application.put("/kernel/config/{key}", tags=["kernel"])
    def set_kernel_config(key: str, payload: KernelConfigUpdate, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            return kernel.config.set(key, payload.value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/kernel/config/{key}", tags=["kernel"])
    def delete_kernel_config(key: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            deleted = kernel.config.delete(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return {"key": key, "deleted": True}

    @application.get("/kernel/status", tags=["kernel"])
    def kernel_status(request: Request) -> dict[str, object]:
        require_admin(request)
        modules = [
            item for item in kernel.list_modules()
            if item.module_id != application.state.ai_runtime_module_id
        ]
        return {
            "status": "ready",
            "modules_total": len(modules),
            "modules_enabled": sum(item.state is ModuleState.ENABLED for item in modules),
            "capability_grants": sum(
                len(values) for module_id, values in kernel.list_capabilities().items()
                if module_id != application.state.ai_runtime_module_id
            ),
            "event_subscribers": kernel.events.subscriber_count(),
            "persistence": "sqlite",
            "execution": "metadata-only",
        }

    @application.get("/kernel/modules", tags=["kernel"])
    def list_kernel_modules(request: Request) -> dict[str, list[dict[str, object]]]:
        require_admin(request)
        return {
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                }
                for item in kernel.list_modules()
                if item.module_id != application.state.ai_runtime_module_id
            ]
        }

    @application.post("/kernel/modules", status_code=201, tags=["kernel"])
    def register_kernel_module(payload: KernelModuleCreate, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.register_module(
                payload.module_id, payload.version, tuple(payload.dependencies)
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "module_id": item.module_id,
            "version": item.version,
            "state": item.state.value,
            "dependencies": list(item.dependencies),
        }

    @application.post("/kernel/modules/{module_id}/enable", tags=["kernel"])
    def enable_kernel_module(module_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.enable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.post("/kernel/modules/{module_id}/disable", tags=["kernel"])
    def disable_kernel_module(module_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.disable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.get("/kernel/audit", tags=["kernel"])
    def list_kernel_audit(request: Request, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        require_admin(request)
        return {"entries": kernel.list_audit(limit)}

    @application.get("/kernel/audit/integrity", tags=["kernel"])
    def kernel_audit_integrity(request: Request) -> dict[str, object]:
        require_admin(request)
        return kernel.audit_integrity()

    @application.get("/kernel/events", tags=["kernel"])
    def list_kernel_events(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500)
    ) -> dict[str, object]:
        require_admin(request)
        return {"events": kernel.list_events(limit)}

    @application.delete("/kernel/modules/{module_id}", tags=["kernel"])
    def unregister_kernel_module(module_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            item = omega.unregister_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "unregistered": True}

    @application.get("/kernel/capabilities", tags=["kernel"])
    def list_kernel_capabilities(request: Request, module_id: str | None = None) -> dict[str, object]:
        require_admin(request)
        grants = kernel.list_capabilities(module_id)
        internal_id = application.state.ai_runtime_module_id
        if module_id == internal_id:
            return {"grants": {}}
        grants.pop(internal_id, None)
        return {"grants": grants}

    @application.post("/kernel/modules/{module_id}/capabilities/grant", tags=["kernel"])
    def grant_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest, request: Request
    ) -> dict[str, object]:
        require_admin(request)
        try:
            changed = omega.grant_capability(module_id, payload.capability)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"module_id": module_id, "capability": payload.capability, "granted": True, "changed": changed}

    @application.post("/kernel/modules/{module_id}/capabilities/revoke", tags=["kernel"])
    def revoke_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest, request: Request
    ) -> dict[str, object]:
        require_admin(request)
        try:
            changed = omega.revoke_capability(module_id, payload.capability)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"module_id": module_id, "capability": payload.capability, "revoked": changed}


    @application.get("/organizations/{organization_id}/plugins", tags=["tenant-plugins"])
    def list_tenant_plugins(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"plugins": application.state.tenant_plugin_store.list_plugins(ctx.organization_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins", status_code=201, tags=["tenant-plugins"])
    def register_tenant_plugin(organization_id: str, payload: PluginCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.register(ctx.organization_id, payload.plugin_id, payload.version, payload.description, payload.permissions, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/permissions/grant", tags=["tenant-plugins"])
    def grant_tenant_plugin_permission(organization_id: str, plugin_id: str, payload: PluginPermission, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.grant(ctx.organization_id, plugin_id, payload.permission, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/permissions/revoke", tags=["tenant-plugins"])
    def revoke_tenant_plugin_permission(organization_id: str, plugin_id: str, payload: PluginPermission, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.tenant_plugin_store.revoke(ctx.organization_id, plugin_id, payload.permission, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/plugins/{plugin_id}", tags=["tenant-plugins"])
    def delete_tenant_plugin(organization_id: str, plugin_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            deleted = application.state.tenant_plugin_store.delete(ctx.organization_id, plugin_id, str(user["user_id"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"plugin_id": plugin_id, "deleted": deleted}


    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/packages", status_code=201, tags=["tenant-plugins"])
    def install_tenant_plugin_package(organization_id: str, plugin_id: str, payload: TenantPluginPackageInstall, request: Request):
        import base64
        import binascii
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            package_bytes = base64.b64decode(payload.package_base64, validate=True)
            result = application.state.tenant_plugin_packages.install(ctx.organization_id, plugin_id, package_bytes, payload.expected_sha256, str(user["user_id"]))
            return result
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/{plugin_id}/packages", tags=["tenant-plugins"])
    def list_tenant_plugin_packages(organization_id: str, plugin_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"packages": application.state.tenant_plugin_packages.list_versions(ctx.organization_id, plugin_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/plugins/{plugin_id}/packages/{version}", tags=["tenant-plugins"])
    def uninstall_tenant_plugin_package(organization_id: str, plugin_id: str, version: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return {"plugin_id": plugin_id, "version": version, "uninstalled": application.state.tenant_plugin_packages.uninstall(ctx.organization_id, plugin_id, version, str(user["user_id"]))}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/{plugin_id}/packages/{version}/health", tags=["tenant-plugins"])
    def tenant_plugin_package_health(organization_id: str, plugin_id: str, version: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return application.state.tenant_plugin_packages.health(ctx.organization_id, plugin_id, version)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/plugins/audit", tags=["tenant-plugins"])
    def list_tenant_plugin_audit(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return {"events": application.state.tenant_plugin_store.list_audit(ctx.organization_id, limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/plugins", tags=["plugins"])
    def list_plugins() -> dict[str, list[dict[str, object]]]:
        return {"plugins": application.state.plugin_engine.list_plugins()}

    @application.post("/plugins", status_code=201, tags=["plugins"])
    def register_plugin(payload: PluginCreate) -> dict[str, object]:
        try:
            manifest = PluginManifest(
                plugin_id=payload.plugin_id,
                version=payload.version,
                description=payload.description,
                permissions=tuple(payload.permissions),
            )
            omega.register_plugin(manifest)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return application.state.plugin_engine.get(payload.plugin_id)

    @application.delete("/plugins/{plugin_id}", tags=["plugins"])
    def unregister_plugin(plugin_id: str) -> dict[str, object]:
        try:
            omega.unregister_module(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"plugin_id": plugin_id, "unregistered": True}

    @application.post("/plugins/{plugin_id}/enable", tags=["plugins"])
    def enable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            omega.enable_module(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/disable", tags=["plugins"])
    def disable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            omega.disable_module(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/grant", tags=["plugins"])
    def grant_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            omega.grant_capability(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/revoke", tags=["plugins"])
    def revoke_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            omega.revoke_capability(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/pico/analyze", tags=["pico"])
    def analyze_metric(payload: PicoAnalyzeRequest) -> dict[str, object]:
        try:
            result = analyze_series(
                MetricSeries(
                    metric_id=payload.metric_id,
                    source=payload.source,
                    values=tuple(payload.values),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stored = application.state.pico_store.record_series(
            MetricSeries(
                metric_id=payload.metric_id,
                source=payload.source,
                values=tuple(payload.values),
            )
        )
        return {**result.to_dict(), "persisted_observations": stored}

    @application.get("/pico/metrics", tags=["pico"])
    def list_pico_metrics() -> dict[str, object]:
        return {"metrics": application.state.pico_store.list_metrics()}

    @application.get("/pico/metrics/{metric_id}", tags=["pico"])
    def list_metric_observations(
        metric_id: str, limit: int = Query(default=100, ge=1, le=10_000)
    ) -> dict[str, object]:
        observations = application.state.pico_store.list_observations(metric_id, limit)
        return {"metric_id": metric_id, "observations": observations}

    @application.get("/pico/metrics/{metric_id}/summary", tags=["pico"])
    def summarize_stored_metric(metric_id: str) -> dict[str, object]:
        observations = application.state.pico_store.list_observations(metric_id, 10_000)
        if not observations:
            raise HTTPException(status_code=404, detail="Metric has no stored observations")
        try:
            result = analyze_series(
                MetricSeries(
                    metric_id=metric_id,
                    source=str(observations[-1]["source"]),
                    values=tuple(float(item["value"]) for item in observations),
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {**result.to_dict(), "observation_count": len(observations)}

    @application.delete("/pico/metrics/{metric_id}", tags=["pico"])
    def delete_metric_observations(metric_id: str) -> dict[str, object]:
        try:
            deleted = application.state.pico_store.delete_metric(metric_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "deleted_observations": deleted}

    @application.post("/organizations/{organization_id}/pico/analyze", tags=["tenant-pico"])
    def analyze_tenant_metric(organization_id: str, payload: PicoAnalyzeRequest, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            series = MetricSeries(metric_id=payload.metric_id, source=payload.source, values=tuple(payload.values))
            result = analyze_series(series)
            stored = application.state.pico_store.record_series(series, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {**result.to_dict(), "persisted_observations": stored, "organization_id": organization_id}

    @application.get("/organizations/{organization_id}/pico/metrics", tags=["tenant-pico"])
    def list_tenant_pico_metrics(organization_id: str, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"metrics": application.state.pico_store.list_metrics(tenant_id=context.organization_id)}

    @application.get("/organizations/{organization_id}/pico/metrics/{metric_id}", tags=["tenant-pico"])
    def list_tenant_pico_observations(organization_id: str, metric_id: str, request: Request, limit: int = Query(default=100, ge=1, le=10000)) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            observations = application.state.pico_store.list_observations(metric_id, limit, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "observations": observations}

    @application.delete("/organizations/{organization_id}/pico/metrics/{metric_id}", tags=["tenant-pico"])
    def delete_tenant_pico_metric(organization_id: str, metric_id: str, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            deleted = application.state.pico_store.delete_metric(metric_id, tenant_id=context.organization_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"metric_id": metric_id, "deleted_observations": deleted}

    @application.get("/ai/providers", tags=["ai"])
    def list_ai_providers() -> dict[str, list[str]]:
        return {"providers": list(application.state.ai_orchestrator.available_providers())}

    @application.post("/tasks", status_code=201, tags=["tasks"])
    def create_task(payload: TaskCreate) -> dict[str, object]:
        """Persist a queued task; execution is a separate explicit operation."""
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model
        )

    @application.post("/tasks/{task_id}/run", tags=["tasks"])
    def run_task(task_id: str) -> dict[str, object]:
        """Run one queued task through the shared worker implementation."""
        store = application.state.task_store
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "queued":
            raise HTTPException(status_code=409, detail="Task is not queued")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        kernel.record_event("ai.task.execution_requested", {"task_id": task_id, "provider": task["provider"], "model": task["model"]})
        completed = application.state.task_worker.run_task(task_id)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(
                status_code=502, detail=f"AI task failed: {completed['error']}"
            )
        return completed

    @application.get("/tasks", tags=["tasks"])
    def list_tasks(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        return {"tasks": application.state.task_store.list_tasks(limit=limit)}

    @application.get("/tasks/{task_id}", tags=["tasks"])
    def get_task(task_id: str) -> dict[str, object]:
        task = application.state.task_store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task


    @application.post("/organizations/{organization_id}/tasks", status_code=201, tags=["tenant-tasks"])
    def create_tenant_task(organization_id: str, payload: TaskCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model,
            tenant_id=context.organization_id,
        )

    @application.get("/organizations/{organization_id}/tasks", tags=["tenant-tasks"])
    def list_tenant_tasks(organization_id: str, request: Request, limit: int = Query(default=50, ge=1, le=200)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"tasks": application.state.task_store.list_tasks(limit=limit, tenant_id=context.organization_id)}

    @application.get("/organizations/{organization_id}/tasks/{task_id}", tags=["tenant-tasks"])
    def get_tenant_task(organization_id: str, task_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        task = application.state.task_store.get_task(task_id, tenant_id=context.organization_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task

    @application.post("/organizations/{organization_id}/tasks/{task_id}/run", tags=["tenant-tasks"])
    def run_tenant_task(organization_id: str, task_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        store = application.state.task_store
        task = store.get_task(task_id, tenant_id=context.organization_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "queued":
            raise HTTPException(status_code=409, detail="Task is not queued")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        kernel.record_event("ai.tenant_task.execution_requested", {"task_id": task_id, "organization_id": organization_id})
        completed = application.state.task_worker.run_task(task_id, tenant_id=context.organization_id)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(status_code=502, detail=f"AI task failed: {completed['error']}")
        return completed

    @application.post("/organizations/{organization_id}/intelligence/records", status_code=201, tags=["tenant-intelligence"])
    def create_tenant_intelligence_record(organization_id: str, payload: IntelligenceRecordCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.create_tenant_record(tenant_id=context.organization_id, **payload.model_dump())
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/records", tags=["tenant-intelligence"])
    def list_tenant_intelligence_records(organization_id: str, request: Request, kind: str | None = None, q: str = "", limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"records": application.state.intelligence_store.list_tenant_records(context.organization_id, kind=kind, query=q, limit=limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/records/{record_id}", tags=["tenant-intelligence"])
    def get_tenant_intelligence_record(organization_id: str, record_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        record = application.state.intelligence_store.get_tenant_record(context.organization_id, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Record not found")
        return record

    @application.post("/organizations/{organization_id}/intelligence/graph/links", status_code=201, tags=["tenant-intelligence"])
    def create_tenant_intelligence_link(organization_id: str, payload: IntelligenceLinkCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.link_tenant_records(context.organization_id, **payload.model_dump())
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/graph/links", tags=["tenant-intelligence"])
    def list_tenant_intelligence_links(organization_id: str, request: Request, record_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"links": application.state.intelligence_store.list_tenant_links(context.organization_id, record_id, limit)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


    # Organization-scoped Intelligence endpoints. All access resolves the account
    # session and organization role before reading or mutating tenant-owned data.
    @application.get("/organizations/{organization_id}/intelligence/discover", tags=["tenant-intelligence"])
    def discover_tenant_intelligence(organization_id: str, request: Request, q: str = Query(min_length=1, max_length=300), kind: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"results": application.state.intelligence_store.discover_tenant(ctx.organization_id, q, kind, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/match/{record_id}", tags=["tenant-intelligence"])
    def match_tenant_intelligence(organization_id: str, record_id: str, request: Request, limit: int = Query(default=20, ge=1, le=100)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"matches": application.state.intelligence_store.match_tenant(ctx.organization_id, record_id, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents", status_code=201, tags=["tenant-intelligence"])
    def register_tenant_intelligence_agent(organization_id: str, payload: IntelligenceAgentCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.register_tenant_agent(ctx.organization_id, **payload.model_dump())
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/agents", tags=["tenant-intelligence"])
    def list_tenant_intelligence_agents(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"agents": application.state.intelligence_store.list_tenant_agents(ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents/{agent_id}/enable", tags=["tenant-intelligence"])
    def enable_tenant_intelligence_agent(organization_id: str, agent_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.set_tenant_agent_enabled(ctx.organization_id, agent_id, True)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/agents/{agent_id}/disable", tags=["tenant-intelligence"])
    def disable_tenant_intelligence_agent(organization_id: str, agent_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.set_tenant_agent_enabled(ctx.organization_id, agent_id, False)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/approvals", status_code=201, tags=["tenant-intelligence"])
    def request_tenant_intelligence_approval(organization_id: str, payload: ApprovalCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.request_tenant_approval(ctx.organization_id, payload.action, payload.payload, str(user["user_id"]))
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/approvals", tags=["tenant-intelligence"])
    def list_tenant_intelligence_approvals(organization_id: str, request: Request, status: str | None = None, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        if status not in {None, "pending", "approved", "rejected"}: raise HTTPException(status_code=422, detail="Invalid approval status")
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"approvals": application.state.intelligence_store.list_tenant_approvals(ctx.organization_id, status, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/approvals/{approval_id}/decision", tags=["tenant-intelligence"])
    def decide_tenant_intelligence_approval(organization_id: str, approval_id: str, payload: ApprovalDecision, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
            return application.state.intelligence_store.decide_tenant_approval(ctx.organization_id, approval_id, payload.decision, str(user["user_id"]), payload.note)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/events", status_code=201, tags=["tenant-intelligence"])
    def record_tenant_intelligence_event(organization_id: str, payload: IntelligenceEventCreate, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_store.record_tenant_event(ctx.organization_id, payload.event_type, payload.subject, payload.details)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/events", tags=["tenant-intelligence"])
    def list_tenant_intelligence_events(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"events": application.state.intelligence_store.list_tenant_events(ctx.organization_id, limit)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/intelligence/import/csv", status_code=201, tags=["tenant-intelligence"])
    def import_tenant_intelligence_csv(organization_id: str, payload: IntelligenceCSVImport, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
            return application.state.intelligence_io.import_csv(application.state.intelligence_store, **payload.model_dump(), tenant_id=ctx.organization_id)
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/sources", tags=["tenant-intelligence"])
    def list_tenant_intelligence_sources(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"sources": application.state.intelligence_io.list_sources(ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/imports", tags=["tenant-intelligence"])
    def list_tenant_intelligence_imports(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            return {"imports": application.state.intelligence_io.list_imports(limit, ctx.organization_id)}
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/intelligence/export.csv", tags=["tenant-intelligence"])
    def export_tenant_intelligence_csv(organization_id: str, request: Request, limit: int = Query(default=500, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
            records = application.state.intelligence_store.list_tenant_records(ctx.organization_id, limit=limit)
            content = application.state.intelligence_io.export_csv(records)
            return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=worldcore-intelligence.csv"})
        except PermissionError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/intelligence/records", status_code=201, tags=["intelligence-data"])
    def create_intelligence_record(payload: IntelligenceRecordCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.create_record(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/records", tags=["intelligence-data"])
    def list_intelligence_records(kind: str | None = None, q: str = "", limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        try:
            return {"records": application.state.intelligence_store.list_records(kind=kind, query=q, limit=limit)}
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/records/{record_id}", tags=["intelligence-data"])
    def get_intelligence_record(record_id: str) -> dict[str, object]:
        item = application.state.intelligence_store.get_record(record_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Record not found")
        return item

    @application.post("/intelligence/graph/links", status_code=201, tags=["knowledge-graph"])
    def create_intelligence_link(payload: IntelligenceLinkCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.link_records(**payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/graph/links", tags=["knowledge-graph"])
    def list_intelligence_links(record_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"links": application.state.intelligence_store.list_links(record_id, limit)}

    @application.get("/intelligence/discover", tags=["discovery"])
    def discover_intelligence(q: str = Query(min_length=1, max_length=300), kind: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"results": application.state.intelligence_store.discover(q, kind, limit)}

    @application.get("/intelligence/match/{record_id}", tags=["matching"])
    def match_intelligence_record(record_id: str, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, object]:
        try:
            return {"matches": application.state.intelligence_store.match(record_id, limit)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/intelligence/agents", status_code=201, tags=["agents"])
    def register_intelligence_agent(payload: IntelligenceAgentCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.register_agent(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/agents", tags=["agents"])
    def list_intelligence_agents() -> dict[str, object]:
        return {"agents": application.state.intelligence_store.list_agents()}

    @application.post("/intelligence/agents/{agent_id}/enable", tags=["agents"])
    def enable_intelligence_agent(agent_id: str) -> dict[str, object]:
        try:
            return application.state.intelligence_store.set_agent_enabled(agent_id, True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/intelligence/agents/{agent_id}/disable", tags=["agents"])
    def disable_intelligence_agent(agent_id: str) -> dict[str, object]:
        try:
            return application.state.intelligence_store.set_agent_enabled(agent_id, False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/intelligence/approvals", status_code=201, tags=["approvals"])
    def request_intelligence_approval(payload: ApprovalCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.request_approval(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/approvals", tags=["approvals"])
    def list_intelligence_approvals(status: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        if status not in {None, "pending", "approved", "rejected"}:
            raise HTTPException(status_code=422, detail="Invalid approval status")
        return {"approvals": application.state.intelligence_store.list_approvals(status, limit)}

    @application.post("/intelligence/approvals/{approval_id}/decision", tags=["approvals"])
    def decide_intelligence_approval(approval_id: str, payload: ApprovalDecision) -> dict[str, object]:
        try:
            return application.state.intelligence_store.decide_approval(approval_id, **payload.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.post("/intelligence/events", status_code=201, tags=["monitoring"])
    def record_intelligence_event(payload: IntelligenceEventCreate) -> dict[str, object]:
        try:
            return application.state.intelligence_store.record_event(**payload.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/events", tags=["monitoring"])
    def list_intelligence_events(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"events": application.state.intelligence_store.list_events(limit)}

    @application.post("/intelligence/import/csv", status_code=201, tags=["data-sources"])
    def import_intelligence_csv(payload: IntelligenceCSVImport) -> dict[str, object]:
        try:
            return application.state.intelligence_io.import_csv(
                application.state.intelligence_store, **payload.model_dump()
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/intelligence/sources", tags=["data-sources"])
    def list_intelligence_sources() -> dict[str, object]:
        return {"sources": application.state.intelligence_io.list_sources()}

    @application.get("/intelligence/imports", tags=["data-sources"])
    def list_intelligence_imports(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"imports": application.state.intelligence_io.list_imports(limit)}

    @application.get("/intelligence/export.csv", tags=["data-sources"])
    def export_intelligence_csv(limit: int = Query(default=500, ge=1, le=500)) -> Response:
        records = application.state.intelligence_store.list_records(limit=limit)
        content = application.state.intelligence_io.export_csv(records)
        return Response(
            content=content, media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=worldcore-intelligence.csv"},
        )

    def require_account(request: Request) -> tuple[dict[str, object], str]:
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(status_code=401, detail="Account bearer session required",
                                headers={"WWW-Authenticate": "Bearer"})
        user = application.state.auth_service.authenticate(token.strip())
        if user is None:
            raise HTTPException(status_code=401, detail="Account session is invalid or expired",
                                headers={"WWW-Authenticate": "Bearer"})
        return user, token.strip()


    def require_admin(request: Request) -> None:
        """Fail closed for global OMEGA/kernel administration unless an admin token is configured."""
        if not admin_token:
            raise HTTPException(
                status_code=503,
                detail="Global administration is disabled; configure WORLDCORE_API_TOKEN",
            )
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied, f"Bearer {admin_token}"):
            raise HTTPException(status_code=403, detail="Global administrator token required")


    def require_jurisdiction_role(user_id: str, *roles: str) -> str:
        try:
            return application.state.jurisdiction_access.require(user_id, *roles)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Active account required") from exc

    def dispatch_jurisdiction_access_audit() -> dict[str, int]:
        access = application.state.jurisdiction_access
        return access.dispatch_audit_events(
            lambda name, payload: kernel.record_event(
                name, payload, actor_id=str(payload["actor_id"]),
                event_id=str(payload["audit_event_id"]),
            )
        )

    def dispatch_jurisdiction_audit() -> dict[str, object]:
        governance = application.state.jurisdiction_rule_governance
        try:
            return governance.dispatch_audit_events(
                lambda name, payload: kernel.record_event(
                    name, payload, actor_id=str(payload["actor_id"]),
                    event_id=str(payload["audit_event_id"]),
                )
            )
        except Exception:
            return {
                "delivered": 0,
                "remaining": len(governance.pending_audit_events()),
                "delivery_pending": True,
            }

    @application.post("/jurisdiction/governance/proposals", status_code=201, tags=["jurisdiction-governance"])
    def propose_jurisdiction_rule(payload: JurisdictionRulePayload, request: Request):
        user, _ = require_account(request)
        rule = JurisdictionRule(**payload.model_dump())
        try:
            proposal = application.state.jurisdiction_rule_governance.propose(
                rule, proposer=str(user["user_id"])
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Proposal conflicts with an existing submission") from exc
        return {
            "proposal": proposal,
            "audit_dispatch": dispatch_jurisdiction_audit(),
        }

    @application.get("/jurisdiction/governance/proposals/{proposal_id}", tags=["jurisdiction-governance"])
    def get_jurisdiction_proposal(proposal_id: str, request: Request):
        user, _ = require_account(request)
        proposal = application.state.jurisdiction_rule_governance.get(proposal_id)
        if proposal is None:
            raise HTTPException(status_code=404, detail="Proposal not found")
        role = application.state.jurisdiction_access.role(str(user["user_id"]))
        if str(user["user_id"]) != proposal["proposer"] and role not in {"global_admin", "reviewer", "auditor"}:
            raise HTTPException(status_code=404, detail="Proposal not found")
        return proposal

    @application.post("/jurisdiction/governance/proposals/{proposal_id}/decision", tags=["jurisdiction-governance"])
    def decide_jurisdiction_proposal(
        proposal_id: str, payload: JurisdictionReviewDecision, request: Request
    ):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        try:
            result = application.state.jurisdiction_rule_governance.approve(
                proposal_id, approver=str(user["user_id"]),
                decision=payload.decision, comment=payload.comment,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Proposal not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "proposal": result,
            "audit_dispatch": dispatch_jurisdiction_audit(),
        }


    @application.get("/jurisdiction/governance/roles", tags=["jurisdiction-governance"])
    def list_jurisdiction_roles(request: Request):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin")
        return {"roles": application.state.jurisdiction_access.list_roles()}

    @application.post("/jurisdiction/governance/roles", status_code=201, tags=["jurisdiction-governance"])
    def grant_jurisdiction_role(payload: JurisdictionRoleGrant, request: Request):
        user, _ = require_account(request)
        actor_id = str(user["user_id"])
        require_jurisdiction_role(actor_id, "global_admin")
        try:
            result = application.state.jurisdiction_access.grant(
                actor_id=actor_id, subject_user_id=payload.user_id, role=payload.role
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            audit = dispatch_jurisdiction_access_audit()
        except Exception:
            audit = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"role": result, "audit_dispatch": audit}

    @application.delete("/jurisdiction/governance/roles/{subject_user_id}", tags=["jurisdiction-governance"])
    def revoke_jurisdiction_role(subject_user_id: str, request: Request):
        user, _ = require_account(request)
        actor_id = str(user["user_id"])
        require_jurisdiction_role(actor_id, "global_admin")
        try:
            previous = application.state.jurisdiction_access.role(subject_user_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Global role not found")
        if previous is None:
            raise HTTPException(status_code=404, detail="Global role not found")
        try:
            removed = application.state.jurisdiction_access.revoke(
                actor_id=actor_id, subject_user_id=subject_user_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        try:
            audit = dispatch_jurisdiction_access_audit()
        except Exception:
            audit = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"revoked": removed, "audit_dispatch": audit}

    @application.get("/jurisdiction/governance/review-schedule", tags=["jurisdiction-governance"])
    def jurisdiction_review_schedule(request: Request, window_days: int = Query(default=30, ge=0, le=365)):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        return application.state.jurisdiction_rule_registry.review_schedule(window_days=window_days)

    @application.post("/jurisdiction/governance/audit/dispatch", tags=["jurisdiction-governance"])
    def dispatch_pending_jurisdiction_audit(request: Request):
        user, _ = require_account(request)
        require_jurisdiction_role(str(user["user_id"]), "global_admin", "reviewer")
        governance_result = dispatch_jurisdiction_audit()
        try:
            role_result = dispatch_jurisdiction_access_audit()
        except Exception:
            role_result = {"delivered": 0, "remaining": len(application.state.jurisdiction_access.pending_audit_events())}
        return {"governance": governance_result, "global_roles": role_result}

    def check_auth_rate(request: Request) -> None:
        client_host = request.client.host if request.client else "unknown"
        if not application.state.auth_rate_limiter.allow(client_host):
            raise HTTPException(status_code=429, detail="Too many authentication attempts; try again later")

    @application.post("/auth/register", status_code=201, tags=["account"])
    def register_account(payload: AuthRegister, request: Request) -> dict[str, object]:
        check_auth_rate(request)
        try:
            return application.state.auth_service.register(**payload.model_dump())
        except ValueError as exc:
            status_code = 409 if "already exists" in str(exc) else 422
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc

    @application.post("/auth/login", tags=["account"])
    def login_account(payload: AuthLogin, request: Request) -> dict[str, object]:
        check_auth_rate(request)
        logged_in = application.state.auth_service.login(**payload.model_dump())
        if logged_in is None:
            raise HTTPException(status_code=401, detail="Invalid email or password")
        user, token = logged_in
        return {
            "user": user,
            "access_token": token,
            "token_type": "bearer",
            "expires_in": application.state.auth_service.sessions.lifetime_seconds,
        }

    @application.get("/auth/me", tags=["account"])
    def get_current_account(request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        return user

    @application.post("/auth/logout", tags=["account"])
    def logout_account(request: Request) -> dict[str, bool]:
        _, token = require_account(request)
        return {"logged_out": application.state.auth_service.logout(token)}

    @application.patch("/auth/profile", tags=["account"])
    def update_account_profile(payload: AuthProfileUpdate, request: Request) -> dict[str, object]:
        user, _ = require_account(request)
        updated = application.state.auth_service.update_display_name(
            str(user["user_id"]), payload.display_name
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="Account not found")
        return updated



    @application.post("/commerce/account", status_code=201, tags=["commerce"])
    def create_person_commerce_account(payload: CommerceAccountCreate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.commerce_account_store.create_account(
                principal_type="person", principal_id=str(user["user_id"]),
                **payload.model_dump(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=409 if "already exists" in str(exc) else 422,
                                detail=str(exc)) from exc

    @application.get("/commerce/account", tags=["commerce"])
    def get_person_commerce_account(request: Request):
        user, _ = require_account(request)
        account = application.state.commerce_account_store.get_by_principal(
            "person", str(user["user_id"])
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        return account

    @application.patch("/commerce/account", tags=["commerce"])
    def update_person_commerce_account(payload: CommerceAccountUpdate, request: Request):
        user, _ = require_account(request)
        account = application.state.commerce_account_store.get_by_principal(
            "person", str(user["user_id"])
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        try:
            return application.state.commerce_account_store.update_preferences(
                account["customer_id"], **payload.model_dump(exclude_unset=True)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/commerce-account",
                      status_code=201, tags=["commerce"])
    def create_business_commerce_account(organization_id: str, payload: CommerceAccountCreate,
                                         request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "admin"
            )
            return application.state.commerce_account_store.create_account(
                principal_type="business", principal_id=organization_id,
                **payload.model_dump(),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409 if "already exists" in str(exc) else 422,
                                detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/commerce-account", tags=["commerce"])
    def get_business_commerce_account(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "viewer"
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        account = application.state.commerce_account_store.get_by_principal(
            "business", organization_id
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        return account

    @application.patch("/organizations/{organization_id}/commerce-account", tags=["commerce"])
    def update_business_commerce_account(organization_id: str, payload: CommerceAccountUpdate,
                                         request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(
                organization_id, str(user["user_id"]), "admin"
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        account = application.state.commerce_account_store.get_by_principal(
            "business", organization_id
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Commerce account not found")
        try:
            return application.state.commerce_account_store.update_preferences(
                account["customer_id"], **payload.model_dump(exclude_unset=True)
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations", status_code=201, tags=["organizations"])
    def create_organization(payload: OrganizationCreate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.create(payload.name, str(user["user_id"]))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations", tags=["organizations"])
    def list_my_organizations(request: Request):
        user, _ = require_account(request)
        return {"organizations": application.state.organization_store.list_organizations(str(user["user_id"]))}

    @application.get("/organizations/{organization_id}/members", tags=["organizations"])
    def list_organization_members(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"members": application.state.organization_store.list_members(organization_id)}

    @application.post("/organizations/{organization_id}/invitations", status_code=201, tags=["organizations"])
    def invite_organization_member(organization_id: str, payload: OrganizationInvite, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.invite(organization_id, str(user["user_id"]), payload.email, payload.role)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/organizations/invitations/accept", tags=["organizations"])
    def accept_organization_invitation(payload: InvitationAccept, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.accept(payload.token, str(user["user_id"]), str(user["email"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.patch("/organizations/{organization_id}/members/{target_user_id}", tags=["organizations"])
    def change_organization_member_role(organization_id: str, target_user_id: str, payload: OrganizationRoleUpdate, request: Request):
        user, _ = require_account(request)
        try:
            return application.state.organization_access.change_role(organization_id, str(user["user_id"]), target_user_id, payload.role)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.delete("/organizations/{organization_id}/members/{target_user_id}", tags=["organizations"])
    def remove_organization_member(organization_id: str, target_user_id: str, request: Request):
        user, _ = require_account(request)
        try:
            return {"removed": application.state.organization_access.remove(organization_id, str(user["user_id"]), target_user_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/audit", tags=["organizations"])
    def organization_audit(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            application.state.organization_access.require(organization_id, str(user["user_id"]), "admin")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"events": application.state.organization_access.history(organization_id, limit)}


    @application.get("/ai/orchestrator/subfunctions", tags=["ai-orchestrator"])
    def list_ai_orchestrator_subfunctions(request: Request, domain: str | None = None):
        require_account(request)
        items = application.state.ai_central_coordination.list_subfunctions(domain=domain)
        return {"items": items, "total": len(items)}

    @application.get("/ai/orchestrator/subfunctions/status", tags=["ai-orchestrator"])
    def ai_orchestrator_subfunctions_status(request: Request):
        require_account(request)
        return application.state.ai_central_coordination.status()

    @application.get("/ai/orchestrator/evidence", tags=["ai-orchestrator"])
    def list_ai_orchestrator_evidence(request: Request, limit: int = 100):
        user, _ = require_account(request)
        try:
            return {
                "items": application.state.ai_central_coordination.evidence_store.list(
                    tenant_id=str(user["user_id"]), limit=limit
                ),
                "integrity": application.state.ai_central_coordination.evidence_store.verify(),
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/ai/orchestrator/subfunctions/{subfunction_id}/execute", tags=["ai-orchestrator"])
    def execute_ai_orchestrator_subfunction(
        subfunction_id: str, payload: dict[str, object], request: Request
    ):
        user, _ = require_account(request)
        action = payload.get("action")
        data = payload.get("payload", {})
        if not isinstance(action, str) or not isinstance(data, dict):
            raise HTTPException(status_code=422, detail="action and object payload are required")
        # Tenant identity is derived from the authenticated session, never trusted
        # from caller-controlled JSON.
        data = dict(data)
        # Evidence and every tenant-owned operation use the authenticated account.
        data["tenant_id"] = str(user["user_id"])
        try:
            sequence = int(subfunction_id.rsplit(".", 1)[-1])
        except (AttributeError, ValueError):
            sequence = 0
        if 401 <= sequence <= 450:
            if action == "approve":
                data["approved_by"] = str(user["user_id"])
            if action == "review_step":
                data["reviewer"] = str(user["user_id"])
        try:
            kernel.require_capability(
                application.state.ai_runtime_module_id,
                application.state.ai_runtime_capability,
            )
            return application.state.ai_central_coordination.execute(
                subfunction_id, action=action, payload=data
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        except UnknownSubfunction as exc:
            raise HTTPException(status_code=404, detail="Unknown AI Orchestrator subfunction") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="AI Orchestrator resource not found") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/ai/orchestrator/subfunctions/{subfunction_id}/execute-async", tags=["ai-orchestrator"])
    async def execute_ai_orchestrator_subfunction_async(
        subfunction_id: str, payload: dict[str, object], request: Request
    ):
        user, _ = require_account(request)
        action = payload.get("action")
        data = payload.get("payload", {})
        if not isinstance(action, str) or not isinstance(data, dict):
            raise HTTPException(status_code=422, detail="action and object payload are required")
        try:
            sequence = int(subfunction_id.rsplit(".", 1)[-1])
        except (AttributeError, ValueError):
            sequence = 0
        if not (251 <= sequence <= 300 or 401 <= sequence <= 450):
            raise HTTPException(
                status_code=422,
                detail="Async execution is reserved for agent and workflow subfunctions",
            )
        data = dict(data)
        data["tenant_id"] = str(user["user_id"])
        # Keep audit actors tied to the authenticated session in both sync and async paths.
        if 401 <= sequence <= 450:
            if action == "approve":
                data["approved_by"] = str(user["user_id"])
            if action == "review_step":
                data["reviewer"] = str(user["user_id"])
        try:
            kernel.require_capability(
                application.state.ai_runtime_module_id,
                application.state.ai_runtime_capability,
            )
            return await application.state.ai_central_coordination.execute_async(
                subfunction_id, action=action, payload=data
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail="AI runtime execution is not authorized") from exc
        except UnknownSubfunction as exc:
            raise HTTPException(status_code=404, detail="Unknown AI Orchestrator subfunction") from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="AI Orchestrator resource not found") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    return application


app = create_app()
