"""Pure helpers for tenant-safe worker dashboard reporting."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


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
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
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
        return {
            "connected": bool(payload.get("runtime_connected")),
            "worker_pool_open": bool(payload.get("worker_pool_open")),
            "sandbox_configured": bool(payload.get("sandbox_configured")),
            "sandbox_verified": bool(payload.get("sandbox_verified")),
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
        "runtime_connection": "CONNECTED" if live else "NOT CONNECTED",
        "worker_capacity": str(queue["max_workers"]) if "max_workers" in queue else "NOT AVAILABLE",
        "sandbox_state": (
            "VERIFIED" if runtime.get("sandbox_verified")
            else "CONFIGURED / UNVERIFIED" if runtime.get("sandbox_configured")
            else "NOT CONFIGURED"
        ) if live else "UNVERIFIED",
    }
