"""Optional loopback HTTP interface for standalone Kernel Core."""
from __future__ import annotations

import argparse
import hmac
import os

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from worldcore.kernel_product.authorization import (
    AuthorizationPolicy,
    Principal,
)
from worldcore.kernel_product.service import KernelProduct

app = FastAPI(title="GLOBALBROKERAI Kernel Core", version="0.1.0")
_product = KernelProduct()
_bearer = HTTPBearer(auto_error=False)
_authorization = AuthorizationPolicy()


def authenticated_local_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Principal:
    """Authenticate the local bearer secret and resolve its configured actor role."""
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
    _principal: Principal = Depends(require_status_read),
) -> dict:
    return _product.status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Kernel Core status API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error(
            "This initial status API is loopback-only; remote access is not supported."
        )
    uvicorn = __import__("uvicorn")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
