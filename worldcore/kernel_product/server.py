"""Optional loopback HTTP interface for standalone Kernel Core."""
from __future__ import annotations

import argparse
import hmac
import os
import sqlite3
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from worldcore.kernel_product.authorization import (
    AuthorizationPolicy,
    Principal,
)
from worldcore.kernel_product.service import KernelProduct
from worldcore.kernel_product.identity import IdentityError, IdentityStore

app = FastAPI(title="GLOBALBROKERAI Kernel Core", version="0.1.0")
_product = KernelProduct()
_bearer = HTTPBearer(auto_error=False)
_authorization = AuthorizationPolicy()
_worker_pool: Any | None = None
_worker_runtime: Any | None = None


def configure_worker_runtime(runtime: Any) -> None:
    """Retain the composed runtime and expose its single worker pool to the API."""
    pool = getattr(runtime, "pool", None)
    if pool is None:
        raise TypeError("worker runtime must expose a pool")
    global _worker_runtime
    configure_worker_pool(pool)
    _worker_runtime = runtime


def configure_worker_pool(pool: Any | None) -> None:
    """Attach the already-constructed, sandbox-backed kernel worker pool.

    The API never constructs an execution gateway or enables a sandbox itself.
    Startup code must inject the same pool used by the kernel runtime.
    """
    global _worker_pool
    if pool is not None and not all(
        callable(getattr(pool, name, None))
        for name in ("task_context", "cancel_for_tenant", "tenant_snapshot")
    ):
        raise TypeError("worker pool does not implement the tenant-scoped control contract")
    _worker_pool = pool


@app.on_event("shutdown")
def shutdown_worker_runtime() -> None:
    """Close only the runtime owned by this server process."""
    global _worker_runtime
    runtime = _worker_runtime
    if runtime is None:
        return
    try:
        runtime.shutdown(wait=True, cancel_pending=True)
    finally:
        _worker_runtime = None
        configure_worker_pool(None)


def authenticated_local_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    """Authenticate the local bearer secret and resolve its configured actor role."""
    if (
        credentials is not None
        and credentials.scheme.casefold() == "bearer"
        and _identity.database_path.is_file()
    ):
        try:
            user = _identity.authenticate(credentials.credentials)
            return Principal(
                actor_id=user["user_id"], role=user["role"], tenant_id=user["tenant_id"]
            )
        except (IdentityError, ValueError):
            pass

    configured = os.environ.get("WORLDCORE_KERNEL_API_TOKEN", "")
    if len(configured.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local API authentication is not configured.",
        )
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    supplied = credentials.credentials
    if not hmac.compare_digest(
        supplied.encode("utf-8"), configured.encode("utf-8")
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return Principal(
            actor_id=os.environ.get("WORLDCORE_KERNEL_API_ACTOR_ID", "local-api"),
            role=os.environ.get("WORLDCORE_KERNEL_API_ROLE", "viewer"),
            tenant_id=os.environ.get("WORLDCORE_KERNEL_API_TENANT_ID") or None,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local API actor configuration is invalid.",
        ) from exc


def require_status_read(
    principal: Principal = Depends(authenticated_local_principal),
) -> Principal:
    """Apply RBAC before returning any kernel inventory."""
    try:
        _authorization.require(principal, "kernel.status.read")
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The configured local actor cannot read kernel status.",
        ) from exc
    return principal


@app.get("/health")
def health() -> dict[str, str]:
    # Deliberately minimal liveness response; it exposes no kernel inventory.
    return {"status": "ok", "product": "GLOBALBROKERAI Kernel Core"}


@app.get("/api/kernel/status")
def kernel_status(
    principal: Principal = Depends(require_status_read),
) -> dict:
    report = _product.status(tenant_id=principal.tenant_id, tenant_scope=True)
    if principal.role != "owner":
        report["database"]["modules"] = None
    return report

 

_identity = IdentityStore()

class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=6)

class RecoveryRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    recovery_code: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=12, max_length=1024)

class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)

def identity_principal(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if credentials is None or credentials.scheme.casefold() != 'bearer':
        raise HTTPException(status_code=401, detail='Bearer session required.', headers={'WWW-Authenticate': 'Bearer'})
    try:
        user = _identity.authenticate(credentials.credentials)
        return Principal(actor_id=user['user_id'], role=user['role'], tenant_id=user['tenant_id'])
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=401, detail='Invalid or expired session.', headers={'WWW-Authenticate': 'Bearer'}) from exc

@app.post('/api/identity/register', status_code=201)
def identity_register(payload: RegisterRequest) -> dict:
    try:
        return _identity.register(payload.email, payload.password)
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail='Account could not be created.') from exc

@app.post('/api/identity/login')
def identity_login(payload: LoginRequest) -> dict:
    try:
        return _identity.login(payload.email, payload.password, mfa_code=payload.mfa_code)
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=401, detail='Authentication failed.') from exc

@app.post('/api/identity/logout', status_code=204)
def identity_logout(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), _principal: Principal = Depends(identity_principal)) -> None:
    assert credentials is not None
    _identity.logout(credentials.credentials)

@app.get('/api/identity/me')
def identity_me(principal: Principal = Depends(identity_principal)) -> dict:
    return {'user_id': principal.actor_id, 'role': principal.role, 'tenant_id': principal.tenant_id}

@app.post('/api/identity/recovery/reset', status_code=204)
def identity_recovery_reset(payload: RecoveryRequest) -> None:
    try:
        _identity.recover_password(payload.email, payload.recovery_code, payload.new_password)
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail='Recovery could not be completed.') from exc

@app.get('/api/identity/sessions')
def identity_sessions(principal: Principal = Depends(identity_principal)) -> dict:
    return {'sessions': _identity.list_sessions(principal.actor_id)}

@app.post('/api/identity/sessions/revoke-others')
def identity_revoke_other_sessions(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), principal: Principal = Depends(identity_principal)) -> dict:
    assert credentials is not None
    try:
        return {'revoked': _identity.revoke_other_sessions(principal.actor_id, credentials.credentials)}
    except IdentityError as exc:
        raise HTTPException(status_code=401, detail='Current session is invalid.') from exc

@app.post('/api/identity/recovery/codes')
def identity_recovery_codes(principal: Principal = Depends(identity_principal)) -> dict:
    try:
        return {'recovery_codes': _identity.create_recovery_codes(principal.actor_id)}
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail='Recovery codes unavailable.') from exc

@app.post('/api/identity/mfa/enroll')
def identity_mfa_enroll(principal: Principal = Depends(identity_principal)) -> dict:
    try:
        return _identity.begin_mfa_enrollment(principal.actor_id)
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=503, detail='MFA enrollment is not configured.') from exc

@app.post('/api/identity/mfa/confirm', status_code=204)
def identity_mfa_confirm(payload: MfaCodeRequest, principal: Principal = Depends(identity_principal)) -> None:
    try:
        _identity.confirm_mfa_enrollment(principal.actor_id, payload.code)
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail='Invalid MFA confirmation code.') from exc

class BootstrapOwnerRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    bootstrap_token: str = Field(min_length=32, max_length=512)

class RoleChangeRequest(BaseModel):
    role: str = Field(min_length=1, max_length=64)

class TenantCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)

class TenantMembershipRequest(BaseModel):
    tenant_id: str | None = Field(default=None, max_length=128)

class ModuleGrantRequest(BaseModel):
    permission: str = Field(min_length=1, max_length=16)


class WorkerAdmissionRequest(BaseModel):
    accepting: bool

@app.post('/api/identity/bootstrap-owner', status_code=201)
def identity_bootstrap_owner(payload: BootstrapOwnerRequest) -> dict:
    try:
        return _identity.bootstrap_owner(payload.email, payload.password, payload.bootstrap_token)
    except (IdentityError, ValueError) as exc:
        raise HTTPException(status_code=403, detail='Owner bootstrap denied or already closed.') from exc

@app.put('/api/identity/users/{target_user_id}/role', status_code=204)
def identity_set_role(target_user_id: str, payload: RoleChangeRequest, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), principal: Principal = Depends(identity_principal)) -> None:
    assert credentials is not None
    try:
        _identity.set_role(credentials.credentials, target_user_id, payload.role)
    except IdentityError as exc:
        raise HTTPException(status_code=403, detail='Role change denied.') from exc



@app.get('/api/identity/module-access')
def identity_module_access(principal: Principal = Depends(identity_principal)) -> dict:
    return {'grants': _identity.list_module_access(principal.actor_id)}

@app.put('/api/identity/users/{target_user_id}/modules/{module_id}', status_code=204)
def identity_grant_module_access(
    target_user_id: str,
    module_id: str,
    payload: ModuleGrantRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    principal: Principal = Depends(identity_principal),
) -> None:
    assert credentials is not None
    try:
        _identity.grant_module_access(
            credentials.credentials, target_user_id, module_id, payload.permission
        )
    except IdentityError as exc:
        raise HTTPException(status_code=403, detail='Module access change denied.') from exc

@app.get('/api/kernel/modules')
def kernel_accessible_modules(principal: Principal = Depends(identity_principal)) -> dict:
    try:
        _authorization.require(principal, 'kernel.modules.read')
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Module inventory access denied.') from exc
    snapshot = _product.database_snapshot(tenant_id=principal.tenant_id, tenant_scope=True)
    modules = [
        item for item in snapshot.get('modules', [])
        if _identity.can_access_module(principal.actor_id, item['module_id'], 'read')
    ]
    return {'modules': modules, 'grants': _identity.list_module_access(principal.actor_id)}

@app.get('/api/kernel/modules/{module_id}')
def kernel_accessible_module(
    module_id: str, principal: Principal = Depends(identity_principal)
) -> dict:
    try:
        _authorization.require(principal, 'kernel.modules.read')
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Module inventory access denied.') from exc
    if not _identity.can_access_module(principal.actor_id, module_id, 'read'):
        raise HTTPException(status_code=403, detail='Module access has not been granted.')
    snapshot = _product.database_snapshot(tenant_id=principal.tenant_id, tenant_scope=True)
    module = next(
        (item for item in snapshot.get('modules', []) if item['module_id'] == module_id), None
    )
    if module is None:
        raise HTTPException(status_code=404, detail='Module not found.')
    return module


@app.get('/api/tenants')
def identity_tenants(principal: Principal = Depends(identity_principal)) -> dict:
    return {'tenants': _identity.list_tenants(principal.actor_id, is_owner=principal.role == 'owner')}

@app.post('/api/tenants', status_code=201)
def identity_create_tenant(payload: TenantCreateRequest, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), principal: Principal = Depends(identity_principal)) -> dict:
    assert credentials is not None
    try:
        return _identity.create_tenant(credentials.credentials, payload.name)
    except IdentityError as exc:
        raise HTTPException(status_code=403, detail='Workspace creation requires an owner session.') from exc

@app.put('/api/tenants/members/{target_user_id}', status_code=204)
def identity_assign_tenant(target_user_id: str, payload: TenantMembershipRequest, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), principal: Principal = Depends(identity_principal)) -> None:
    assert credentials is not None
    try:
        _identity.assign_user_tenant(credentials.credentials, target_user_id, payload.tenant_id)
    except IdentityError as exc:
        raise HTTPException(status_code=403, detail='Workspace membership change denied.') from exc

@app.get('/api/kernel/workers')
def kernel_tenant_workers(
    limit: int = 100,
    principal: Principal = Depends(identity_principal),
) -> dict:
    try:
        _authorization.require(
            principal, 'kernel.workers.read', resource_tenant_id=principal.tenant_id
        )
        return _product.tenant_resource_snapshot('workers', principal.tenant_id, limit=limit)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Tenant-scoped worker access denied.') from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='Invalid worker query.') from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail='Tenant-scoped worker data is unavailable.') from exc

@app.get('/api/kernel/workers/queue')
def kernel_tenant_worker_queue(
    principal: Principal = Depends(identity_principal),
) -> dict:
    try:
        _authorization.require(
            principal, 'kernel.workers.read', resource_tenant_id=principal.tenant_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Tenant-scoped worker access denied.') from exc
    if _worker_pool is None:
        raise HTTPException(status_code=503, detail='Kernel worker runtime is not configured.')
    try:
        return _worker_pool.tenant_snapshot(principal.tenant_id)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail='Worker queue state is unavailable.') from exc


@app.get('/api/kernel/workers/runtime')
def kernel_tenant_worker_runtime(
    principal: Principal = Depends(identity_principal),
) -> dict:
    try:
        _authorization.require(
            principal, 'kernel.workers.read', resource_tenant_id=principal.tenant_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Tenant-scoped worker access denied.') from exc
    if _worker_pool is None:
        raise HTTPException(status_code=503, detail='Kernel worker runtime is not configured.')
    try:
        queue = _worker_pool.tenant_snapshot(principal.tenant_id)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail='Worker runtime state is unavailable.') from exc
    runtime = _worker_runtime
    sandbox_configured = bool(
        runtime is not None
        and getattr(getattr(runtime, "gateway", None), "supervisor", None) is not None
        and getattr(runtime.gateway.supervisor, "enabled", False)
    )
    return {
        "runtime_connected": runtime is not None,
        "worker_pool_open": not bool(queue.get("closed", False)),
        "worker_pool_accepting": bool(queue.get("accepting", False)),
        "queue": queue,
        "sandbox_configured": sandbox_configured,
        "sandbox_verified": False,
        "public_execution_submission": False,
        "worker_admission_control": True,
        "administrative_worker_controls": False,
    }



@app.put('/api/kernel/workers/admission')
def kernel_worker_admission(
    payload: WorkerAdmissionRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    principal: Principal = Depends(identity_principal),
) -> dict:
    """Pause or resume new submissions; existing queued/running tasks are untouched."""
    if principal.role != 'owner':
        raise HTTPException(status_code=403, detail='Workspace owner role is required.')
    if credentials is None or credentials.scheme.casefold() != 'bearer':
        raise HTTPException(status_code=401, detail='Live bearer session required.')
    pool = _worker_pool
    if pool is None or not callable(getattr(pool, 'set_accepting', None)):
        raise HTTPException(status_code=503, detail='Worker admission control is unavailable.')
    try:
        _identity.record_security_event(
            credentials.credentials,
            'kernel.worker.admission_changed',
            {
                'tenant_id': principal.tenant_id,
                'accepting': payload.accepting,
            },
        )
    except IdentityError as exc:
        raise HTTPException(
            status_code=503, detail='Worker admission audit is unavailable.'
        ) from exc
    try:
        pool.set_accepting(payload.accepting, tenant_id=principal.tenant_id)
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=503, detail='Worker admission state could not be changed.'
        ) from exc
    return {
        'accepting': payload.accepting,
        'status': 'accepting' if payload.accepting else 'paused',
        'existing_work_affected': False,
    }


@app.post('/api/kernel/workers/{execution_id}/cancel')
def kernel_tenant_worker_cancel(
    execution_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    principal: Principal = Depends(identity_principal),
) -> dict:
    try:
        _authorization.require(
            principal, 'kernel.workers.control', resource_tenant_id=principal.tenant_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Worker control permission denied.') from exc
    if credentials is None or credentials.scheme.casefold() != 'bearer':
        raise HTTPException(status_code=401, detail='Live bearer session required.')
    if _worker_pool is None:
        raise HTTPException(status_code=503, detail='Kernel worker runtime is not configured.')
    context = _worker_pool.task_context(execution_id)
    if context is None or context.get('tenant_id') != principal.tenant_id:
        # Do not reveal whether an execution ID exists in another workspace.
        raise HTTPException(status_code=404, detail='Worker execution not found.')
    if context.get('state') == 'completed':
        raise HTTPException(status_code=409, detail='Worker is no longer cancellable.')
    module_id = context.get('module_id')
    if not isinstance(module_id, str) or not _identity.can_access_module(
        principal.actor_id, module_id, 'operate'
    ):
        raise HTTPException(status_code=403, detail='Module operation grant is required.')
    try:
        _identity.record_security_event(
            credentials.credentials,
            'kernel.worker.cancel_requested',
            {
                'execution_id': execution_id,
                'tenant_id': principal.tenant_id,
                'module_id': module_id,
                'dispatch_state': context.get('state'),
            },
        )
    except IdentityError as exc:
        raise HTTPException(status_code=503, detail='Worker control audit is unavailable.') from exc
    try:
        cancelled = _worker_pool.cancel_for_tenant(
            execution_id, tenant_id=principal.tenant_id
        )
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail='Worker cancellation is unavailable.') from exc
    if not cancelled:
        raise HTTPException(status_code=409, detail='Worker is no longer cancellable.')
    return {
        'execution_id': execution_id,
        'status': 'cancellation_requested',
    }


@app.get('/api/kernel/audit')
def kernel_tenant_audit(
    limit: int = 100,
    principal: Principal = Depends(identity_principal),
) -> dict:
    try:
        _authorization.require(
            principal, 'kernel.audit.read', resource_tenant_id=principal.tenant_id
        )
        result = _product.tenant_resource_snapshot('audit', principal.tenant_id, limit=limit)
        result['integrity'] = 'partial_chain_not_verified'
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail='Tenant-scoped audit access denied.') from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='Invalid audit query.') from exc
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail='Tenant-scoped audit data is unavailable.') from exc


@app.get('/api/identity/audit')
def identity_audit(principal: Principal = Depends(identity_principal)) -> dict:
    if principal.role != 'owner':
        raise HTTPException(status_code=403, detail='Owner permission required for global identity audit.')
    return _identity.audit_events()

def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Kernel Core status API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error(
            "This initial status API is loopback-only; remote access is not supported."
        )
    if _worker_pool is None:
        from worldcore.kernel_product.worker_runtime import build_worker_runtime

        configure_worker_runtime(build_worker_runtime())
    uvicorn = __import__("uvicorn")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
