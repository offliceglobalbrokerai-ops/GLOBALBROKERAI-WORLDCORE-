"""Pure helpers for honest worker dashboard reporting."""


def worker_dashboard_metrics(database_report: dict) -> dict[str, str]:
    """Summarize only the already tenant-scoped persisted execution snapshot."""
    executions = database_report.get("executions", [])
    counts: dict[str, int] = {}
    for execution in executions:
        status = str(execution.get("status", "unknown")).casefold()
        counts[status] = counts.get(status, 0) + 1
    return {
        "persisted_total": str(database_report.get("counts", {}).get("executions", len(executions))),
        "recent_queued": str(counts.get("queued", 0)),
        "recent_running": str(counts.get("running", 0)),
        "recent_failed": str(counts.get("failed", 0) + counts.get("interrupted", 0)),
        "runtime_connection": "NOT CONNECTED",
        "worker_capacity": "NOT AVAILABLE",
        "sandbox_state": "UNVERIFIED",
    }
