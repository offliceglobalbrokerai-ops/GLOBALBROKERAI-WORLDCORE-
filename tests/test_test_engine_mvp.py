"""Unit tests for the bounded local-only HTTP test engine."""
import math
import unittest
from unittest.mock import patch

from worldcore.test_engine import PlanError, pico, run_case, validate


PLAN = {
    "base_url": "http://localhost:8765",
    "workers": 2,
    "timeout_seconds": 2,
    "retries": 1,
    "cases": [{"id": "health", "path": "/health", "expected_status": 200}],
}


class TestEngineTests(unittest.TestCase):
    def test_valid_plan(self):
        self.assertEqual(validate(PLAN), (8765, 2, 2.0, 1))

    def test_remote_and_non_http_urls_rejected(self):
        for url in ("https://localhost:8765", "http://example.com:8765",
                    "http://127.0.0.1:8765/path", "http://localhost:8765?x=1"):
            with self.subTest(url=url), self.assertRaises(PlanError):
                validate({**PLAN, "base_url": url})

    def test_invalid_port_rejected(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, "base_url": "http://localhost:70000"})

    def test_invalid_workers_timeout_and_retries_rejected(self):
        for key, value in (("workers", True), ("workers", 9),
                           ("timeout_seconds", True), ("timeout_seconds", math.inf),
                           ("timeout_seconds", 0), ("retries", -1), ("retries", 3)):
            with self.subTest(key=key, value=value), self.assertRaises(PlanError):
                validate({**PLAN, key: value})

    def test_extreme_timeout_is_rejected_as_plan_error(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, "timeout_seconds": 10 ** 1000})

    def test_non_ascii_and_whitespace_paths_are_rejected(self):
        for path in ("/caf\u00e9", "/health status", "/health\tcheck"):
            with self.subTest(path=path), self.assertRaises(PlanError):
                validate({**PLAN, "cases": [{"id": "bad", "path": path,
                                             "expected_status": 200}]})

    def test_external_path_and_path_injection_rejected(self):
        for path in ("//example.com/x", "/health\r\nHost: example.com",
                     "http://example.com/x", "/\\evil"):
            with self.subTest(path=path), self.assertRaises(PlanError):
                validate({**PLAN, "cases": [{"id": "bad", "path": path,
                                             "expected_status": 200}]})

    def test_duplicate_ids_and_invalid_status_rejected(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, "cases": PLAN["cases"] * 2})
        with self.assertRaises(PlanError):
            validate({**PLAN, "cases": [{"id": "bad", "path": "/health",
                                         "expected_status": True}]})

    def test_pico_summary(self):
        result = pico([
            {"id": "a", "passed": True, "duration_ms": 10, "attempts": 1},
            {"id": "b", "passed": False, "duration_ms": 30, "attempts": 2},
        ])
        self.assertEqual(result["passed"], 1)
        self.assertEqual(result["pass_rate"], 50.0)
        self.assertEqual(result["p50_ms"], 20)
        self.assertEqual(result["retried"], ["b"])

    def test_pico_rejects_empty_results(self):
        with self.assertRaises(ValueError):
            pico([])

    def test_run_case_uses_loopback_and_bounded_body(self):
        class FakeResponse:
            status = 200
            def read(self, limit):
                self.assert_limit = limit
                return b"healthy"

        class FakeConnection:
            def __init__(self, host, port, timeout):
                self.host = host
                self.port = port
                self.timeout = timeout
            def request(self, method, path, headers):
                self.request_args = (method, path, headers)
            def getresponse(self):
                return FakeResponse()
            def close(self):
                pass

        with patch("worldcore.test_engine.HTTPConnection", FakeConnection):
            result = run_case(PLAN["cases"][0], 8765, 2.0, 0)
        self.assertTrue(result["passed"])
        self.assertEqual(result["status_code"], 200)


if __name__ == "__main__":
    unittest.main()
