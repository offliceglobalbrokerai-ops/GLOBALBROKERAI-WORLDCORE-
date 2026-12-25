# 004. OMEGA Execution & Automation Center

## Scope
The fourth OMEGA function is `omega.execution_operations_center`: 500 stable IDs (.001–.500), in 25 domains with 20 subfunctions each.

## Runtime contract
- All 500 catalog entries are individually registered and routed to one of 25 explicit domain handler methods.
- The pre-test runtime performs bounded validation and records execution-preparation evidence.
- A SQLite task ledger supports task creation, lookup, listing and validated state transitions.
- Task states: queued, planned, running, paused, completed, failed, cancelled. Invalid transitions are rejected.
- Task state and task history rows are written in one SQLite transaction.
- File-backed SQLite connections are closed after each operation; the in-memory connection is explicitly closeable.
- Task payloads are limited to 64 top-level fields and 1 MB of JSON; actor IDs are printable and limited to 128 characters.
- Each subfunction invocation is recorded through the OMEGA kernel event log and evidence controller.
- External dispatch remains disabled. No arbitrary code/shell execution, payments, external writes, autonomous approvals or production side effects are enabled.

## Domains
1. Příjem a registrace úloh — 20 podfunkcí
2. Analýza a příprava vykonávání — 20 podfunkcí
3. Oprávnění a bezpečnost provádění — 20 podfunkcí
4. Plánování a harmonogram — 20 podfunkcí
5. Řízení vykonávacích front — 20 podfunkcí
6. Spouštění operací — 20 podfunkcí
7. Automatizace pracovních procesů — 20 podfunkcí
8. Řetězení a koordinace úloh — 20 podfunkcí
9. Správa systémových zdrojů — 20 podfunkcí
10. Správa zařízení a prostředí — 20 podfunkcí
11. Integrace a externí konektory — 20 podfunkcí
12. Správa souborů a dokumentů — 20 podfunkcí
13. Databázové operace — 20 podfunkcí
14. Síťové a komunikační operace — 20 podfunkcí
15. Řízení změn a aktualizací — 20 podfunkcí
16. Chybové stavy a výjimky — 20 podfunkcí
17. Obnova a odolnost vykonávání — 20 podfunkcí
18. Monitoring a dohled — 20 podfunkcí
19. Evidence a audit vykonávání — 20 podfunkcí
20. Výsledky a kontrola kvality — 20 podfunkcí
21. Lidský zásah a schvalování — 20 podfunkcí
22. AI řízení a inteligentní vykonávání — 20 podfunkcí
23. Uživatelské a podnikové operace — 20 podfunkcí
24. Výkon, optimalizace a škálování — 20 podfunkcí
25. Centrální řízení a propojení OMEGA — 20 podfunkcí

## Verification commands
```bash
PYTHONPATH="$PWD" python -m pytest -q tests/test_omega_execution_function.py
ruff check worldcore/omega_execution_function.py worldcore/omega_execution_function_registry.py tests/test_omega_execution_function.py
```

## Current pre-test status
- Static source review completed for the runtime and tests: no lines over 100 characters, tabs, or TODO/NotImplemented/pass placeholders detected.
- Registry and global-catalog assertions are present in the test suite.
- Nine focused pytest test functions are authored, including all-500 dispatch coverage, persistence, invalid transitions, in-memory SQLite, actor validation and payload limits.
- **Python tests have not been executed. Ruff has not been executed.** The current environment exposes GitHub file operations but no local repository checkout or Python test runner. No GitHub Actions were started, per project constraint.
- PR #70 remains Draft and depends on PR #69, which is also still open as Draft.

## Known limitations and blockers
- 500 registered entries share 25 domain handler families; this is not 500 independent algorithms.
- The task ledger is not tenant-scoped. Do not expose it to multi-tenant callers until tenant isolation is implemented and tested.
- Trusted external execution adapters and production approval infrastructure are not configured.
- The SQLite task store is local persistence only; production concurrency, recovery, backup and migration behavior still require dedicated tests.
