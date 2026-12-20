"""Restricted child-process entry point for PDF text extraction.

This worker applies POSIX resource limits where available. It is not a
network, filesystem, syscall, or container sandbox.
"""
from __future__ import annotations

import base64
import json
import sys
from typing import Any


def _apply_posix_limits(policy: dict[str, Any]) -> bool:
    try:
        import resource
    except ImportError:
        return False

    cpu_seconds = policy["cpu_seconds"]
    address_space_bytes = policy["address_space_bytes"]
    open_files = policy["open_files"]
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    if hasattr(resource, "RLIMIT_AS"):
        resource.setrlimit(
            resource.RLIMIT_AS, (address_space_bytes, address_space_bytes)
        )
    resource.setrlimit(resource.RLIMIT_NOFILE, (open_files, open_files))
    if hasattr(resource, "RLIMIT_CORE"):
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return True


def main() -> int:
    try:
        request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(request, dict):
            raise ValueError("worker request must be an object")
        policy = request["policy"]
        if not isinstance(policy, dict):
            raise ValueError("worker policy must be an object")
        limits_applied = _apply_posix_limits(policy)
        raw_body = base64.b64decode(request["raw_body_b64"], validate=True)
        from worldcore.justice_pdf_parser import parse_justice_pdf_document

        result = parse_justice_pdf_document(
            raw_body,
            request["content_type"],
            max_bytes=policy["max_bytes"],
            max_pages=policy["max_pages"],
            max_page_chars=policy["max_page_chars"],
            max_total_chars=policy["max_total_chars"],
        )
        result["worker_resource_limits_applied"] = limits_applied
        result["network_isolation_enforced"] = False
        result["filesystem_isolation_enforced"] = False
        sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0
    except Exception as exc:
        error = {"worker_error": type(exc).__name__, "message": str(exc)[:500]}
        sys.stdout.write(json.dumps(error, separators=(",", ":")))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
