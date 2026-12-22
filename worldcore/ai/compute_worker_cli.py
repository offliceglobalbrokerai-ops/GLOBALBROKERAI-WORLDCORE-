"""Opt-in CLI for a remote AI CORE ONE compute worker.

Only small built-in benchmark capabilities are exposed by default. No shell,
Python source, package installation, or arbitrary plugin execution is accepted.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import ssl
from typing import Any, Mapping

from worldcore.ai.network_worker import ComputeWorkerAgent


MAX_HEX_INPUT_BYTES = 512 * 1024
MAX_BATCH_ITEMS = 256
MAX_SUM_ITEMS = 10_000
ALLOWED_CAPABILITIES = ("sha256", "batch_sha256", "sum_numbers")


def _decode_hex(value: Any) -> bytes:
    if not isinstance(value, str) or len(value) > MAX_HEX_INPUT_BYTES * 2:
        raise ValueError("data_hex must be a bounded hexadecimal string")
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError("data_hex must be valid hexadecimal") from exc


def sha256_handler(payload: Mapping[str, Any]) -> dict[str, str]:
    data = _decode_hex(payload.get("data_hex"))
    return {"sha256": hashlib.sha256(data).hexdigest()}


def batch_sha256_handler(payload: Mapping[str, Any]) -> dict[str, Any]:
    items = payload.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BATCH_ITEMS:
        raise ValueError("items must be a list containing 1 to 256 hexadecimal values")
    digests = [hashlib.sha256(_decode_hex(item)).hexdigest() for item in items]
    return {"digests": digests, "count": len(digests)}


def sum_numbers_handler(payload: Mapping[str, Any]) -> dict[str, int | float]:
    values = payload.get("values")
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_SUM_ITEMS:
        raise ValueError("values must contain 1 to 10000 numbers")
    total: int | float = 0
    for value in values:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or (isinstance(value, float) and not math.isfinite(value))
            or abs(value) > 1_000_000_000_000
        ):
            raise ValueError("values must be finite numbers within the allowed range")
        total += value
    if isinstance(total, float) and not math.isfinite(total):
        raise ValueError("sum overflow")
    return {"sum": total, "count": len(values)}


def build_worker_ssl_context(cert_file: str, key_file: str, ca_file: str) -> ssl.SSLContext:
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.load_cert_chain(certfile=cert_file, keyfile=key_file)
    context.load_verify_locations(cafile=ca_file)
    context.verify_mode = ssl.CERT_REQUIRED
    return context


async def _serve(args: argparse.Namespace, secret: bytes) -> None:
    agent = ComputeWorkerAgent(
        node_id=args.node_id,
        node_secret=secret,
        max_workers=args.max_workers,
        max_pending=args.max_pending,
    )
    handlers = {
        "sha256": sha256_handler,
        "batch_sha256": batch_sha256_handler,
        "sum_numbers": sum_numbers_handler,
    }
    for capability in args.capability:
        agent.register_handler(capability, handlers[capability])
    context = build_worker_ssl_context(args.cert, args.key, args.ca)
    server = await agent.start(args.host, args.port, ssl_context=context)
    sockets = server.sockets or ()
    addresses = [sock.getsockname() for sock in sockets]
    print(json.dumps({
        "service": "AI CORE ONE remote worker",
        "node_id": args.node_id,
        "listen": addresses,
        "capabilities": sorted(args.capability),
        "max_workers": args.max_workers,
        "max_pending": args.max_pending,
        "mutual_tls": True,
    }, sort_keys=True), flush=True)
    try:
        async with server:
            await server.serve_forever()
    finally:
        await agent.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="worldcore-compute-worker")
    parser.add_argument("--node-id", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9443)
    parser.add_argument("--cert", required=True, help="worker TLS certificate PEM")
    parser.add_argument("--key", required=True, help="worker TLS private key PEM")
    parser.add_argument("--ca", required=True, help="CA certificate used to verify clients")
    parser.add_argument(
        "--capability", action="append", choices=ALLOWED_CAPABILITIES,
        default=[], help="built-in task capability; may be repeated",
    )
    parser.add_argument("--max-workers", type=int, default=2)
    parser.add_argument("--max-pending", type=int, default=8)
    args = parser.parse_args()
    if not args.capability:
        parser.error("select at least one --capability")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.max_workers < 1 or args.max_pending < args.max_workers:
        parser.error("worker limits must be positive and max-pending >= max-workers")
    secret_text = os.environ.get("WORLDCORE_WORKER_SECRET", "")
    if len(secret_text.encode("utf-8")) < 32:
        parser.error("WORLDCORE_WORKER_SECRET must contain at least 32 UTF-8 bytes")
    try:
        asyncio.run(_serve(args, secret_text.encode("utf-8")))
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
