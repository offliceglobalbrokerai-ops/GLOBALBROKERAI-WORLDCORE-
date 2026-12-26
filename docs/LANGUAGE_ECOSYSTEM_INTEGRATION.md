# WORLD CORE X — Language Ecosystem Integration

## Connected components

The shared `LanguageEcosystemIntegration` service is constructed by the FastAPI
application and bound into OMEGA under `language_ecosystem`.

- **AI Orchestrator:** reports explicitly registered providers. Provider selection
  remains explicit; no automatic or paid fallback is introduced.
- **OMEGA:** validates the Central Brain registry and reports implemented
  subfunctions and adapter readiness. OMEGA remains the supervisory control plane.
- **Kernel:** reports registered module count. The kernel remains the enforcement
  boundary; this integration does not grant execution capabilities.
- **WORLDCORE IDE:** displays the shared catalogue and read-only local toolchain
  availability through the status API.

## API

`GET /language-ecosystem/status`

Returns the six-family catalogue, detected command-line tool availability,
integration status, and explicit safety flags. Absolute local executable paths
are deliberately omitted from the response.

## Termux / local validation

From the repository root:

```bash
python -m pytest -q tests/test_language_ecosystem.py tests/test_language_ecosystem_integration.py
python -m ruff check worldcore/language_ecosystem.py worldcore/language_ecosystem_integration.py worldcore/app.py tests/test_language_ecosystem.py tests/test_language_ecosystem_integration.py
python -m pytest -q tests/test_ai_orchestrator.py tests/test_omega.py
```

Start the local API and open WORLDCORE IDE. The Programming Language Ecosystem
panel requests `/language-ecosystem/status` and shows all six families plus
availability of their local toolchain commands.

## Safety boundary

This feature is discovery and readiness reporting, not a code execution engine.
It does not install SDKs, download runtimes, invoke compilers, run user code,
change OMEGA permissions, or grant kernel capabilities. Tool presence is not
proof that a complete SDK is configured. HTML and CSS are correctly marked as
not requiring a single compiler command in this inventory.

## Current validation status

The tests are committed but must be run in the target Termux environment. This
branch is intentionally a Draft pull request until those tests and the frontend
build are checked locally. No GitHub Actions workflow is added or invoked.
