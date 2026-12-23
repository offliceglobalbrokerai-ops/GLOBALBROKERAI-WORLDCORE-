"""Pure helpers for tenant-safe worker dashboard reporting."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


def fetch_worker_runtime(base_url: str, token: str, *, timeout: float = 1.5) -> dict:
    """Fetch sanitized live runtime data from an explicitly loopback-only API."""
    if not isinstance(token, str) or not token.strip():
        return {"connected": False, "reason": "missing_session"}
    try:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return {"connected": False, "reason": "loopback_url_required"}
        port = parsed.port
        if port is not None and not 1 <= port <= 65535:
            return {"connected": False, "reason": "invalid_port"}
        endpoint = f"http://{parsed.netloc}/api/kernel/workers/runtime"
        request = Request(
            endpoint,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            method="GET",
        )
        class RejectRedirects(HTTPRedirectHandler):
            def redirect_request(self, *_args, **_kwargs):
                return None

        opener = build_opener(RejectRedirects)
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            return {"connected": False, "reason": "response_too_large"}
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            return {"connected": False, "reason": "invalid_response"}
        queue = payload.get("queue")
        if not isinstance(queue, dict):
            return {"connected": False, "reason": "invalid_response"}
        safe_queue = {}
        for key in ("pending", "queued", "running", "max_workers"):
            value = queue.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                safe_queue[key] = value
        admission_state = payload.get("worker_pool_accepting")
        if not isinstance(admission_state, bool):
            admission_state = None
        return {
            "connected": payload.get("runtime_connected") is True,
            "worker_pool_open": payload.get("worker_pool_open") is True,
            "worker_pool_accepting": admission_state,
            "sandbox_configured": payload.get("sandbox_configured") is True,
            "sandbox_verified": payload.get("sandbox_verified") is True,
            "queue": safe_queue,
        }
    except (HTTPError, URLError, OSError, TimeoutError, ValueError, UnicodeError):
        return {"connected": False, "reason": "runtime_unavailable"}


def worker_dashboard_metrics(
    database_report: dict, runtime_status: dict | None = None
) -> dict[str, str]:
    """Summarize persisted tenant records and optional authenticated live state."""
    executions = database_report.get("executions", [])
    counts: dict[str, int] = {}
    for execution in executions:
        status = str(execution.get("status", "unknown")).casefold()
        counts[status] = counts.get(status, 0) + 1
    runtime = runtime_status or {}
    live = bool(runtime.get("connected"))
    queue = runtime.get("queue", {}) if live else {}
    return {
        "persisted_total": str(
            database_report.get("counts", {}).get("executions", len(executions))
        ),
        "recent_queued": str(queue.get("queued", counts.get("queued", 0))),
        "recent_running": str(queue.get("running", counts.get("running", 0))),
        "recent_failed": str(counts.get("failed", 0) + counts.get("interrupted", 0)),
        "runtime_connection": (
            "CONNECTED" if runtime.get("worker_pool_open") else "CONNECTED / CLOSED"
        ) if live else "NOT CONNECTED",
        "admission_state": (
            "ACCEPTING" if runtime.get("worker_pool_accepting") is True
            else "PAUSED" if runtime.get("worker_pool_accepting") is False
            else "UNKNOWN"
        ) if live else "UNKNOWN",
        "worker_capacity": str(queue["max_workers"]) if "max_workers" in queue else "NOT AVAILABLE",
        "sandbox_state": (
            "VERIFIED" if runtime.get("sandbox_verified")
            else "CONFIGURED / UNVERIFIED" if runtime.get("sandbox_configured")
            else "NOT CONFIGURED"
        ) if live else "UNVERIFIED",
    }


def request_worker_cancellation(
    base_url: str, token: str, execution_id: str, *, timeout: float = 3.0
) -> dict[str, str | bool]:
    """Request an audited cancellation through the authenticated loopback API."""
    if not isinstance(token, str) or not token.strip():
        return {"requested": False, "reason": "missing_session"}
    if not isinstance(execution_id, str) or not execution_id.strip() or len(execution_id) > 128:
        return {"requested": False, "reason": "invalid_execution_id"}
    try:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return {"requested": False, "reason": "loopback_url_required"}
        endpoint = (
            f"http://{parsed.netloc}/api/kernel/workers/"
            f"{quote(execution_id, safe='')}/cancel"
        )
        request = Request(
            endpoint,
            data=b"",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            method="POST",
        )

        class RejectRedirects(HTTPRedirectHandler):
            def redirect_request(self, *_args, **_kwargs):
                return None

        opener = build_opener(RejectRedirects)
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(16385)
        if len(raw) > 16384:
            return {"requested": False, "reason": "response_too_large"}
        payload = json.loads(raw.decode("utf-8"))
        if (
            not isinstance(payload, dict)
            or payload.get("execution_id") != execution_id
            or payload.get("status") != "cancellation_requested"
        ):
            return {"requested": False, "reason": "invalid_response"}
        return {"requested": True, "status": "cancellation_requested"}
    except HTTPError as exc:
        return {"requested": False, "reason": f"http_{exc.code}"}
    except (URLError, OSError, TimeoutError, ValueError, UnicodeError):
        return {"requested": False, "reason": "runtime_unavailable"}



def set_worker_admission(
    base_url: str, token: str, accepting: bool, *, timeout: float = 3.0
) -> dict[str, str | bool]:
    """Request an owner-audited admission change through the loopback API."""
    if not isinstance(token, str) or not token.strip():
        return {"updated": False, "reason": "missing_session"}
    if not isinstance(accepting, bool):
        return {"updated": False, "reason": "invalid_state"}
    try:
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return {"updated": False, "reason": "loopback_url_required"}
        endpoint = f"http://{parsed.netloc}/api/kernel/workers/admission"
        request = Request(
            endpoint,
            data=json.dumps({"accepting": accepting}).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="PUT",
        )

        class RejectRedirects(HTTPRedirectHandler):
            def redirect_request(self, *_args, **_kwargs):
                return None

        opener = build_opener(RejectRedirects)
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(16385)
        if len(raw) > 16384:
            return {"updated": False, "reason": "response_too_large"}
        payload = json.loads(raw.decode("utf-8"))
        expected_status = "accepting" if accepting else "paused"
        if (
            not isinstance(payload, dict)
            or payload.get("accepting") is not accepting
            or payload.get("status") != expected_status
            or payload.get("existing_work_affected") is not False
        ):
            return {"updated": False, "reason": "invalid_response"}
        return {"updated": True, "status": expected_status}
    except HTTPError as exc:
        return {"updated": False, "reason": f"http_{exc.code}"}
    except (URLError, OSError, TimeoutError, ValueError, UnicodeError):
        return {"updated": False, "reason": "runtime_unavailable"}
