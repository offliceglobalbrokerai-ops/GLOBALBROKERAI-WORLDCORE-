# WORLD CORE X — Web Development Engine Integration

## Purpose
Connect the read-only Web Development Engine catalogue to the shared platform services used by AI Orchestrator, OMEGA, Kernel and WORLDCORE IDE.

## Integration
- `WebDevelopmentIntegration` receives the existing AI Orchestrator, OMEGA control plane and Kernel instances.
- `GET /web-development/catalogue` now returns catalogue and toolchain discovery data together with explicit integration status.
- OMEGA supervises the integration; Kernel remains the enforcement boundary.
- AI provider availability is reported for visibility only. Provider selection remains explicit; no automatic or paid fallback is introduced.
- WORLDCORE IDE consumes a read-only catalogue/status surface.

## Safety
- No SDK or package installation.
- No runtime downloads or compiler invocation.
- No user-code execution or database startup.
- No Kernel execution capability is granted.
- No external dispatch is enabled.
- Toolchain discovery continues to use command availability checks only and does not expose absolute executable paths.

## Validation
Run on the supported local Termux checkout:
`python -m pytest -q tests/test_web_development.py tests/test_web_development_integration.py`
`python -m ruff check worldcore/web_development.py worldcore/web_development_integration.py worldcore/app.py tests/test_web_development.py tests/test_web_development_integration.py`

Keep the stacked pull request Draft until local tests, lint and integration review pass. No GitHub Actions are required or permitted for this workflow.
