"""Restricted child-process entry point for PDF text extraction.

The small JSON header is read first so POSIX limits can be applied before
reading the potentially large untrusted PDF body. This is not a full sandbox.
"""
from __future__ import annotations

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
        header_line = sys.stdin.buffer.readline(16_385)
        if not header_line or len(header_line) > 16_384 or not header_line.endswith(b"\n"):
            raise ValueError("worker header is missing or oversized")
        request = json.loads(header_line[:-1].decode("utf-8"))
        if not isinstance(request, dict):
            raise ValueError("worker request header must be an object")
        policy = request["policy"]
        if not isinstance(policy, dict):
            raise ValueError("worker policy must be an object")
        limits_applied = _apply_posix_limits(policy)
        raw_body = sys.stdin.buffer.read(policy["max_bytes"] + 1)
        if len(raw_body) > policy["max_bytes"]:
            raise ValueError("PDF exceeds configured byte limit")
        from worldcore.justice_pdf_parser import parse_justice_pdf_document

        result = parse_justice_pdf_document(
            raw_body,
            request["content_type"],
            max_bytes=policy["max_bytes"],
            max_pages=policy["max_pages"],
            max_page_chars=policy["max_page_chars"],
            max_total_chars=policy["max_total_chars"],
        )
        for page in result.get("pages", []):
            if isinstance(page, dict):
                page.pop("text", None)
        result["page_text_included_in_worker_response"] = False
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
