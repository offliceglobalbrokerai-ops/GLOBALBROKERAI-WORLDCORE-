"""Local-first WORLDCORE HTTP API."""

import hashlib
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
from worldcore.ai.providers import OllamaProvider
from worldcore.ai.worker import TaskWorker
from worldcore.database import TaskStore
from worldcore.entitlements import feature_catalogue, trusted_premium_grants
from worldcore.intelligence import IntelligenceStore
from worldcore.intelligence_io import IntelligenceIO
from worldcore.kernel import Kernel, ModuleState
from worldcore.omniogen.missions import MissionAuthorization, MissionCreate, MissionStore, create_mission_router
from worldcore.omniogen.impact import ImpactDecision, ImpactPlan, ImpactPreview, ImpactApprovalStore
from worldcore.pico import MetricSeries, analyze_series
from worldcore.pico.store import PicoStore
from worldcore.plugins import PluginEngine, PluginManifest
from worldcore.plugins.tenant_store import TenantPluginStore
from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.sandbox import PluginProcessSupervisor, SandboxUnavailableError
from worldcore.plugins.tenant_runtime_policy import TenantPluginRuntimePolicy
from worldcore.organizations import OrganizationStore
from worldcore.commerce_accounts import CommerceAccountStore
from worldcore.organization_access import OrganizationAccessService
from worldcore.tenant_access import TenantAccessService
from worldcore.jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry
from worldcore.jurisdiction_governance import JurisdictionRuleGovernance
from worldcore.jurisdiction_access import JurisdictionAccessControl


def normalize_impact_plan(payload: ImpactPlan) -> ImpactPlan:
    """Bind AI task approvals to the exact prompt without persisting prompt text in preview evidence."""
    if payload.action != "ai.task.execute":
        return payload
    task_prompt = payload.context.get("task_prompt")
    if not isinstance(task_prompt, str) or not task_prompt.strip():
        raise HTTPException(status_code=422, detail="AI task Impact Preview requires the exact task prompt")
    if len(task_prompt.encode("utf-8")) > 60_000:
        raise HTTPException(status_code=422, detail="AI task prompt exceeds the 60000-byte Impact Preview context limit")
    context = dict(payload.context)
    context.pop("task_prompt", None)
    context["prompt_sha256"] = hashlib.sha256(task_prompt.strip().encode("utf-8")).hexdigest()
    provider_name = payload.target.partition(":")[0].strip().lower()
    is_local_provider = (
        provider_name in {"ollama", "local"} or provider_name.endswith("-local")
    )
    return ImpactPlan(**{
        **payload.dict(),
        "context": context,
        "external_side_effect": not is_local_provider,
    })


class TaskCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=100_000)
    provider: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    mission_contract_id: str | None = Field(default=None, min_length=1, max_length=64)
    impact_approval_id: str | None = Field(default=None, min_length=1, max_length=64)


class TaskRetry(BaseModel):
    impact_approval_id: str | None = Field(default=None, min_length=1, max_length=64)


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
    permissions: list[str] = Field(default_factory=list, max_length=50)


class PluginPermission(BaseModel):
    permission: str = Field(min_length=1, max_length=100)


class PluginAuthorizationRequest(BaseModel):
    mission_id: str = Field(min_length=1, max_length=64)
    permission: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=200)
    steps: int = Field(default=1, ge=1, le=1000)
    cost_units: int = Field(default=0, ge=0, le=1_000_000)
    impact_units: int = Field(default=0, ge=0, le=1_000_000)


class TenantPluginPackageInstall(BaseModel):
    package_base64: str = Field(min_length=1, max_length=7_000_000)
    expected_sha256: str = Field(min_length=64, max_length=64)


class TenantPluginMissionCreate(MissionCreate):
    pass


class TenantPluginExecute(BaseModel):
    mission_id: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=100)
    permission: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=200)
    payload: dict[str, object] = Field(default_factory=dict)


class PicoAnalyzeRequest(BaseModel):
    metric_id: str = Field(min_length=1, max_length=200)
    source: str = Field(min_length=1, max_length=200)
    values: list[float] = Field(min_length=1, max_length=10_000)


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
    capabilities: list[str] = Field(default_factory=list, max_length=50)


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
    dependencies: list[str] = Field(default_factory=list, max_length=50)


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
        if (admin_token or read_token) and request.url.path != "/health" and request.url.path != "/organizations" and not request.url.path.startswith(("/auth/", "/organizations/", "/commerce/", "/jurisdiction/")):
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
    application.state.pico_store = PicoStore(database_path)
    application.state.intelligence_store = IntelligenceStore(database_path)
    application.state.intelligence_io = IntelligenceIO(database_path)
    application.state.ai_orchestrator = orchestrator
    kernel = Kernel(database_path)
    runtime_module_id = "worldcore.ai-runtime"
    runtime_capability = "ai.execute"
    if kernel.registry.get(runtime_module_id) is None:
        kernel.register_module(runtime_module_id, "1.0.0")
    runtime_entry = kernel.registry.get(runtime_module_id)
    if runtime_entry is not None and runtime_entry.state is not ModuleState.ENABLED:
        kernel.enable_module(runtime_module_id)
    if runtime_capability not in kernel.list_capabilities(runtime_module_id).get(runtime_module_id, []):
        kernel.grant_capability(runtime_module_id, runtime_capability)
    application.state.ai_runtime_module_id = runtime_module_id
    application.state.ai_runtime_capability = runtime_capability
    application.state.kernel = kernel
    application.state.mission_store = MissionStore(database_path)
    application.state.impact_approval_store = ImpactApprovalStore(database_path)
    application.include_router(create_mission_router(database_path, kernel, application.state.mission_store))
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

    @application.get("/entitlements", tags=["system"])
    def get_entitlements() -> dict[str, object]:
        """Expose the permanent Free Core and optional Premium feature catalogue."""
        return feature_catalogue(trusted_premium_grants())

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Return process health without contacting external services."""
        return {"status": "ok", "service": "worldcore"}

    @application.get("/kernel/health", tags=["kernel"])
    def kernel_health() -> dict[str, object]:
        return kernel.health.report()

    @application.get("/kernel/config", tags=["kernel"])
    def list_kernel_config() -> dict[str, object]:
        return {"settings": kernel.config.list()}

    @application.get("/kernel/config/{key}", tags=["kernel"])
    def get_kernel_config(key: str) -> dict[str, object]:
        try:
            setting = kernel.config.get(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if setting is None:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return setting

    @application.put("/kernel/config/{key}", tags=["kernel"])
    def set_kernel_config(key: str, payload: KernelConfigUpdate) -> dict[str, object]:
        try:
            return kernel.config.set(key, payload.value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.delete("/kernel/config/{key}", tags=["kernel"])
    def delete_kernel_config(key: str) -> dict[str, object]:
        try:
            deleted = kernel.config.delete(key)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Configuration key not found")
        return {"key": key, "deleted": True}

    @application.get("/kernel/status", tags=["kernel"])
    def kernel_status() -> dict[str, object]:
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
    def list_kernel_modules() -> dict[str, list[dict[str, object]]]:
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
    def register_kernel_module(payload: KernelModuleCreate) -> dict[str, object]:
        try:
            item = kernel.register_module(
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
    def enable_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.enable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.post("/kernel/modules/{module_id}/disable", tags=["kernel"])
    def disable_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.disable_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "state": item.state.value}

    @application.get("/kernel/audit", tags=["kernel"])
    def list_kernel_audit(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, object]:
        return {"entries": kernel.list_audit(limit)}

    @application.get("/kernel/audit/integrity", tags=["kernel"])
    def kernel_audit_integrity() -> dict[str, object]:
        return kernel.audit_integrity()

    @application.get("/kernel/events", tags=["kernel"])
    def list_kernel_events(
        limit: int = Query(default=100, ge=1, le=500)
    ) -> dict[str, object]:
        return {"events": kernel.list_events(limit)}

    @application.delete("/kernel/modules/{module_id}", tags=["kernel"])
    def unregister_kernel_module(module_id: str) -> dict[str, object]:
        try:
            item = kernel.unregister_module(module_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"module_id": item.module_id, "unregistered": True}

    @application.get("/kernel/capabilities", tags=["kernel"])
    def list_kernel_capabilities(module_id: str | None = None) -> dict[str, object]:
        grants = kernel.list_capabilities(module_id)
        internal_id = application.state.ai_runtime_module_id
        if module_id == internal_id:
            return {"grants": {}}
        grants.pop(internal_id, None)
        return {"grants": grants}

    @application.post("/kernel/modules/{module_id}/capabilities/grant", tags=["kernel"])
    def grant_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest
    ) -> dict[str, object]:
        try:
            changed = kernel.grant_capability(module_id, payload.capability)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Module not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"module_id": module_id, "capability": payload.capability, "granted": True, "changed": changed}

    @application.post("/kernel/modules/{module_id}/capabilities/revoke", tags=["kernel"])
    def revoke_kernel_capability(
        module_id: str, payload: KernelCapabilityRequest
    ) -> dict[str, object]:
        try:
            changed = kernel.revoke_capability(module_id, payload.capability)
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

    @application.post("/organizations/{organization_id}/missions", status_code=201, tags=["tenant-plugins"])
    def create_tenant_plugin_mission(
        organization_id: str, payload: TenantPluginMissionCreate, request: Request
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "member"
            )
            if payload.module_id not in {
                item["plugin_id"]
                for item in application.state.tenant_plugin_store.list_plugins(ctx.organization_id)
            }:
                raise HTTPException(status_code=404, detail="Organization plugin not found")
            declaration = application.state.tenant_plugin_store.get(
                ctx.organization_id, payload.module_id
            )
            missing = sorted(
                set(payload.capabilities) - set(declaration["permissions"])
            )
            ungranted = sorted(
                set(payload.capabilities) - set(declaration["granted_permissions"])
            )
            if missing or ungranted:
                raise HTTPException(
                    status_code=403,
                    detail={"message": "Mission capabilities must be declared and granted", "missing": missing, "not_granted": ungranted},
                )
            mission = application.state.mission_store.create(
                payload, tenant_id=ctx.organization_id
            )
            kernel.record_event(
                "omniogen.tenant_mission.created",
                {"organization_id": ctx.organization_id, "mission_id": mission["mission_id"], "plugin_id": payload.module_id},
                actor_id=str(user["user_id"]),
            )
            return mission
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/missions", tags=["tenant-plugins"])
    def list_tenant_missions(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            return {"missions": application.state.mission_store.list(tenant_id=ctx.organization_id)}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/missions/evidence", tags=["tenant-plugins"])
    def list_tenant_mission_evidence(
        organization_id: str, request: Request,
        limit: int = Query(default=100, ge=1, le=500),
    ):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            return {
                "receipts": application.state.mission_store.list_receipts(
                    limit, tenant_id=ctx.organization_id
                ),
                "verification": application.state.mission_store.verify_receipts(
                    tenant_id=ctx.organization_id
                ),
            }
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/missions/evidence/verify", tags=["tenant-plugins"])
    def verify_tenant_mission_evidence(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            return application.state.mission_store.verify_receipts(
                tenant_id=ctx.organization_id
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.get("/organizations/{organization_id}/missions/{mission_id}", tags=["tenant-plugins"])
    def get_tenant_mission(organization_id: str, mission_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "viewer"
            )
            mission = application.state.mission_store.get(
                mission_id, tenant_id=ctx.organization_id
            )
            if mission is None:
                raise HTTPException(status_code=404, detail="Tenant Mission Contract not found")
            return mission
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/missions/{mission_id}/revoke", tags=["tenant-plugins"])
    def revoke_tenant_mission(organization_id: str, mission_id: str, request: Request):
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "admin"
            )
            mission = application.state.mission_store.get(
                mission_id, tenant_id=ctx.organization_id
            )
            if mission is None:
                raise HTTPException(status_code=404, detail="Tenant Mission Contract not found")
            revoked = application.state.mission_store.revoke(
                mission_id, tenant_id=ctx.organization_id
            )
            if revoked:
                kernel.record_event(
                    "omniogen.tenant_mission.revoked",
                    {"organization_id": ctx.organization_id, "mission_id": mission_id},
                    actor_id=str(user["user_id"]),
                )
            return {"mission_id": mission_id, "revoked": revoked}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/organizations/{organization_id}/plugins/{plugin_id}/execute", tags=["tenant-plugins"])
    def execute_tenant_plugin(
        organization_id: str, plugin_id: str, payload: TenantPluginExecute, request: Request
    ):
        import json
        user, _ = require_account(request)
        try:
            ctx = application.state.tenant_access.resolve(
                organization_id, str(user["user_id"]), "member"
            )
            if len(json.dumps(payload.payload, ensure_ascii=False).encode("utf-8")) > 65_536:
                raise HTTPException(status_code=413, detail="Plugin input exceeds 65536 bytes")
            mission = application.state.mission_store.get(
                payload.mission_id, tenant_id=ctx.organization_id
            )
            if mission is None:
                raise HTTPException(status_code=404, detail="Tenant Mission Contract not found")
            if mission["module_id"] != plugin_id:
                raise HTTPException(status_code=403, detail="Mission Contract belongs to another plugin")
            if payload.permission not in mission["capabilities"]:
                raise HTTPException(status_code=403, detail="Permission is outside the Mission Contract")
            package = application.state.tenant_plugin_packages.execution_info(
                ctx.organization_id, plugin_id, payload.version
            )
            authorization = application.state.tenant_plugin_runtime_policy.authorize(
                tenant_id=ctx.organization_id,
                plugin_id=plugin_id,
                version=payload.version,
                permission=payload.permission,
            )
            consumed = application.state.mission_store.consume(
                payload.mission_id,
                MissionAuthorization(
                    capability=payload.permission,
                    action=payload.action,
                    steps=1,
                    cost_units=0,
                    impact_units=0,
                ),
                tenant_id=ctx.organization_id,
            )
        except SandboxUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        receipt = application.state.mission_store.append_receipt(
            payload.mission_id, "plugin.execution.started", plugin_id,
            {"version": payload.version, "permission": payload.permission, "action": payload.action},
            tenant_id=ctx.organization_id,
        )
        try:
            result = application.state.tenant_plugin_runtime_policy.execute(
                tenant_id=authorization.tenant_id,
                plugin_id=authorization.plugin_id,
                version=authorization.version,
                permission=authorization.permission,
                package_root=package["package_root"],
                entrypoint=package["entrypoint"],
                payload={"action": payload.action, "input": payload.payload},
            )
        except Exception as exc:
            application.state.mission_store.append_receipt(
                payload.mission_id, "plugin.execution.failed", plugin_id,
                {"error": str(exc)[:500], "version": payload.version},
                tenant_id=ctx.organization_id,
            )
            kernel.record_event(
                "kernel.tenant_plugin.execution.failed",
                {"organization_id": ctx.organization_id, "plugin_id": plugin_id, "mission_id": payload.mission_id},
                actor_id=str(user["user_id"]),
            )
            if isinstance(exc, SandboxUnavailableError):
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            if isinstance(exc, (ValueError, PermissionError)):
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            raise HTTPException(status_code=502, detail="Isolated plugin execution failed") from exc
        completed = application.state.mission_store.append_receipt(
            payload.mission_id, "plugin.execution.succeeded", plugin_id,
            {
                "version": payload.version,
                "return_code": result.return_code,
                "output_sha256": hashlib.sha256(
                    json.dumps(result.output, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                ).hexdigest(),
                "output_keys": sorted(result.output.keys()),
            },
            tenant_id=ctx.organization_id,
        )
        kernel.record_event(
            "kernel.tenant_plugin.execution.succeeded",
            {"organization_id": ctx.organization_id, "plugin_id": plugin_id, "mission_id": payload.mission_id, "receipt_id": completed["receipt_id"]},
            actor_id=str(user["user_id"]),
        )
        return {
            "executed": True,
            "sandbox_launcher_used": True,
            "os_isolation_verified": False,
            "return_code": result.return_code,
            "output": result.output,
            "mission": consumed,
            "receipt": completed,
        }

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
            application.state.plugin_engine.register(manifest)
            kernel.store.save_plugin_manifest(
                manifest.plugin_id, manifest.version, manifest.description, manifest.permissions
            )
            registered = kernel.registry.get(manifest.plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        kernel.record_event("kernel.plugin.registered", {"plugin_id": payload.plugin_id, "version": payload.version, "permissions": list(payload.permissions)})
        return application.state.plugin_engine.get(payload.plugin_id)

    @application.delete("/plugins/{plugin_id}", tags=["plugins"])
    def unregister_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.unregister(plugin_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        kernel.store.delete_plugin_manifest(plugin_id)
        kernel.store.delete_module(plugin_id)
        kernel.record_event("kernel.plugin.unregistered", {"plugin_id": plugin_id})
        return {"plugin_id": plugin_id, "unregistered": True}

    @application.post("/plugins/{plugin_id}/enable", tags=["plugins"])
    def enable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.enable(plugin_id)
            registered = kernel.registry.get(plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        kernel.record_event("kernel.plugin.enabled", {"plugin_id": plugin_id})
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/disable", tags=["plugins"])
    def disable_plugin(plugin_id: str) -> dict[str, object]:
        try:
            application.state.plugin_engine.disable(plugin_id)
            registered = kernel.registry.get(plugin_id)
            if registered is not None:
                kernel.store.save_module(
                    registered.module_id, registered.version, registered.state.value,
                    registered.dependencies
                )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        kernel.record_event("kernel.plugin.disabled", {"plugin_id": plugin_id})
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/grant", tags=["plugins"])
    def grant_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.grant_permission(plugin_id, payload.permission)
            kernel.store.save_grant(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        kernel.record_event("kernel.plugin.permission.granted", {"plugin_id": plugin_id, "permission": payload.permission})
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/permissions/revoke", tags=["plugins"])
    def revoke_plugin_permission(plugin_id: str, payload: PluginPermission) -> dict[str, object]:
        try:
            application.state.plugin_engine.revoke_permission(plugin_id, payload.permission)
            kernel.store.delete_grant(plugin_id, payload.permission)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin not found") from exc
        kernel.record_event("kernel.plugin.permission.revoked", {"plugin_id": plugin_id, "permission": payload.permission})
        return application.state.plugin_engine.get(plugin_id)

    @application.post("/plugins/{plugin_id}/authorize", tags=["plugins"])
    def authorize_plugin_operation(
        plugin_id: str, payload: PluginAuthorizationRequest
    ) -> dict[str, object]:
        mission = application.state.mission_store.get(payload.mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        details = {
            "plugin_id": plugin_id,
            "permission": payload.permission,
            "action": payload.action,
        }
        try:
            if mission["module_id"] != plugin_id:
                raise PermissionError("mission contract belongs to another module")
            application.state.plugin_engine.require_permission(plugin_id, payload.permission)
            kernel.require_capability(plugin_id, payload.permission)
            consumed = application.state.mission_store.consume(
                payload.mission_id,
                MissionAuthorization(
                    capability=payload.permission,
                    action=payload.action,
                    steps=payload.steps,
                    cost_units=payload.cost_units,
                    impact_units=payload.impact_units,
                ),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Plugin or mission contract not found") from exc
        except PermissionError as exc:
            application.state.mission_store.append_receipt(
                payload.mission_id, "plugin.authorization.denied", plugin_id,
                {**details, "reason": str(exc)},
            )
            kernel.record_event(
                "kernel.plugin.authorization.denied",
                {**details, "mission_id": payload.mission_id, "reason": str(exc)},
                actor_id=plugin_id,
            )
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        receipt = application.state.mission_store.append_receipt(
            payload.mission_id, "plugin.authorization.approved", plugin_id,
            {**details, "steps": payload.steps, "cost_units": payload.cost_units,
             "impact_units": payload.impact_units},
        )
        kernel.record_event(
            "kernel.plugin.authorization.approved",
            {**details, "mission_id": payload.mission_id,
             "receipt_id": receipt["receipt_id"]},
            actor_id=plugin_id,
        )
        return {
            "authorized": True,
            "execution_started": False,
            "message": "Authorization passed; no plugin code was executed.",
            "mission": consumed,
            "receipt": receipt,
        }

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

    @application.post("/omniogen/impact-preview", tags=["omniogen"])
    def preview_impact(payload: ImpactPlan, request: Request):
        payload = normalize_impact_plan(payload)
        actor_id = resolve_impact_actor(request)
        mission = application.state.mission_store.get(payload.mission_id)
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=404, detail="Mission Contract not found for this runtime")
        try:
            kernel.require_capability(mission["module_id"], payload.capability)
        except PermissionError:
            mission = {**mission, "capabilities": []}
        result = ImpactPreview.assess(payload, mission, application.state.ai_orchestrator.available_providers())
        approval = application.state.impact_approval_store.save_preview(payload, result, tenant_id=None, actor_id=actor_id)
        result.update(approval)
        application.state.mission_store.append_receipt(
            payload.mission_id, "impact.preview", actor_id,
            {key: value for key, value in result.items() if key != "mission_id"},
        )
        return result

    @application.get("/omniogen/impact-previews", tags=["omniogen"])
    def list_impact_previews(request: Request, limit: int = Query(default=50, ge=1, le=200)):
        resolve_impact_actor(request)
        return {"previews": application.state.impact_approval_store.list_previews(tenant_id=None, limit=limit)}

    @application.get("/omniogen/impact-previews/{preview_id}", tags=["omniogen"])
    def get_impact_preview(preview_id: str, request: Request):
        resolve_impact_actor(request)
        preview = application.state.impact_approval_store.get_preview(preview_id, tenant_id=None)
        if preview is None:
            raise HTTPException(status_code=404, detail="Impact Preview not found")
        return preview

    @application.post("/omniogen/impact-preview/{preview_id}/decision", tags=["omniogen"])
    def decide_impact_preview(preview_id: str, payload: ImpactDecision, request: Request):
        actor_id = resolve_impact_actor(request)
        try:
            decision = application.state.impact_approval_store.decide(
                preview_id, payload.decision, tenant_id=None, actor_id=actor_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if decision is None:
            raise HTTPException(status_code=404, detail="Impact Preview not found")
        application.state.mission_store.append_receipt(
            decision["mission_id"], "impact." + payload.decision, actor_id,
            {"preview_id": preview_id, "plan_hash": decision["plan_hash"]},
        )
        return {"preview_id": preview_id, "approval_status": decision["approval_status"], "decided_by": decision["decided_by"]}

    @application.post("/tasks", status_code=201, tags=["tasks"])
    def create_task(payload: TaskCreate) -> dict[str, object]:
        """Persist only tasks bound to a contract owned by the AI runtime."""
        if not payload.mission_contract_id:
            raise HTTPException(status_code=422, detail="An OMNIOGEN Mission Contract is required for every AI task")
        mission = application.state.mission_store.get(payload.mission_contract_id)
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=403, detail="Mission Contract is not valid for the AI runtime")
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model,
            mission_contract_id=payload.mission_contract_id,
            impact_approval_id=payload.impact_approval_id,
        )

    @application.post("/tasks/{task_id}/run", tags=["tasks"])
    def run_task(task_id: str) -> dict[str, object]:
        """Run one queued task through the shared worker implementation."""
        store = application.state.task_store
        task = store.claim_task(task_id)
        if task is None:
            current = store.get_task(task_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Task not found")
            raise HTTPException(status_code=409, detail="Task is not queued or was already claimed")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
            mission_id = task.get("mission_contract_id")
            if not mission_id:
                raise PermissionError("AI task requires an OMNIOGEN Mission Contract")
            if mission_id:
                mission = application.state.mission_store.get(str(mission_id))
                if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
                    raise PermissionError("Mission contract is not valid for the AI runtime")
                execution_preview = ImpactPreview.assess(
                    ImpactPlan(
                        mission_id=str(mission_id), action="ai.task.execute",
                        target=f"{task['provider']}:{task['model']}",
                        capability=application.state.ai_runtime_capability,
                        estimated_steps=1, estimated_cost_units=0, estimated_impact_units=0,
                        reversibility="reversible",
                        external_side_effect=str(task["provider"]).lower() not in {"ollama", "local"} and not str(task["provider"]).lower().endswith("-local"),
                        data_sensitivity="internal",
                        context={"prompt_sha256": hashlib.sha256(str(task["prompt"]).strip().encode("utf-8")).hexdigest()},
                    ), mission, application.state.ai_orchestrator.available_providers(),
                )
                if execution_preview["decision"] == "approval_required":
                    approval_plan = ImpactPlan(
                        mission_id=str(mission_id), action="ai.task.execute",
                        target=f"{task['provider']}:{task['model']}",
                        capability=application.state.ai_runtime_capability,
                        estimated_steps=1, estimated_cost_units=0, estimated_impact_units=0,
                        reversibility="reversible",
                        external_side_effect=str(task["provider"]).lower() not in {"ollama", "local"} and not str(task["provider"]).lower().endswith("-local"),
                        data_sensitivity="internal",
                        context={"prompt_sha256": hashlib.sha256(str(task["prompt"]).strip().encode("utf-8")).hexdigest()},
                    )
                    if not application.state.impact_approval_store.consume_approval(
                        task.get("impact_approval_id"), approval_plan, tenant_id=None,
                    ):
                        raise PermissionError("Impact Preview approval is required or does not match this exact task")
                    execution_preview["decision"] = "allow"
                if execution_preview["decision"] != "allow":
                    raise PermissionError(
                        "Impact Preview blocked task execution: "
                        + ",".join(execution_preview["reasons"] or ["approval_required"])
                    )
                application.state.mission_store.append_receipt(
                    str(mission_id), "impact.execution_gate", application.state.ai_runtime_module_id,
                    {"task_id": task_id, "decision": execution_preview["decision"], "risk": execution_preview["risk"]},
                )
                application.state.mission_store.consume(
                    str(mission_id),
                    MissionAuthorization(
                        capability=application.state.ai_runtime_capability,
                        action="ai.task.execute",
                        steps=1,
                    ),
                )
                kernel.record_event(
                    "omniogen.mission.task_authorized",
                    {"mission_id": mission_id, "task_id": task_id},
                    actor_id=application.state.ai_runtime_module_id,
                )
        except (PermissionError, KeyError, ValueError) as exc:
            store.release_task_claim(task_id)
            denied_mission_id = task.get("mission_contract_id")
            if denied_mission_id:
                denied_mission = application.state.mission_store.get(str(denied_mission_id))
                if denied_mission is not None:
                    application.state.mission_store.append_receipt(
                        str(denied_mission_id), "action.denied", denied_mission["module_id"],
                        {"action": "ai.task.execute", "reason": str(exc)},
                    )
            kernel.record_event(
                "omniogen.mission.task_denied",
                {"task_id": task_id, "reason": str(exc)},
                actor_id="omniogen",
            )
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        kernel.record_event("ai.task.execution_requested", {"task_id": task_id, "provider": task["provider"], "model": task["model"]})
        worker = TaskWorker(store, application.state.ai_orchestrator)
        completed = worker.run_claimed_task(task)
        if completed is None:
            raise HTTPException(status_code=409, detail="Task was already claimed")
        if completed["status"] == "failed":
            raise HTTPException(
                status_code=502, detail=f"AI task failed: {completed['error']}"
            )
        return completed

    @application.post("/tasks/{task_id}/retry", tags=["tasks"])
    def retry_task(task_id: str, payload: TaskRetry) -> dict[str, object]:
        """Retry a failed task under the same ID with a fresh one-use approval."""
        store = application.state.task_store
        task = store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task["status"] != "failed":
            raise HTTPException(status_code=409, detail="Only failed tasks can be retried")
        mission_id = task.get("mission_contract_id")
        mission = application.state.mission_store.get(str(mission_id)) if mission_id else None
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=403, detail="A valid AI runtime Mission Contract is required")
        if mission["status"] != "active":
            raise HTTPException(status_code=403, detail="Mission Contract is not active")
        retry_plan = ImpactPlan(
            mission_id=str(mission_id),
            action="ai.task.execute",
            target=f"{task['provider']}:{task['model']}",
            capability=application.state.ai_runtime_capability,
            estimated_steps=1,
            estimated_cost_units=0,
            estimated_impact_units=0,
            reversibility="reversible",
            external_side_effect=(
                str(task["provider"]).lower() not in {"ollama", "local"}
                and not str(task["provider"]).lower().endswith("-local")
            ),
            data_sensitivity="internal",
            context={
                "prompt_sha256": hashlib.sha256(
                    str(task["prompt"]).strip().encode("utf-8")
                ).hexdigest()
            },
        )
        retry_assessment = ImpactPreview.assess(
            retry_plan, mission, application.state.ai_orchestrator.available_providers(),
        )
        if retry_assessment["decision"] == "block":
            raise HTTPException(
                status_code=403,
                detail="Impact Preview blocked retry: " + ",".join(retry_assessment["reasons"]),
            )
        if retry_assessment["approval_required"] and not application.state.impact_approval_store.check_approval(
            payload.impact_approval_id, retry_plan, tenant_id=None,
        ):
            raise HTTPException(
                status_code=403,
                detail="A fresh approved Impact Preview for this exact retry is required",
            )
        try:
            retried = store.retry_failed_task(
                task_id, impact_approval_id=payload.impact_approval_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if retried is None:
            raise HTTPException(status_code=409, detail="Task state changed; retry was not accepted")
        application.state.mission_store.append_receipt(
            str(mission_id), "task.retry.requested", application.state.ai_runtime_module_id,
            {
                "task_id": task_id,
                "next_attempt": int(retried.get("attempt_count", 0)) + 1,
                "fresh_impact_approval_supplied": bool(payload.impact_approval_id),
            },
        )
        kernel.record_event(
            "omniogen.task.retry_requested",
            {"task_id": task_id, "mission_id": mission_id},
            actor_id=application.state.ai_runtime_module_id,
        )
        return retried

    @application.get("/tasks/{task_id}/attempts", tags=["tasks"])
    def list_task_attempts(task_id: str) -> dict[str, object]:
        task = application.state.task_store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"task_id": task_id, "attempts": application.state.task_store.list_task_attempts(task_id)}

    @application.get("/tasks", tags=["tasks"])
    def list_tasks(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, object]:
        return {"tasks": application.state.task_store.list_tasks(limit=limit)}

    @application.get("/tasks/{task_id}", tags=["tasks"])
    def get_task(task_id: str) -> dict[str, object]:
        task = application.state.task_store.get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return task


    @application.post("/organizations/{organization_id}/omniogen/missions", status_code=201, tags=["tenant-omniogen"])
    def create_tenant_mission(organization_id: str, payload: MissionCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        module = kernel.registry.get(payload.module_id)
        if module is None or module.state is not ModuleState.ENABLED:
            raise HTTPException(status_code=409, detail="Mission owner module must be enabled")
        granted = set(kernel.list_capabilities(payload.module_id).get(payload.module_id, []))
        missing = sorted(set(payload.capabilities) - granted)
        if missing:
            raise HTTPException(status_code=403, detail={"message": "Requested capabilities are not granted", "missing": missing})
        try:
            mission = application.state.mission_store.create(payload, tenant_id=context.organization_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        kernel.record_event("omniogen.tenant_mission.created", {"mission_id": mission["mission_id"], "organization_id": context.organization_id}, actor_id=str(user["user_id"]))
        return mission

    @application.get("/organizations/{organization_id}/omniogen/missions", tags=["tenant-omniogen"])
    def list_tenant_missions(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"missions": application.state.mission_store.list(tenant_id=context.organization_id)}

    @application.get("/organizations/{organization_id}/omniogen/missions/evidence", tags=["tenant-omniogen"])
    def list_tenant_mission_evidence(organization_id: str, request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {
            "receipts": application.state.mission_store.list_receipts(limit, tenant_id=context.organization_id),
            "verification": application.state.mission_store.verify_receipts(tenant_id=context.organization_id),
        }

    @application.get("/organizations/{organization_id}/omniogen/missions/evidence/verify", tags=["tenant-omniogen"])
    def verify_tenant_mission_evidence(organization_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return application.state.mission_store.verify_receipts(tenant_id=context.organization_id)

    @application.get("/organizations/{organization_id}/omniogen/missions/{mission_id}", tags=["tenant-omniogen"])
    def get_tenant_mission(organization_id: str, mission_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "viewer")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        mission = application.state.mission_store.get(mission_id, tenant_id=context.organization_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        return mission

    @application.post("/organizations/{organization_id}/omniogen/missions/{mission_id}/authorize", tags=["tenant-omniogen"])
    def authorize_tenant_mission(organization_id: str, mission_id: str, payload: MissionAuthorization, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        mission = application.state.mission_store.get(mission_id, tenant_id=context.organization_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        try:
            kernel.require_capability(mission["module_id"], payload.capability)
            consumed = application.state.mission_store.consume(mission_id, payload, tenant_id=context.organization_id)
        except (PermissionError, KeyError) as exc:
            application.state.mission_store.append_receipt(mission_id, "action.denied", mission["module_id"], {"capability": payload.capability, "action": payload.action, "reason": str(exc)}, tenant_id=context.organization_id)
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        kernel.record_event("omniogen.tenant_mission.authorized", {"mission_id": mission_id, "organization_id": context.organization_id}, actor_id=str(user["user_id"]))
        return {"authorized": True, "mission": consumed}

    @application.post("/organizations/{organization_id}/omniogen/missions/{mission_id}/revoke", tags=["tenant-omniogen"])
    def revoke_tenant_mission(organization_id: str, mission_id: str, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        mission = application.state.mission_store.get(mission_id, tenant_id=context.organization_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        revoked = application.state.mission_store.revoke(mission_id, tenant_id=context.organization_id)
        if revoked:
            kernel.record_event("omniogen.tenant_mission.revoked", {"mission_id": mission_id, "organization_id": context.organization_id}, actor_id=str(user["user_id"]))
        return {"mission_id": mission_id, "revoked": revoked}


    @application.post("/organizations/{organization_id}/omniogen/impact-preview", tags=["tenant-omniogen"])
    def preview_tenant_impact(organization_id: str, payload: ImpactPlan, request: Request):
        payload = normalize_impact_plan(payload)
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        mission = application.state.mission_store.get(payload.mission_id, tenant_id=context.organization_id)
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=404, detail="Mission Contract not found for this organization")
        try:
            kernel.require_capability(mission["module_id"], payload.capability)
        except PermissionError:
            mission = {**mission, "capabilities": []}
        result = ImpactPreview.assess(payload, mission, application.state.ai_orchestrator.available_providers())
        approval = application.state.impact_approval_store.save_preview(
            payload, result, tenant_id=context.organization_id, actor_id=str(user["user_id"]),
        )
        result.update(approval)
        application.state.mission_store.append_receipt(
            payload.mission_id, "impact.preview", str(user["user_id"]),
            {key: value for key, value in result.items() if key != "mission_id"},
            tenant_id=context.organization_id,
        )
        return result

    @application.post("/organizations/{organization_id}/omniogen/impact-preview/{preview_id}/decision", tags=["tenant-omniogen"])
    def decide_tenant_impact_preview(organization_id: str, preview_id: str, payload: ImpactDecision, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "admin")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        try:
            decision = application.state.impact_approval_store.decide(
                preview_id, payload.decision, tenant_id=context.organization_id, actor_id=str(user["user_id"]),
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if decision is None:
            raise HTTPException(status_code=404, detail="Impact Preview not found")
        application.state.mission_store.append_receipt(
            decision["mission_id"], "impact." + payload.decision, str(user["user_id"]),
            {"preview_id": preview_id, "plan_hash": decision["plan_hash"]},
            tenant_id=context.organization_id,
        )
        return {"preview_id": preview_id, "approval_status": decision["approval_status"], "decided_by": decision["decided_by"]}

    @application.post("/organizations/{organization_id}/tasks", status_code=201, tags=["tenant-tasks"])
    def create_tenant_task(organization_id: str, payload: TaskCreate, request: Request):
        user, _ = require_account(request)
        try:
            context = application.state.tenant_access.resolve(organization_id, str(user["user_id"]), "member")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not payload.mission_contract_id:
            raise HTTPException(status_code=422, detail="A tenant-scoped OMNIOGEN Mission Contract is required for every AI task")
        mission = application.state.mission_store.get(payload.mission_contract_id, tenant_id=context.organization_id)
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=403, detail="Mission Contract is not valid for this organization and AI runtime")
        return application.state.task_store.create_task(
            prompt=payload.prompt, provider=payload.provider, model=payload.model,
            tenant_id=context.organization_id, mission_contract_id=payload.mission_contract_id,
            impact_approval_id=payload.impact_approval_id,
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
        mission_id = task.get("mission_contract_id")
        if not mission_id:
            raise HTTPException(status_code=403, detail="Tenant AI task requires a tenant-scoped OMNIOGEN Mission Contract")
        mission = application.state.mission_store.get(str(mission_id), tenant_id=context.organization_id)
        if mission is None or mission["module_id"] != application.state.ai_runtime_module_id:
            raise HTTPException(status_code=403, detail="Mission Contract is not valid for this organization and AI runtime")
        try:
            kernel.require_capability(application.state.ai_runtime_module_id, application.state.ai_runtime_capability)
            execution_preview = ImpactPreview.assess(
                ImpactPlan(
                    mission_id=str(mission_id), action="ai.task.execute",
                    target=f"{task['provider']}:{task['model']}",
                    capability=application.state.ai_runtime_capability,
                    estimated_steps=1, estimated_cost_units=0, estimated_impact_units=0,
                    reversibility="reversible",
                    external_side_effect=str(task["provider"]).lower() not in {"ollama", "local"} and not str(task["provider"]).lower().endswith("-local"),
                    data_sensitivity="internal",
                    context={"prompt_sha256": hashlib.sha256(str(task["prompt"]).strip().encode("utf-8")).hexdigest()},
                ), mission, application.state.ai_orchestrator.available_providers(),
            )
            if execution_preview["decision"] == "approval_required":
                approval_plan = ImpactPlan(
                    mission_id=str(mission_id), action="ai.task.execute",
                    target=f"{task['provider']}:{task['model']}",
                    capability=application.state.ai_runtime_capability,
                    estimated_steps=1, estimated_cost_units=0, estimated_impact_units=0,
                    reversibility="reversible",
                    external_side_effect=str(task["provider"]).lower() not in {"ollama", "local"} and not str(task["provider"]).lower().endswith("-local"),
                    data_sensitivity="internal",
                    context={"prompt_sha256": hashlib.sha256(str(task["prompt"]).strip().encode("utf-8")).hexdigest()},
                )
                if not application.state.impact_approval_store.consume_approval(
                    task.get("impact_approval_id"), approval_plan, tenant_id=context.organization_id,
                ):
                    raise PermissionError("Impact Preview approval is required or does not match this exact task")
                execution_preview["decision"] = "allow"
            if execution_preview["decision"] != "allow":
                raise PermissionError("Impact Preview blocked task execution: " + ",".join(execution_preview["reasons"] or ["approval_required"]))
            application.state.mission_store.append_receipt(
                str(mission_id), "impact.execution_gate", str(user["user_id"]),
                {"task_id": task_id, "decision": execution_preview["decision"], "risk": execution_preview["risk"]},
                tenant_id=context.organization_id,
            )
            application.state.mission_store.consume(
                str(mission_id),
                MissionAuthorization(capability=application.state.ai_runtime_capability, action="ai.task.execute", steps=1),
                tenant_id=context.organization_id,
            )
        except (PermissionError, KeyError) as exc:
            application.state.mission_store.append_receipt(
                str(mission_id), "action.denied", mission["module_id"],
                {"action": "ai.task.execute", "reason": str(exc)},
                tenant_id=context.organization_id,
            )
            kernel.record_event("omniogen.tenant_mission.task_denied", {"task_id": task_id, "reason": str(exc)}, actor_id="omniogen")
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        kernel.record_event("omniogen.tenant_mission.task_authorized", {"task_id": task_id, "mission_id": mission_id, "organization_id": context.organization_id}, actor_id=application.state.ai_runtime_module_id)
        kernel.record_event("ai.tenant_task.execution_requested", {"task_id": task_id, "organization_id": organization_id})
        completed = TaskWorker(store, application.state.ai_orchestrator).run_task(task_id)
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

    def resolve_impact_actor(request: Request) -> str:
        """Return a stable, non-secret actor label for Impact Preview evidence."""
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if application.state.api_auth_enabled:
            if scheme.lower() != "bearer" or not admin_token or not hmac.compare_digest(
                authorization, f"Bearer {admin_token}"
            ):
                raise HTTPException(
                    status_code=401, detail="Administrative bearer token required",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            fingerprint = hashlib.sha256(admin_token.encode("utf-8")).hexdigest()[:16]
            return f"api-admin:{fingerprint}"
        if scheme.lower() == "bearer" and token.strip():
            user = application.state.auth_service.authenticate(token.strip())
            if user is None:
                raise HTTPException(
                    status_code=401, detail="Account session is invalid or expired",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return f"account:{user['user_id']}"
        return "local-installation-session"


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

    return application


app = create_app()
