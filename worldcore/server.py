"""Guarded WORLDCORE API server entry point."""

from __future__ import annotations

import argparse
import ipaddress
import os
from collections.abc import Sequence

import uvicorn


def validate_bind(host: str, api_token: str | None = None) -> None:
    """Require a bearer token before binding the API to a non-loopback interface."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError("host must be a literal IP address") from exc
    token = (
        api_token if api_token is not None
        else os.environ.get("WORLDCORE_API_TOKEN", "")
    ).strip()
    if not address.is_loopback and len(token) < 32:
        raise ValueError(
            "non-loopback binding requires WORLDCORE_API_TOKEN with at least 32 characters"
        )


def validate_port(port: int) -> None:
    """Reject invalid TCP ports before handing control to the ASGI server."""
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("port must be an integer between 1 and 65535")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the local-first WORLDCORE API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args(argv)
    validate_bind(args.host)
    validate_port(args.port)
    uvicorn.run("worldcore.app:app", host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
