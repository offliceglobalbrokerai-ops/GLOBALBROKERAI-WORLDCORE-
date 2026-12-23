"""Explicit local HTTP smoke-test engine. No network activity on import."""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit


class PlanError(ValueError):
    """Raised when a local test plan is invalid."""


def validate(plan: object) -> tuple[int, int, float, int]:
    if not isinstance(plan, dict):
        raise PlanError("Invalid plan")
    base_url = plan.get("base_url")
    if not isinstance(base_url, str):
        raise PlanError("Invalid base URL")
    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in ("localhost", "127.0.0.1")
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise PlanError("Only local HTTP supported")
    try:
        port = parsed.port or 80
    except ValueError as exc:
        raise PlanError("Invalid port") from exc
    if not 1 <= port <= 65535:
        raise PlanError("Invalid port")

    workers = plan.get("workers", 4)
    timeout = plan.get("timeout_seconds", 3)
    retries = plan.get("retries", 0)
    if type(workers) is not int or not 1 <= workers <= 8:
        raise PlanError("Invalid workers")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise PlanError("Invalid timeout")
    try:
        timeout_value = float(timeout)
    except (OverflowError, ValueError) as exc:
        raise PlanError("Invalid timeout") from exc
    if not math.isfinite(timeout_value) or not 0.1 <= timeout_value <= 10:
        raise PlanError("Invalid timeout")
    if type(retries) is not int or not 0 <= retries <= 2:
        raise PlanError("Invalid retries")

    cases = plan.get("cases")
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise PlanError("Invalid cases")
    identifiers: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise PlanError("Invalid case")
        identifier = case.get("id")
        path = case.get("path")
        expected_status = case.get("expected_status")
        if (
            not isinstance(identifier, str)
            or not identifier.strip()
            or len(identifier) > 100
            or identifier in identifiers
        ):
            raise PlanError("Invalid ID")
        identifiers.add(identifier)
        if (
            not isinstance(path, str)
            or not path.startswith("/")
            or path.startswith("//")
            or len(path) > 500
            or any(ord(char) <= 32 or ord(char) >= 127 for char in path)
            or any(char in path for char in ("\\", "#"))
            or urlsplit(path).scheme
            or urlsplit(path).netloc
        ):
            raise PlanError("Invalid path")
        if type(expected_status) is not int or not 100 <= expected_status <= 599:
            raise PlanError("Invalid expected status")
        if "contains" in case and (
            not isinstance(case["contains"], str) or len(case["contains"]) > 500
        ):
            raise PlanError("Invalid contains")
    return port, workers, timeout_value, retries


def run_case(case: dict, port: int, timeout: float, retries: int) -> dict:
    for attempt in range(1, retries + 2):
        started = perf_counter()
        status_code = None
        reason = ""
        connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            connection.request("GET", case["path"], headers={"Connection": "close"})
            response = connection.getresponse()
            status_code = response.status
            body = response.read(1_048_577)
            if len(body) > 1_048_576:
                reason = "Response too large"
            elif status_code != case["expected_status"]:
                reason = "Unexpected HTTP status"
            elif case.get("contains", "") not in body.decode("utf-8", "replace"):
                reason = "Missing expected text"
        except (OSError, TimeoutError, HTTPException) as exc:
            reason = type(exc).__name__
        finally:
            connection.close()
        duration_ms = round((perf_counter() - started) * 1000, 2)
        if not reason:
            break
    return {
        "id": case["id"],
        "passed": not bool(reason),
        "status_code": status_code,
        "duration_ms": duration_ms,
        "attempts": attempt,
        "reason": reason,
    }


def pico(results: list[dict]) -> dict:
    if not results:
        raise ValueError("results must not be empty")
    durations = sorted(row["duration_ms"] for row in results)
    passed = sum(bool(row["passed"]) for row in results)
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(100 * passed / len(results), 2),
        "p50_ms": median(durations),
        "p95_ms": durations[round((len(durations) - 1) * 0.95)],
        "retried": [row["id"] for row in results if row["attempts"] > 1],
    }


def run_plan(plan: object) -> dict:
    port, workers, timeout, retries = validate(plan)
    cases = plan["cases"]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(
            pool.map(lambda case: run_case(case, port, timeout, retries), cases)
        )
    return {"summary": pico(results), "results": results}
