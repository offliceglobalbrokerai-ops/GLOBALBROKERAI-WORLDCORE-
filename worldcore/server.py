"""Guarded WORLDCORE API server entry point."""

from __future__ import annotations

import argparse
import ipaddress
import os

import uvicorn


def validate_bind(host: str, api_token: str | None = None) -> None:
    """Require a bearer token before binding the API to a non-loopback interface."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("host must be a literal IP address") from exc
    token = (api_token if api_token is not None else os.environ.get("WORLDCORE_API_TOKEN", "")).strip()
    if not address.is_loopback and len(token) < 32:
        raise ValueError(
            "non-loopback binding requires WORLDCORE_API_TOKEN with at least 32 characters"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local-first WORLDCORE API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    validate_bind(args.host)
    uvicorn.run("worldcore.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
