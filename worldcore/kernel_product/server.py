"""Optional loopback HTTP interface for standalone Kernel Core."""
from __future__ import annotations

import argparse
import hmac
import os

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from worldcore.kernel_product.service import KernelProduct

app = FastAPI(title="GLOBALBROKERAI Kernel Core", version="0.1.0")
_product = KernelProduct()
_bearer = HTTPBearer(auto_error=False)


def require_local_api_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    """Require a strong, out-of-band configured bearer token for status data."""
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


@app.get("/health")
def health() -> dict[str, str]:
    # Deliberately minimal liveness response; it exposes no kernel inventory.
    return {"status": "ok", "product": "GLOBALBROKERAI Kernel Core"}


@app.get("/api/kernel/status", dependencies=[Depends(require_local_api_token)])
def kernel_status() -> dict:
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
