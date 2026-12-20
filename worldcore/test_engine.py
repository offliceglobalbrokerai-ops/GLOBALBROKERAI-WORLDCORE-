"""Explicit local HTTP smoke-test engine. No network activity on import."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit

class PlanError(ValueError):
    pass

def validate(plan):
    if not isinstance(plan, dict):
        raise PlanError('Invalid plan')
    u = urlsplit(str(plan.get('base_url', '')))
    if (u.scheme != 'http' or u.hostname not in ('localhost', '127.0.0.1')
            or u.username or u.password or u.path not in ('', '/') or u.query or u.fragment):
        raise PlanError('Only local HTTP supported')
    try:
        port = u.port or 80
    except ValueError as exc:
        raise PlanError('Invalid port') from exc
    workers = plan.get('workers', 4)
    timeout = plan.get('timeout_seconds', 3)
    retries = plan.get('retries', 0)
    if type(workers) is not int or not 1 <= workers <= 8:
        raise PlanError('Invalid workers')
    if type(timeout) not in (int, float) or not .1 <= timeout <= 10:
        raise PlanError('Invalid timeout')
    if type(retries) is not int or not 0 <= retries <= 2:
        raise PlanError('Invalid retries')
    cases = plan.get('cases')
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise PlanError('Invalid cases')
    ids = set()
    for case in cases:
        if not isinstance(case, dict):
            raise PlanError('Invalid case')
        ident, path, status = case.get('id'), case.get('path'), case.get('expected_status')
        if not isinstance(ident, str) or not ident or ident in ids:
            raise PlanError('Invalid ID')
        ids.add(ident)
        if (not isinstance(path, str) or not path.startswith('/') or path.startswith('//')
                or len(path) > 500 or any(ch in path for ch in '\r\n\\#') or urlsplit(path).netloc):
            raise PlanError('Invalid path')
        if type(status) is not int or not 100 <= status <= 599:
            raise PlanError('Invalid expected status')
        if 'contains' in case and (not isinstance(case['contains'], str) or len(case['contains']) > 500):
            raise PlanError('Invalid contains')
    return port, workers, float(timeout), retries

def run_case(case, port, timeout, retries):
    for attempt in range(1, retries + 2):
        start = perf_counter()
        code = None
        reason = ''
        conn = HTTPConnection('127.0.0.1', port, timeout=timeout)
        try:
            conn.request('GET', case['path'], headers={'Connection': 'close'})
            response = conn.getresponse()
            code = response.status
            body = response.read(1048577)
            if len(body) > 1048576:
                reason = 'Response too large'
            elif code != case['expected_status']:
                reason = 'Unexpected HTTP status'
            elif case.get('contains', '') not in body.decode('utf-8', 'replace'):
                reason = 'Missing expected text'
        except (OSError, TimeoutError, HTTPException) as exc:
            reason = type(exc).__name__
        finally:
            conn.close()
        ms = round((perf_counter() - start) * 1000, 2)
        if not reason:
            break
    return {'id': case['id'], 'passed': not bool(reason), 'status_code': code,
            'duration_ms': ms, 'attempts': attempt, 'reason': reason}

def pico(results):
    durations = sorted(row['duration_ms'] for row in results)
    passed = sum(row['passed'] for row in results)
    return {'total': len(results), 'passed': passed, 'failed': len(results) - passed,
            'pass_rate': round(100 * passed / len(results), 2),
            'p50_ms': median(durations),
            'p95_ms': durations[round((len(durations) - 1) * .95)],
            'retried': [row['id'] for row in results if row['attempts'] > 1]}

def run_plan(plan):
    port, workers, timeout, retries = validate(plan)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda case: run_case(case, port, timeout, retries), plan['cases']))
    return {'summary': pico(results), 'results': results}
