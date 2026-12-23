"""Optional local HTTP interface for standalone Kernel Core."""
from __future__ import annotations

import argparse

from fastapi import FastAPI

from worldcore.kernel_product.service import KernelProduct

app = FastAPI(title="GLOBALBROKERAI Kernel Core", version="0.1.0")
_product = KernelProduct()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "product": "GLOBALBROKERAI Kernel Core"}


@app.get("/api/kernel/status")
def kernel_status() -> dict:
    return _product.status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Kernel Core status API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("This initial status API is loopback-only; remote access is not supported.")
    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
