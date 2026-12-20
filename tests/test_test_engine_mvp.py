"""Unit tests for bounded local HTTP test engine. Manual execution only."""
import unittest
from worldcore.test_engine import PlanError, pico, validate

PLAN = {'base_url': 'http://<scrubbed-url-domain>', 'workers': 2,
        'timeout_seconds': 2, 'retries': 1,
        'cases': [{'id': 'health', 'path': '/health', 'expected_status': 200}]}

class TestEngineTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(PLAN), (8765, 2, 2.0, 1))

    def test_remote_rejected(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, 'base_url': 'https://<scrubbed-url-domain>'})

    def test_path_override_rejected(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, 'cases': [{'id': 'bad', 'path': '//external', 'expected_status': 200}]})

    def test_duplicate_id_rejected(self):
        with self.assertRaises(PlanError):
            validate({**PLAN, 'cases': PLAN['cases'] * 2})

    def test_pico(self):
        result = pico([{'id': 'a', 'passed': True, 'duration_ms': 10, 'attempts': 1},
                       {'id': 'b', 'passed': False, 'duration_ms': 30, 'attempts': 2}])
        self.assertEqual(result['passed'], 1)
        self.assertEqual(result['pass_rate'], 50.0)
        self.assertEqual(result['p50_ms'], 20)
        self.assertEqual(result['retried'], ['b'])
