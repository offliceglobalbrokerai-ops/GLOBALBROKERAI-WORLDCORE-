"""Parent-side launcher for bounded PDF parsing in a child process.

POSIX CPU/address-space/file-descriptor limits are applied by the worker.
This is defense in depth, not a complete OS sandbox: network and filesystem
access are not disabled by this module.
"""
from __future__ import annotations

import base64
import json
import os
import signal
import subprocess
import sys
from typing import Any


class JusticePDFIsolationError(RuntimeError):
    """Raised when the restricted PDF worker fails or exceeds its limits."""


DEFAULT_POLICY = {
    "max_bytes": 32 * 1024 * 1024,
    "max_pages": 500,
    "max_page_chars": 250_000,
    "max_total_chars": 2_000_000,
    "cpu_seconds": 20,
    "address_space_bytes": 1024 * 1024 * 1024,
    "open_files": 32,
}
MAX_WORKER_OUTPUT_BYTES = 8 * 1024 * 1024


def parse_justice_pdf_isolated(
    raw_body: bytes,
    content_type: str,
    *,
    timeout_seconds: int = 30,
    policy: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Run the PDF parser in a separately supervised child process.

    On POSIX, the worker applies CPU, address-space, file-descriptor and
    core-dump limits. The parent starts a new process session and terminates
    the process group on timeout. Network/filesystem isolation is not claimed.
    """
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticePDFIsolationError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticePDFIsolationError("content_type is required")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
        raise JusticePDFIsolationError("timeout_seconds must be an integer")
    if not 1 <= timeout_seconds <= 300:
        raise JusticePDFIsolationError("timeout_seconds must be between 1 and 300")

    selected = dict(DEFAULT_POLICY)
    if policy is not None:
        if not isinstance(policy, dict):
            raise JusticePDFIsolationError("policy must be an object")
        unknown = set(policy) - set(DEFAULT_POLICY)
        if unknown:
            raise JusticePDFIsolationError("policy contains unsupported limits")
        selected.update(policy)
    for name, value in selected.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise JusticePDFIsolationError(f"{name} must be a positive integer")
    if len(raw_body) > selected["max_bytes"]:
        raise JusticePDFIsolationError("PDF exceeds configured byte limit")

    request = {
        "raw_body_b64": base64.b64encode(raw_body).decode("ascii"),
        "content_type": content_type,
        "policy": selected,
    }
    payload = json.dumps(request, separators=(",", ":")).encode("utf-8")
    env = {
        key: value for key, value in os.environ.items()
        if key in {"PATH", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL"}
    }
    command = [sys.executable, "-m", "worldcore.justice_pdf_worker"]
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "cwd": os.getcwd(),
        "env": env,
    }
    if os.name == "posix":
        popen_kwargs["start_new_session"] = True

    process = subprocess.Popen(command, **popen_kwargs)
    try:
        stdout, stderr = process.communicate(input=payload, timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            process.kill()
        process.communicate()
        raise JusticePDFIsolationError("PDF worker exceeded wall-clock timeout") from exc

    if len(stdout) > MAX_WORKER_OUTPUT_BYTES:
        raise JusticePDFIsolationError("PDF worker output exceeds configured limit")
    if process.returncode != 0:
        try:
            error = json.loads(stdout.decode("utf-8")) if stdout else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            error = {}
        message = error.get("message", "PDF worker failed")
        raise JusticePDFIsolationError(str(message)[:500])
    try:
        result = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JusticePDFIsolationError("PDF worker returned invalid JSON") from exc
    if not isinstance(result, dict) or result.get("status") != "pdf_text_extracted_candidate":
        raise JusticePDFIsolationError("PDF worker returned an invalid parser result")
    if result.get("raw_body_sha256") is None:
        raise JusticePDFIsolationError("PDF worker result is missing raw-body digest")
    result["process_isolation_enforced"] = os.name == "posix"
    result["resource_limits_enforced"] = result.get("worker_resource_limits_applied") is True
    result["network_isolation_enforced"] = False
    result["filesystem_isolation_enforced"] = False
    result["worker_stderr_bytes"] = len(stderr)
    result["canonical_record_promotion_allowed"] = False
    result["legal_reuse_approved"] = False
    return result
